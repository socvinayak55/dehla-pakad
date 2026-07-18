<#
.SYNOPSIS
    Starts the Dehla Pakad server in the background and records its PID
    so stop.ps1 can find it later.
.PARAMETER Port
    HTTP port to serve on (default 8000).
.PARAMETER BindHost
    Host/interface to bind to (default 0.0.0.0, i.e. reachable on the LAN).
#>
param(
    [int]$Port = 8000,
    [string]$BindHost = "0.0.0.0"
)
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent (Split-Path -Parent $ScriptDir)
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
$ServerScript = Join-Path $RootDir "backend\server.py"
$RunDir = Join-Path $RootDir "run"
$LogDir = Join-Path $RootDir "logs"
$PidFile = Join-Path $RunDir "server.pid"

New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

if (Test-Path $PidFile) {
    $existingPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Write-Host "Dehla Pakad is already running (PID $existingPid)." -ForegroundColor Yellow
        Write-Host "Stop it first with scripts\windows\stop.ps1 if you want to restart it."
        exit 0
    } else {
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path $VenvPython)) {
    Write-Host "Virtual environment not found. Run scripts\windows\install.ps1 first." -ForegroundColor Red
    exit 1
}

$OutLog = Join-Path $LogDir "server.out.log"
$ErrLog = Join-Path $LogDir "server.err.log"

$proc = Start-Process -FilePath $VenvPython `
    -ArgumentList @("`"$ServerScript`"", "--host", $BindHost, "--port", $Port) `
    -WorkingDirectory (Join-Path $RootDir "backend") `
    -WindowStyle Hidden `
    -RedirectStandardOutput $OutLog `
    -RedirectStandardError $ErrLog `
    -PassThru

Set-Content -Path $PidFile -Value $proc.Id -NoNewline

Start-Sleep -Seconds 1
if (-not (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue)) {
    Write-Host "Server failed to start. Last log lines:" -ForegroundColor Red
    Get-Content $ErrLog -Tail 20 -ErrorAction SilentlyContinue
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    exit 1
}

Write-Host "Dehla Pakad started (PID $($proc.Id))." -ForegroundColor Green
Write-Host "Logs: $OutLog  /  $ErrLog"
Write-Host "Open http://localhost:$Port in your browser (other players use your LAN IP)."
Write-Host "Stop it with:  scripts\windows\stop.ps1"
