# scripts/build.ps1 — usage: ./scripts/build.ps1 [-Sign] [-SkipChecks]
[CmdletBinding()]
param(
    [switch]$Sign,
    [switch]$SkipChecks
)

$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..")

function Invoke-Checked {
    param(
        [Parameter(Mandatory)][string]$File,
        [string[]]$ArgumentList = @()
    )
    & $File @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$File $($ArgumentList -join ' ') failed with exit code $LASTEXITCODE"
    }
}

$version = (uv run python -c "import tomllib,pathlib;print(tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])").Trim()
$numeric = [regex]::Match($version, '^\d+\.\d+\.\d+').Value
if (-not $numeric) {
    throw "Version '$version' must start with MAJOR.MINOR.PATCH"
}
$version4 = "$numeric.0"

Remove-Item -Recurse -Force dist, build -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force build | Out-Null
New-Item -ItemType Directory -Force dist | Out-Null

$logPath = Resolve-Path "dist" | ForEach-Object { Join-Path $_ "build.log" }
Start-Transcript -Path $logPath -Force | Out-Null
try {
    Write-Host "Building Auto Smart Renaming $version"

    Invoke-Checked uv @("sync", "--locked")

    Write-Host "Building native Rust COM shell extension..."
    Invoke-Checked cargo @("build", "--manifest-path", "native\asr_shell_ext\Cargo.toml", "--release")

    if (-not $SkipChecks) {
        Invoke-Checked uv @("run", "ruff", "check", ".")
        Invoke-Checked uv @("run", "ruff", "format", "--check", ".")
        Invoke-Checked uv @("run", "mypy", "src")
        Invoke-Checked uv @("run", "lint-imports")
        Invoke-Checked uv @("run", "pytest", "-q", "--benchmark-disable")
    }

    Invoke-Checked uv @("run", "python", "scripts/gen_schema.py")
    Invoke-Checked uv @("run", "python", "scripts/gen_msix_assets.py")
    Invoke-Checked uv @("run", "python", "scripts/render_version_info.py")
    Invoke-Checked uv @("run", "pyinstaller", "--noconfirm", "--clean", "installer/asr.spec")

    Copy-Item "native\asr_shell_ext\target\release\asr_shell_ext.dll" "dist\asr\asr_shell_ext.dll" -Force

    $frozenExe = "dist\asr\asr.exe"
    $frozenDll = "dist\asr\asr_shell_ext.dll"
    if (-not (Test-Path $frozenExe)) {
        throw "Frozen executable missing at $frozenExe"
    }
    if (-not (Test-Path $frozenDll)) {
        throw "Native COM shell DLL missing at $frozenDll"
    }

    $p = Start-Process $frozenExe -ArgumentList "--self-test" -Wait -PassThru
    if ($p.ExitCode -ne 0) {
        throw "Frozen self-test failed (exit $($p.ExitCode))"
    }

    if ($Sign) {
        if (-not $env:SIGNTOOL_ARGS) {
            throw "SIGNTOOL_ARGS environment variable must be set when using -Sign"
        }
        Invoke-Checked signtool (@("sign") + ($env:SIGNTOOL_ARGS -split ' ') + @($frozenDll, $frozenExe))
    }

    $iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
    if (-not $iscc) {
        $candidates = @(
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        )
        $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $iscc) {
        throw "ISCC.exe not found. Install Inno Setup 6."
    }

    $isccArgs = @(
        "/DAppVersion=$version",
        "/DAppVersion4=$version4",
        "/DBuildDir=..\dist\asr"
    )
    if ($Sign) {
        $isccArgs += "/DSign"
        $isccArgs += "/Sasrsign=signtool.exe sign $($env:SIGNTOOL_ARGS) `$f"
    }
    $isccArgs += "installer\installer.iss"
    Invoke-Checked $iscc $isccArgs

    $setup = "dist\installer\AutoSmartRenaming-Setup-$version.exe"
    if (-not (Test-Path $setup)) {
        throw "Installer output missing at $setup"
    }
    $hash = (Get-FileHash -Algorithm SHA256 $setup).Hash.ToLower()
    "$hash  $(Split-Path $setup -Leaf)" | Set-Content "$setup.sha256" -Encoding ascii
    Write-Host "Done: $setup"
}
finally {
    Stop-Transcript | Out-Null
}
