# scripts/smoke_install.ps1 — silent install -> verify COM shell + SendTo -> self-test -> silent uninstall -> verify
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..")

$setupItem = Get-ChildItem "dist\installer\AutoSmartRenaming-Setup-*.exe" | Select-Object -First 1
if (-not $setupItem) {
    throw "No installer executable found under dist\installer\"
}
$setup = $setupItem.FullName
$root = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$dir = Join-Path $root "asr-install-smoke"
$log = Join-Path $root "asr-install-smoke.log"

Remove-Item -Recurse -Force $dir -ErrorAction SilentlyContinue

# 1) silent per-user install with both shellmenu and sendto tasks
$installProc = Start-Process $setup -Wait -PassThru -ArgumentList @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/CURRENTUSER",
    "/TASKS=shellmenu,sendto",
    "/DIR=`"$dir`"",
    "/LOG=`"$log`""
)
if ($installProc.ExitCode -ne 0) {
    throw "Silent install failed with exit code $($installProc.ExitCode). Check $log"
}

# 2) verify installed binaries, COM handler registry, legacy verb cleanup, and SendTo shortcut
if (-not (Test-Path "$dir\asr.exe")) { throw "asr.exe missing after install" }
if (-not (Test-Path "$dir\asr_shell_ext.dll")) { throw "asr_shell_ext.dll missing after install" }
if (-not (Test-Path "$dir\docs\context.schema.json")) { throw "context.schema.json missing after install" }

$clsid = '{D54A2A7B-7410-4D3E-9162-7A9C3F19B801}'
$inprocKey = "HKCU:\Software\Classes\CLSID\$clsid\InprocServer32"
$handlerKey = 'HKCU:\Software\Classes\AllFilesystemObjects\shellex\ContextMenuHandlers\AutoSmartRenaming'
$legacyKey = 'HKCU:\Software\Classes\*\shell\AutoSmartRenaming'
$sendtoShortcut = Join-Path "$env:APPDATA\Microsoft\Windows\SendTo" "Auto Smart Renaming.lnk"

if (-not (Test-Path -LiteralPath $inprocKey)) { throw "COM InprocServer32 key not registered" }
$dllReg = (Get-ItemProperty -LiteralPath $inprocKey)."(default)"
if ($dllReg -ne "$dir\asr_shell_ext.dll") { throw "Unexpected InprocServer32 path: $dllReg" }

if (-not (Test-Path -LiteralPath $handlerKey)) { throw "ContextMenuHandlers key not registered" }
$handlerClsid = (Get-ItemProperty -LiteralPath $handlerKey)."(default)"
if ($handlerClsid -ne $clsid) { throw "Unexpected ContextMenuHandlers CLSID: $handlerClsid" }

if (Test-Path -LiteralPath $legacyKey) { throw "Legacy *\shell verb should have been removed" }
if (-not (Test-Path -LiteralPath $sendtoShortcut)) { throw "SendTo shortcut missing: $sendtoShortcut" }

# 3) installed app passes built-in self-test
$selfTestProc = Start-Process "$dir\asr.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($selfTestProc.ExitCode -ne 0) {
    throw "Installed self-test failed with exit code $($selfTestProc.ExitCode)"
}

# 4) silent uninstall
$uninstProc = Start-Process "$dir\unins000.exe" -Wait -PassThru -ArgumentList @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART"
)
if ($uninstProc.ExitCode -ne 0) {
    throw "Silent uninstall exited with $($uninstProc.ExitCode)"
}

$deadline = (Get-Date).AddSeconds(60)
while ((Test-Path $dir) -and ((Get-Date) -lt $deadline)) {
    Start-Sleep -Milliseconds 500
}

if (Test-Path $dir) { throw "Install directory still present after uninstall: $dir" }
if (Test-Path -LiteralPath $handlerKey) { throw "ContextMenuHandlers key not removed: $handlerKey" }
if (Test-Path -LiteralPath $inprocKey) { throw "COM InprocServer32 key not removed: $inprocKey" }
if (Test-Path -LiteralPath $sendtoShortcut) { throw "SendTo shortcut not removed: $sendtoShortcut" }
Write-Host "Install/uninstall smoke test passed"
