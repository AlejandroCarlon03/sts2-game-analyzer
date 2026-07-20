<#
.SYNOPSIS
    Build STS2Analyzer.exe -- a single double-clickable Windows executable.

.DESCRIPTION
    Regenerates the icon, runs PyInstaller against STS2Analyzer.spec, and
    reports the output size. The result lands in dist\STS2Analyzer.exe and
    needs no Python installation on the target machine.

.EXAMPLE
    .\build.ps1
    .\build.ps1 -Clean
#>
param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

# PyInstaller logs progress to stderr. Under Windows PowerShell 5.1 an
# ErrorActionPreference of "Stop" turns any native-command stderr output into a
# terminating error, so a perfectly good build would abort on its own log
# lines. Native calls below run with this relaxed and are checked via
# $LASTEXITCODE instead.
function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments, [string]$What)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @Arguments
    }
    finally {
        $ErrorActionPreference = $previous
    }
    if ($LASTEXITCODE -ne 0) {
        throw "$What failed with exit code $LASTEXITCODE."
    }
}

if (-not (Test-Path $python)) {
    Write-Error "No virtualenv at .venv. Create one and run: pip install -e .[dev]"
}

if ($Clean) {
    Write-Host "Cleaning build artifacts..." -ForegroundColor DarkGray
    foreach ($dir in @("build", "dist")) {
        $path = Join-Path $root $dir
        if (Test-Path $path) { Remove-Item -Recurse -Force $path }
    }
}

Write-Host "Regenerating icon..." -ForegroundColor Cyan
Invoke-Native $python @((Join-Path $root "tools\make_icon.py")) "Icon generation"

Write-Host "Running PyInstaller (this takes a couple of minutes)..." -ForegroundColor Cyan
Invoke-Native $python @(
    "-m", "PyInstaller",
    (Join-Path $root "STS2Analyzer.spec"),
    "--noconfirm", "--clean"
) "PyInstaller"

$exe = Join-Path $root "dist\STS2Analyzer.exe"
if (-not (Test-Path $exe)) { Write-Error "Build reported success but $exe is missing." }

$sizeMb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host ""
Write-Host "Built: $exe" -ForegroundColor Green
Write-Host "Size:  $sizeMb MB" -ForegroundColor Green
Write-Host ""
Write-Host "Double-click it, or run it from anywhere -- no Python needed." -ForegroundColor DarkGray
Write-Host "First launch takes a few seconds while the one-file bundle unpacks." -ForegroundColor DarkGray
