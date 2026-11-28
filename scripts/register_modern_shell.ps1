# scripts/register_modern_shell.ps1 — register Sparse MSIX for Win11 top-level menu + Windows Share
[CmdletBinding()]
param(
    [string]$ExternalLocation = "$env:LOCALAPPDATA\Programs\Auto Smart Renaming",
    [switch]$DevMode,
    [switch]$CreateDevCert,
    [switch]$Unregister
)

$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..")

function Find-SdkTool {
    param([Parameter(Mandatory)][string]$ToolName)
    $found = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\$ToolName" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $found) {
        throw "Windows SDK $ToolName not found."
    }
    return $found.FullName
}

function Write-StagedManifest {
    param(
        [Parameter(Mandatory)][string]$StageDir,
        [Parameter(Mandatory)][string]$Version4
    )
    Remove-Item -LiteralPath $StageDir -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item -Recurse -Force "installer\sparse_msix" $StageDir
    $manifestPath = Join-Path $StageDir "AppxManifest.xml"
    $raw = Get-Content -LiteralPath $manifestPath -Raw -Encoding utf8
    $updated = $raw -creplace '(<Identity\b[^>]*?\b)Version="[^"]+"', "`${1}Version=`"$Version4`""
    Set-Content -Path $manifestPath -Value $updated -Encoding utf8

    # Ensure all multi-scale/targetsize tiles exist before compiling PRI index.
    uv run python scripts/gen_msix_assets.py (Join-Path $StageDir "Assets") | Out-Null

    $makepri = Find-SdkTool -ToolName "makepri.exe"
    $priConfig = Join-Path $StageDir "priconfig.xml"
    $priOut = Join-Path $StageDir "resources.pri"
    & $makepri createconfig /cf $priConfig /dq en-US /o | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "makepri createconfig failed" }
    & $makepri new /pr $StageDir /cf $priConfig /mn $manifestPath /of $priOut /o | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "makepri new failed" }
    Remove-Item -LiteralPath $priConfig -Force -ErrorAction SilentlyContinue

    return $manifestPath
}

function Sync-SparseAssetsToExternalLocation {
    param(
        [Parameter(Mandatory)][string]$StageDir,
        [Parameter(Mandatory)][string]$TargetDir
    )
    $srcPri = Join-Path $StageDir "resources.pri"
    $srcAssets = Join-Path $StageDir "Assets"
    if (Test-Path -LiteralPath $srcPri) {
        Copy-Item -LiteralPath $srcPri -Destination (Join-Path $TargetDir "resources.pri") -Force
    }
    if (Test-Path -LiteralPath $srcAssets) {
        $dstAssets = Join-Path $TargetDir "Assets"
        Remove-Item -LiteralPath $dstAssets -Recurse -Force -ErrorAction SilentlyContinue
        Copy-Item -LiteralPath $srcAssets -Destination $dstAssets -Recurse -Force
    }
}

$packageName = "AutoSmartRenaming.Desktop"
if ($Unregister) {
    $pkg = Get-AppxPackage -Name $packageName -ErrorAction SilentlyContinue
    if ($pkg) {
        Remove-AppxPackage -Package $pkg.PackageFullName
        Write-Host "Unregistered $packageName"
    } else {
        Write-Host "$packageName is not registered."
    }
    foreach ($extra in @(".shell_msix", "Assets", "resources.pri")) {
        $target = Join-Path $ExternalLocation $extra
        if (Test-Path -LiteralPath $target) {
            Remove-Item -LiteralPath $target -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    exit 0
}

if (-not (Test-Path -LiteralPath (Join-Path $ExternalLocation "asr.exe"))) {
    throw "asr.exe not found at '$ExternalLocation'. Install Auto Smart Renaming first or pass -ExternalLocation."
}
if (-not (Test-Path -LiteralPath (Join-Path $ExternalLocation "asr_shell_ext.dll"))) {
    throw "asr_shell_ext.dll not found at '$ExternalLocation'."
}

$version = (uv run python -c "import tomllib,pathlib;print(tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])").Trim()
$version4 = "$([regex]::Match($version, '^\d+\.\d+\.\d+').Value).0"

$devUnlocked = $false
$unlockKey = Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock" -ErrorAction SilentlyContinue
if ($unlockKey -and $unlockKey.AllowDevelopmentWithoutDevLicense -eq 1) {
    $devUnlocked = $true
}

if ($DevMode -or (-not $CreateDevCert -and -not $env:SIGNTOOL_ARGS -and $devUnlocked)) {
    $existing = Get-AppxPackage -Name $packageName -ErrorAction SilentlyContinue
    if ($existing) {
        Remove-AppxPackage -Package $existing.PackageFullName
    }
    $stageDir = Join-Path $ExternalLocation ".shell_msix"
    $manifestPath = Write-StagedManifest -StageDir $stageDir -Version4 $version4
    Sync-SparseAssetsToExternalLocation -StageDir $stageDir -TargetDir $ExternalLocation

    Add-AppxPackage -Register $manifestPath -ExternalLocation $ExternalLocation -ForceApplicationShutdown
    Write-Host "Registered DevMode Sparse MSIX (Win11 top-level menu + ShareTarget + resources.pri) for '$ExternalLocation'"
    exit 0
}

$makeappx = Find-SdkTool -ToolName "makeappx.exe"
$signtool = Find-SdkTool -ToolName "signtool.exe"

$stageDir = Join-Path "build" "sparse_msix_stage"
$null = Write-StagedManifest -StageDir $stageDir -Version4 $version4
Sync-SparseAssetsToExternalLocation -StageDir $stageDir -TargetDir $ExternalLocation

$msixPath = "dist\installer\AutoSmartRenaming-Shell-$version.msix"
New-Item -ItemType Directory -Force (Split-Path $msixPath -Parent) | Out-Null
& $makeappx pack /d $stageDir /p $msixPath /o /nv
if ($LASTEXITCODE -ne 0) { throw "makeappx failed" }

if ($CreateDevCert) {
    $cert = Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -eq "CN=AutoSmartRenaming" } | Select-Object -First 1
    if (-not $cert) {
        $cert = New-SelfSignedCertificate -Type Custom -Subject "CN=AutoSmartRenaming" `
            -KeyUsage DigitalSignature -FriendlyName "AutoSmartRenaming Dev Cert" `
            -CertStoreLocation "Cert:\CurrentUser\My" -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
        $cerFile = Join-Path "build" "AutoSmartRenaming-Dev.cer"
        Export-Certificate -Cert $cert -FilePath $cerFile | Out-Null
        Import-Certificate -FilePath $cerFile -CertStoreLocation "Cert:\CurrentUser\Root" | Out-Null
    }
    & $signtool sign /fd SHA256 /sha1 $cert.Thumbprint $msixPath
    if ($LASTEXITCODE -ne 0) { throw "signtool failed" }
} elseif ($env:SIGNTOOL_ARGS) {
    & $signtool (@("sign") + ($env:SIGNTOOL_ARGS -split ' ') + @($msixPath))
    if ($LASTEXITCODE -ne 0) { throw "signtool failed" }
} else {
    throw "Sparse MSIX requires Developer Mode (-DevMode), -CreateDevCert, or SIGNTOOL_ARGS."
}

Add-AppxPackage -Path $msixPath -ExternalLocation $ExternalLocation -ForceApplicationShutdown
Write-Host "Registered signed Sparse MSIX (Win11 top-level menu + ShareTarget) for '$ExternalLocation'"
