<#
.SYNOPSIS
  Registers the scheduled task "milk-backup" that runs run-backup.ps1 every night as SYSTEM. Run once, elevated.

.DESCRIPTION
  23:30, when the store is closed. A night the machine was off is made up at the next start
  (StartWhenAvailable). The first run sends everything and may take
  more than one night: ops.backup stops after 6 hours and goes on the next night. -Start also starts it now.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File worker\windows\register-backup-task.ps1 -Root C:\Users\huyho\Datagent
#>
param(
    [string]$Root = "C:\Users\huyho\Datagent",
    [string]$At = "23:30",
    [switch]$Start
)
$ErrorActionPreference = "Stop"
$script = Join-Path $Root "milk_demo\worker\windows\run-backup.ps1"
if (-not (Test-Path $script)) { throw "not found: $script" }
if (-not (Test-Path (Join-Path $Root ".venv-ops\Scripts\python.exe"))) { throw "not found: $Root\.venv-ops (python -m venv, then pip install boto3)" }

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -Root `"$Root`""
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 8) -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "milk-backup" -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Force | Out-Null
if ($Start) { Start-ScheduledTask -TaskName "milk-backup" }
Get-ScheduledTask -TaskName "milk-backup" | Select-Object TaskName, State
