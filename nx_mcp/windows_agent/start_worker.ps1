$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WorkerScript = Join-Path $ScriptDir "nx_http_worker.py"
$TokenFile = Join-Path $ScriptDir "worker_token.txt"

if (-not $env:NX_WORKER_PORT) { $env:NX_WORKER_PORT = "7880" }
if (-not $env:NX_WORKER_MODE) { $env:NX_WORKER_MODE = "headless" }
if (-not $env:NX_STAGE_DIR)   { $env:NX_STAGE_DIR   = Join-Path $env:TEMP "cad_mcp_stage\nx" }

# Load token from environment or local gitignored worker_token.txt
if (-not $env:NX_WORKER_TOKEN) {
    if (Test-Path $TokenFile) {
        $env:NX_WORKER_TOKEN = (Get-Content -Path $TokenFile -Raw).Trim()
    }
}

# Auto-generate a 128-bit random token on first run (pure .NET, no external Python PATH required)
if (-not $env:NX_WORKER_TOKEN) {
    Write-Host "[Init] No NX_WORKER_TOKEN found. Generating a new random token into worker_token.txt..." -ForegroundColor Yellow
    $Bytes = New-Object byte[] 16
    $Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $Rng.GetBytes($Bytes)
    } finally {
        $Rng.Dispose()
    }
    $GeneratedToken = ([System.BitConverter]::ToString($Bytes) -replace "-", "").ToLowerInvariant()
    Set-Content -Path $TokenFile -Value $GeneratedToken -NoNewline -Encoding ASCII
    $env:NX_WORKER_TOKEN = $GeneratedToken
    Write-Host "[Init] Saved new token to $TokenFile (gitignored). Copy it to your Mac nx_mcp/config.json:" -ForegroundColor Green
    Write-Host "       token = $GeneratedToken" -ForegroundColor Cyan
}

# Bind strictly to Tailscale IPv4 when available (avoids LAN exposure); override via NX_WORKER_HOST
$TsIp = $null
$TailscaleCmd = Get-Command tailscale -ErrorAction SilentlyContinue
if ($TailscaleCmd) {
    $TsIp = (& tailscale ip -4 2>$null | Select-Object -First 1)
    if ($TsIp) { $TsIp = $TsIp.Trim() }
}
if (-not $env:NX_WORKER_HOST) {
    if ($TsIp) { $env:NX_WORKER_HOST = $TsIp } else { $env:NX_WORKER_HOST = "127.0.0.1" }
}

# Refresh NX-specific variables from Machine/User registry if current shell predates NX install
foreach ($varName in @("UGII_BASE_DIR", "SPLM_LICENSE_SERVER", "SALT_LICENSE_SERVER")) {
    if (-not [Environment]::GetEnvironmentVariable($varName, "Process")) {
        $regVal = [Environment]::GetEnvironmentVariable($varName, "Machine")
        if (-not $regVal) { $regVal = [Environment]::GetEnvironmentVariable($varName, "User") }
        if ($regVal) { [Environment]::SetEnvironmentVariable($varName, $regVal, "Process") }
    }
}

# Locate UGII_BASE_DIR without polluting global system PATH
$BaseCandidates = @()
if ($env:UGII_BASE_DIR) { $BaseCandidates += $env:UGII_BASE_DIR }
$BaseCandidates += @(
    "C:\Program Files\Siemens\DC 2606",
    "D:\Program Files\Siemens\DC 2606",
    "C:\Siemens\NX2606",
    "D:\Siemens\NX2606",
    "C:\Program Files\Siemens\NX2606",
    "C:\Siemens\NX2512",
    "C:\Program Files\Siemens\NX2512"
)

$NxBase = $null
foreach ($cand in $BaseCandidates) {
    if ($cand -and (Test-Path (Join-Path $cand "NXBIN\run_journal.exe"))) {
        $NxBase = $cand
        break
    }
}

if (-not $NxBase) {
    Write-Error "Could not locate NXBIN\run_journal.exe. Set UGII_BASE_DIR to your Siemens NX install directory."
    exit 1
}

$env:UGII_BASE_DIR = $NxBase
$RunJournal = Join-Path $NxBase "NXBIN\run_journal.exe"

# Ensure isolated staging directory exists
New-Item -ItemType Directory -Force -Path $env:NX_STAGE_DIR | Out-Null

if ($TsIp) {
    Write-Host "[Tailscale IPv4] $TsIp"
    Write-Host "[Mac config.json base_url] http://$($TsIp):$($env:NX_WORKER_PORT)"
}

Write-Host "[UGII_BASE_DIR] $NxBase"
Write-Host "[Stage Dir]     $($env:NX_STAGE_DIR)"
Write-Host "[Starting NX Persistent Headless Worker] $($env:NX_WORKER_HOST):$($env:NX_WORKER_PORT)"
Write-Host "[Tip] Press Ctrl+C (or POST /shutdown with Bearer token) to exit cleanly."

# Pass config via local process environment (avoids run_journal -args quoting issues)
& "$RunJournal" "$WorkerScript"
