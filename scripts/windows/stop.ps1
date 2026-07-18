<#
.SYNOPSIS
    Stops a Dehla Pakad server previously started with start.ps1.
#>
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent (Split-Path -Parent $ScriptDir)
$PidFile = Join-Path $RootDir "run\server.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "No PID file found - Dehla Pakad doesn't look like it's running (or wasn't started with start.ps1)." -ForegroundColor Yellow
    exit 0
}

$targetPid = Get-Content $PidFile -ErrorAction SilentlyContinue
if (-not $targetPid) {
    Write-Host "PID file is empty, removing it."
    Remove-Item $PidFile -Force
    exit 0
}

$proc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue
if (-not $proc) {
    Write-Host "Process $targetPid is not running. Cleaning up stale PID file."
    Remove-Item $PidFile -Force
    exit 0
}

Stop-Process -Id $targetPid -Force
Remove-Item $PidFile -Force
Write-Host "Dehla Pakad (PID $targetPid) stopped." -ForegroundColor Green
