# Unified Watchdog for SolidWorks (:7879) & Siemens NX (:7880) over Tailscale.
# Runs in user session (no admin required), binds strictly to Tailscale IPv4, auto-restarts if a worker exits.

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$SwDir = if ($env:SW_MCP_WIN_DIR) { $env:SW_MCP_WIN_DIR } else { "C:\sw_mcp\windows_agent" }
$NxDir = if ($env:NX_MCP_WIN_DIR) {
    $env:NX_MCP_WIN_DIR
} elseif (Test-Path (Join-Path $ScriptDir "nx_http_worker.py")) {
    $ScriptDir
} else {
    "C:\nx_mcp\windows_agent"
}
$SwPort = if ($env:SW_WORKER_PORT) { $env:SW_WORKER_PORT } else { "7879" }
$NxPort = if ($env:NX_WORKER_PORT) { $env:NX_WORKER_PORT } else { "7880" }

$LogDir = Join-Path $env:TEMP "cad_mcp_stage"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$WatchdogLog = Join-Path $LogDir "watchdog.log"

function Write-Log([string]$msg) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $WatchdogLog -Value "[$ts] $msg"
}

function Get-TailscaleIp {
    $tsCmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if (-not $tsCmd) { return "127.0.0.1" }
    for ($i = 0; $i -lt 20; $i++) {
        $ip = (& tailscale ip -4 2>$null | Select-Object -First 1)
        if ($ip -and $ip -match "^100\.") { return $ip.Trim() }
        Start-Sleep -Seconds 2
    }
    return "127.0.0.1"
}

function Test-Health([string]$url) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

$BindIp = Get-TailscaleIp
Write-Log "Watchdog started; Tailscale bind IP = $BindIp (SW=$SwDir:$SwPort, NX=$NxDir:$NxPort)"

while ($true) {
    # 1. Check / start SolidWorks worker (:7879)
    if ((Test-Path (Join-Path $SwDir "start_worker.ps1")) -and (-not (Test-Health "http://$($BindIp):$($SwPort)/health"))) {
        Write-Log "SW worker offline; starting on $($BindIp):$($SwPort)"
        $env:SW_WORKER_HOST = $BindIp
        $env:SW_WORKER_PORT = $SwPort
        Start-Process -WindowStyle Hidden -FilePath "powershell.exe" `
            -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$SwDir\start_worker.ps1`"" `
            -WorkingDirectory $SwDir
        Start-Sleep -Seconds 5
    }

    # 2. Check / start Siemens NX headless worker (:7880)
    if ((Test-Path (Join-Path $NxDir "start_worker.ps1")) -and (-not (Test-Health "http://$($BindIp):$($NxPort)/health"))) {
        Write-Log "NX worker offline; starting on $($BindIp):$($NxPort)"
        $env:NX_WORKER_HOST = $BindIp
        $env:NX_WORKER_PORT = $NxPort
        Start-Process -WindowStyle Hidden -FilePath "powershell.exe" `
            -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$NxDir\start_worker.ps1`"" `
            -WorkingDirectory $NxDir
        Start-Sleep -Seconds 15
    }

    Start-Sleep -Seconds 30
}
