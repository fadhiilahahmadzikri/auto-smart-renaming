# scripts/reinstall.ps1 — one-command clean + optional rebuild + install of Auto Smart Renaming
# Usage:
#   ./scripts/reinstall.ps1                  # clean previous install & silently install existing setup
#   ./scripts/reinstall.ps1 -Build           # rebuild first, then clean & silently install
[CmdletBinding()]
param(
    [switch]$Build,
    [switch]$SkipChecks,
    [switch]$AllUsers,
    [switch]$PurgeData,
    [switch]$Interactive,
    [switch]$WithModernShell,
    [switch]$SkipModernShell,
    [switch]$RestartExplorer
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
Set-Location $repoRoot

$setupItem = Get-ChildItem "dist\installer\AutoSmartRenaming-Setup-*.exe" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if ($Build -or -not $setupItem) {
    Write-Host "Building fresh installer..."
    $buildArgs = @{}
    if ($SkipChecks) { $buildArgs["SkipChecks"] = $true }
    & "$PSScriptRoot\build.ps1" @buildArgs
    if ($LASTEXITCODE -ne 0) {
        throw "build.ps1 failed with exit code $LASTEXITCODE"
    }
    $setupItem = Get-ChildItem "dist\installer\AutoSmartRenaming-Setup-*.exe" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
}

if (-not $setupItem) {
    throw "No installer found under dist\installer\"
}

$cleanArgs = @{}
if ($PurgeData) { $cleanArgs["PurgeData"] = $true }
if ($RestartExplorer) { $cleanArgs["RestartExplorer"] = $true }
& "$PSScriptRoot\clean_asr.ps1" @cleanArgs

$installArgs = @()
if (-not $Interactive) {
    $installArgs += @(
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/TASKS=shellmenu,sendto"
    )
    if ($AllUsers) {
        $installArgs += "/ALLUSERS"
    } else {
        $installArgs += "/CURRENTUSER"
    }
}

Write-Host "Installing $($setupItem.Name)..."
$proc = Start-Process $setupItem.FullName -Wait -PassThru -ArgumentList $installArgs
if ($proc.ExitCode -ne 0) {
    throw "Installer failed with exit code $($proc.ExitCode)"
}

$installDir = if ($AllUsers) {
    Join-Path $env:ProgramFiles "Auto Smart Renaming"
} else {
    Join-Path $env:LOCALAPPDATA "Programs\Auto Smart Renaming"
}

$installedExe = Join-Path $installDir "asr.exe"
if (Test-Path -LiteralPath $installedExe) {
    $selfTest = Start-Process $installedExe -ArgumentList "--self-test" -Wait -PassThru
    if ($selfTest.ExitCode -ne 0) {
        throw "Installed self-test failed with exit code $($selfTest.ExitCode)"
    }
    Write-Host "Verified installed app self-test: $installedExe"
}

$unlockKey = Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock" -ErrorAction SilentlyContinue
$devUnlocked = ($unlockKey -and $unlockKey.AllowDevelopmentWithoutDevLicense -eq 1)

if (-not $SkipModernShell -and ($WithModernShell -or $devUnlocked)) {
    if ($devUnlocked) {
        & "$PSScriptRoot\register_modern_shell.ps1" -ExternalLocation $installDir -DevMode
    } else {
        & "$PSScriptRoot\register_modern_shell.ps1" -ExternalLocation $installDir -CreateDevCert
    }
}

Write-Host "Reinstall completed: $installDir"
