<#
.SYNOPSIS
    Installs Dehla Pakad's Python dependencies into a local virtual
    environment (.venv at the project root). Safe to re-run.
#>
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent (Split-Path -Parent $ScriptDir)
$VenvDir = Join-Path $RootDir ".venv"
$Requirements = Join-Path $RootDir "backend\requirements.txt"

Write-Host "Dehla Pakad - install (Windows)" -ForegroundColor Cyan

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { $pythonCmd = Get-Command py -ErrorAction SilentlyContinue }
if (-not $pythonCmd) {
    Write-Host "Python was not found on PATH. Install Python 3.9+ from https://python.org (check `"Add to PATH`" during install) and re-run this script." -ForegroundColor Red
    exit 1
}
$pythonExe = $pythonCmd.Source
Write-Host "Using $(& $pythonExe --version) at $pythonExe"

if (-not (Test-Path $VenvDir)) {
    Write-Host "Creating virtual environment at $VenvDir ..."
    & $pythonExe -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Failed to create virtual environment." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "Virtual environment already exists at $VenvDir, reusing it."
}

$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Virtual environment looks broken (no python.exe found). Delete $VenvDir and re-run this script." -ForegroundColor Red
    exit 1
}

Write-Host "Upgrading pip..."
& $VenvPython -m pip install --upgrade pip --quiet

Write-Host "Installing backend dependencies from $Requirements ..."
& $VenvPython -m pip install -r $Requirements
if ($LASTEXITCODE -ne 0) {
    Write-Host "Dependency installation failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Install complete." -ForegroundColor Green
Write-Host "Start the server with:  scripts\windows\start.ps1"
