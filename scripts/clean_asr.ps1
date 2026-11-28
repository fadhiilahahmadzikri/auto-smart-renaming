# scripts/clean_asr.ps1 — uninstall and remove Auto Smart Renaming artifacts for clean upgrades
# Usage:
#   ./scripts/clean_asr.ps1
#   ./scripts/clean_asr.ps1 -PurgeData -RestartExplorer
#   ./scripts/clean_asr.ps1 -PurgeData -CleanBuild -RemoveDevCert
[CmdletBinding()]
param(
    [switch]$PurgeData,
    [switch]$CleanBuild,
    [switch]$RemoveDevCert,
    [switch]$RestartExplorer,
    [switch]$KeepExplorer
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path

$appName = "Auto Smart Renaming"
$appDataDir = "AutoSmartRenaming"
$shellKeyName = "AutoSmartRenaming"
$shellExtDll = "asr_shell_ext.dll"
$appId = "{EDC2E149-1086-42A3-998B-227645D43B6D}_is1"
$shellExtClsid = "{D54A2A7B-7410-4D3E-9162-7A9C3F19B801}"
$msixPackageName = "AutoSmartRenaming.Desktop"
$devCertSubject = "CN=AutoSmartRenaming"

function Remove-RegistryTreeSafe {
    param(
        [Parameter(Mandatory)][Microsoft.Win32.RegistryHive]$Hive,
        [Parameter(Mandatory)][Microsoft.Win32.RegistryView]$View,
        [Parameter(Mandatory)][string]$Subkey
    )
    $baseKey = [Microsoft.Win32.RegistryKey]::OpenBaseKey($Hive, $View)
    try {
        $existing = $baseKey.OpenSubKey($Subkey, $false)
        if ($null -eq $existing) {
            return
        }
        $existing.Close()
        try {
            $baseKey.DeleteSubKeyTree($Subkey, $false)
            Write-Host "Removed registry key [$Hive/$View]: $Subkey"
        }
        catch [System.UnauthorizedAccessException] {
            Write-Warning "Skipped [$Hive/$View] $Subkey (run as Administrator to remove machine-wide key)."
        }
    }
    finally {
        $baseKey.Dispose()
    }
}

function Get-UninstallInstallDirs {
    $dirs = [System.Collections.Generic.List[string]]::new()
    $targets = @(
        @{ Hive = [Microsoft.Win32.RegistryHive]::CurrentUser; View = [Microsoft.Win32.RegistryView]::Default; Path = "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId" },
        @{ Hive = [Microsoft.Win32.RegistryHive]::LocalMachine; View = [Microsoft.Win32.RegistryView]::Registry64; Path = "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId" },
        @{ Hive = [Microsoft.Win32.RegistryHive]::LocalMachine; View = [Microsoft.Win32.RegistryView]::Registry32; Path = "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId" }
    )
    foreach ($t in $targets) {
        $baseKey = [Microsoft.Win32.RegistryKey]::OpenBaseKey($t.Hive, $t.View)
        try {
            $key = $baseKey.OpenSubKey($t.Path, $false)
            if ($null -ne $key) {
                $loc = $key.GetValue("InstallLocation")
                if ($loc -is [string] -and -not [string]::IsNullOrWhiteSpace($loc)) {
                    $dirs.Add($loc.TrimEnd('\'))
                }
                $key.Close()
            }
        }
        finally {
            $baseKey.Dispose()
        }
    }
    $dirs.Add((Join-Path $env:LOCALAPPDATA "Programs\$appName"))
    $dirs.Add((Join-Path $env:ProgramFiles $appName))
    return $dirs | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique
}

function Test-ShellDllLoadedInExplorer {
    foreach ($proc in (Get-Process -Name "explorer" -ErrorAction SilentlyContinue)) {
        try {
            foreach ($mod in $proc.Modules) {
                if ($mod.ModuleName -ieq $shellExtDll) {
                    return $true
                }
            }
        }
        catch {
            continue
        }
    }
    return $false
}

function Restart-ExplorerShell {
    Write-Host "Restarting Windows Explorer to release shell extension locks and refresh menus..."
    Get-Process -Name "explorer" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 1500
    if (-not (Get-Process -Name "explorer" -ErrorAction SilentlyContinue)) {
        Start-Process "explorer.exe"
        Start-Sleep -Milliseconds 1000
    }
}

Write-Host "Cleaning existing Auto Smart Renaming installation..."

# 1) Stop running app processes so binaries/logs are not locked
$runningAsr = Get-Process -Name "asr" -ErrorAction SilentlyContinue
if ($runningAsr) {
    Write-Host "Stopping running asr.exe processes ($($runningAsr.Id -join ', '))..."
    $runningAsr | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

# 2) Unregister Sparse MSIX if present
$msixPkg = Get-AppxPackage -Name $msixPackageName -ErrorAction SilentlyContinue
if ($msixPkg) {
    Remove-AppxPackage -Package $msixPkg.PackageFullName
    Write-Host "Removed MSIX package: $($msixPkg.PackageFullName)"
}

# 3) Discover install directories before uninstall/registry removal, then run unins000.exe if present
$installDirs = @(Get-UninstallInstallDirs)
foreach ($dir in $installDirs) {
    $uninstaller = Join-Path $dir "unins000.exe"
    if (Test-Path -LiteralPath $uninstaller) {
        Write-Host "Running existing uninstaller: $uninstaller"
        $uninstArgs = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
        if ($PurgeData) { $uninstArgs += "/PURGE=1" }
        $proc = Start-Process $uninstaller -Wait -PassThru -ArgumentList $uninstArgs
        Write-Host "Uninstaller exited with code $($proc.ExitCode)"
        $deadline = (Get-Date).AddSeconds(20)
        while ((Test-Path -LiteralPath $dir) -and ((Get-Date) -lt $deadline)) {
            Start-Sleep -Milliseconds 300
        }
    }
}

# 4) Remove COM, legacy context menu, and Inno uninstall registry entries (HKCU + HKLM)
$classSubkeys = @(
    "Software\Classes\AllFilesystemObjects\shellex\ContextMenuHandlers\$shellKeyName",
    "Software\Classes\CLSID\$shellExtClsid",
    "Software\Classes\*\shell\$shellKeyName",
    "Software\Classes\Directory\shell\$shellKeyName",
    "Software\Classes\Folder\shell\$shellKeyName",
    "Software\Classes\AllFilesystemObjects\shell\$shellKeyName",
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId"
)
foreach ($subkey in $classSubkeys) {
    Remove-RegistryTreeSafe -Hive ([Microsoft.Win32.RegistryHive]::CurrentUser) -View ([Microsoft.Win32.RegistryView]::Default) -Subkey $subkey
    Remove-RegistryTreeSafe -Hive ([Microsoft.Win32.RegistryHive]::LocalMachine) -View ([Microsoft.Win32.RegistryView]::Registry64) -Subkey $subkey
}
Remove-RegistryTreeSafe -Hive ([Microsoft.Win32.RegistryHive]::LocalMachine) -View ([Microsoft.Win32.RegistryView]::Registry32) -Subkey "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId"

# 5) Restart Explorer only if requested or if asr_shell_ext.dll is loaded in explorer.exe
if ($RestartExplorer -or ((Test-ShellDllLoadedInExplorer) -and -not $KeepExplorer)) {
    Restart-ExplorerShell
}

# 6) Delete any orphaned/remaining install folders
foreach ($dir in $installDirs) {
    if (Test-Path -LiteralPath $dir) {
        Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $dir) {
            Write-Warning "Could not fully remove '$dir' (close locked handles or pass -RestartExplorer / run elevated)."
        } else {
            Write-Host "Removed leftover install directory: $dir"
        }
    }
}

# 7) Remove Send To and Start Menu shortcuts
$shortcuts = @(
    (Join-Path $env:APPDATA "Microsoft\Windows\SendTo\$appName.lnk"),
    (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$appName.lnk"),
    (Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\$appName.lnk")
)
foreach ($lnk in $shortcuts) {
    if (Test-Path -LiteralPath $lnk) {
        Remove-Item -LiteralPath $lnk -Force -ErrorAction SilentlyContinue
        Write-Host "Removed shortcut: $lnk"
    }
}

# 8) Clean temporary ASR shell launch files and smoke test artifacts
Get-ChildItem -LiteralPath $env:TEMP -Filter "asr-shell-*.paths" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
foreach ($smokeItem in @((Join-Path $env:TEMP "asr-install-smoke"), (Join-Path $env:TEMP "asr-install-smoke.log"), (Join-Path $env:TEMP "asr-install"), (Join-Path $env:TEMP "asr-install.log"))) {
    if (Test-Path -LiteralPath $smokeItem) {
        Remove-Item -LiteralPath $smokeItem -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "Removed temp artifact: $smokeItem"
    }
}

# 9) Optional purges: user config/logs/undo journal, dev certificate, and repo build outputs
if ($PurgeData) {
    foreach ($dataPath in @((Join-Path $env:APPDATA $appDataDir), (Join-Path $env:LOCALAPPDATA $appDataDir))) {
        if (Test-Path -LiteralPath $dataPath) {
            Remove-Item -LiteralPath $dataPath -Recurse -Force
            Write-Host "Purged user data: $dataPath"
        }
    }
}

if ($RemoveDevCert) {
    foreach ($storePath in @("Cert:\CurrentUser\My", "Cert:\CurrentUser\Root")) {
        Get-ChildItem -LiteralPath $storePath -ErrorAction SilentlyContinue |
            Where-Object { $_.Subject -eq $devCertSubject } |
            ForEach-Object {
                Remove-Item -LiteralPath $_.PSPath -Force
                Write-Host "Removed dev cert from $storePath : $($_.Thumbprint)"
            }
    }
}

if ($CleanBuild) {
    foreach ($buildPath in @((Join-Path $repoRoot "dist"), (Join-Path $repoRoot "build"), (Join-Path $repoRoot "native\asr_shell_ext\target"))) {
        if (Test-Path -LiteralPath $buildPath) {
            Remove-Item -LiteralPath $buildPath -Recurse -Force
            Write-Host "Removed repo build output: $buildPath"
        }
    }
}

Write-Host "Clean completed."
