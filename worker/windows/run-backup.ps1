<#
.SYNOPSIS
  Copies what the counting machine alone holds to S3 (python -m ops.backup), once a day.

.DESCRIPTION
  Run by the scheduled task "milk-backup" (account SYSTEM), at below-normal priority. SYSTEM has no AWS profile of its
  own, so the script points the AWS SDK at the profile files of the machine's user, as run-ops.ps1 does. It uses the
  job runner's Python environment (.venv-ops). Its output goes to logs\backup-yyyy-MM.log (one file per month).
  It sends only at night; -AnyTime sends now.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File worker\windows\run-backup.ps1 -Root C:\Users\huyho\Datagent -DryRun
#>
param(
    [string]$Root = "C:\Users\huyho\Datagent",
    [string]$AwsHome = "C:\Users\huyho\.aws",
    [string]$AwsProfile = "milk",
    [switch]$AnyTime,
    [switch]$DryRun
)

$ErrorActionPreference = "Continue"   # the backup logs to stderr; Stop would end the script on its first line
$python = Join-Path $Root ".venv-ops\Scripts\python.exe"
$logs = Join-Path $Root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("backup-{0:yyyy-MM}.log" -f (Get-Date))

$env:AWS_SHARED_CREDENTIALS_FILE = Join-Path $AwsHome "credentials"
$env:AWS_CONFIG_FILE = Join-Path $AwsHome "config"
$env:AWS_PROFILE = $AwsProfile
$env:PYTHONUNBUFFERED = "1"

Set-Location (Join-Path $Root "milk_demo")
$extra = ""
if ($AnyTime) { $extra += " --any-time" }
if ($DryRun) { $extra += " --dry-run" }
# start /belownormal /wait keeps the priority low and waits; 2>&1 inside cmd keeps stderr out of PowerShell's error stream
cmd /c "start `"`" /belownormal /b /wait `"$python`" -m ops.backup --root `"$Root`"$extra 2>&1" |
    ForEach-Object { Add-Content -LiteralPath $log -Value "$_" -Encoding UTF8; "$_" }
exit $LASTEXITCODE
