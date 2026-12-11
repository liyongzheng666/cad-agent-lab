$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WorkerScript = Join-Path $ScriptDir "sw_http_worker.py"
$TokenFile = Join-Path $ScriptDir "worker_token.txt"

if (-not $env:SW_WORKER_HOST) { $env:SW_WORKER_HOST = "0.0.0.0" }
if (-not $env:SW_WORKER_PORT) { $env:SW_WORKER_PORT = "7879" }

# Load token from environment or local gitignored worker_token.txt
if (-not $env:SW_WORKER_TOKEN) {
    if (Test-Path $TokenFile) {
        $env:SW_WORKER_TOKEN = (Get-Content -Path $TokenFile -Raw).Trim()
    }
}

$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    Write-Error "python not found on PATH. Install 64-bit Python 3.10+ for Windows first."
    exit 1
}

if (-not $env:SW_WORKER_TOKEN) {
    Write-Host "[Init] No SW_WORKER_TOKEN found. Generating a new random token into worker_token.txt..." -ForegroundColor Yellow
    $GeneratedToken = (& python -c "import secrets; print(secrets.token_hex(16))").Trim()
    if (-not $GeneratedToken) {
        Write-Error "Failed to generate token via Python. Set SW_WORKER_TOKEN manually."
        exit 1
    }
    Set-Content -Path $TokenFile -Value $GeneratedToken -NoNewline -Encoding ASCII
    $env:SW_WORKER_TOKEN = $GeneratedToken
    Write-Host "[Init] Saved new token to $TokenFile (gitignored). Copy it to your Mac solidworks_mcp/config.json:" -ForegroundColor Green
    Write-Host "       token = $GeneratedToken" -ForegroundColor Cyan
}

& python -c "import win32com.client, pythoncom" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error "pywin32 is not installed. Run: pip install -r `"$ScriptDir\requirements.txt`""
    exit 1
}

$TailscaleCmd = Get-Command tailscale -ErrorAction SilentlyContinue
if ($TailscaleCmd) {
    $TsIp = (& tailscale ip -4 2>$null | Select-Object -First 1)
    if ($TsIp) {
        Write-Host "[Tailscale IPv4] $TsIp"
        Write-Host "[Mac config.json base_url] http://$($TsIp):$($env:SW_WORKER_PORT)"
    }
}

Write-Host "[Starting SolidWorks COM STA Worker] $($env:SW_WORKER_HOST):$($env:SW_WORKER_PORT)"
& python "$WorkerScript" --host "$env:SW_WORKER_HOST" --port "$env:SW_WORKER_PORT" --token "$env:SW_WORKER_TOKEN"
