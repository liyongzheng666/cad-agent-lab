# Registers a user-level Windows Scheduled Task (AtLogOn, no admin required) to auto-start
# and keep alive both SolidWorks (:7879) and NX 2606 (:7880) MCP workers bound to Tailscale.

$ErrorActionPreference = "Stop"
$TaskName = "CAD_MCP_DualWorker_Watchdog"
$ScriptPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "cad_mcp_watchdog.ps1"

$Action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "[OK] Registered user scheduled task '$TaskName' -> $ScriptPath"
