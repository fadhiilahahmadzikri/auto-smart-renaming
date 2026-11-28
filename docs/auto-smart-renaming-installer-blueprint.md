# Packaging & Installer Blueprint — Auto Smart Renaming

> **Companion to:** `auto-smart-renaming-blueprint.md` · **Target:** Windows 10 22H2 / Windows 11 (x64)
> **Pipeline:** Python app → **PyInstaller (onedir)** → **Inno Setup 6** → signed `Setup.exe`

---

## 0. Summary & Decisions

The user-facing deliverable is **one file**: `AutoSmartRenaming-Setup-<version>.exe`. Running it installs the app, registers the Explorer right-click entry, and creates a clean uninstaller.

| Decision | Choice | Rationale |
|---|---|---|
| App bundle format | PyInstaller **onedir** (inside the installer) | The tool is launched from a context menu — startup latency matters. A *onefile* exe unpacks to a temp folder on every launch (slow, and a common AV trigger). The installer still ships as a single `.exe`. |
| Installer | **Inno Setup 6.3+** (check current stable) | Mature, scriptable, per-user install, clean uninstall, silent mode for CI. |
| Install scope | **Per-user by default** (no admin), all-users optional | No UAC prompt; works on locked-down machines. Same script supports both via `HKA`. |
| Shell integration | Declarative `[Registry]` entries in the installer | Inno tracks and removes them automatically on uninstall. |
| Updates | **Manual** (download newer installer, run it — in-place upgrade) | The app has no network access by design (see main blueprint, §1.2 #5). |
| Signing | Authenticode on `asr.exe` **and** the installer/uninstaller | Baseline for SmartScreen and enterprise trust. |
| Build/Release | One PowerShell script locally, same script in GitHub Actions | One path to production, no "works on my machine". |

---

## 1. Artifacts

| Artifact | Name | Notes |
|---|---|---|
| Installer | `AutoSmartRenaming-Setup-<version>.exe` | The only file end users need |
| Checksum | `AutoSmartRenaming-Setup-<version>.exe.sha256` | Published beside the installer |
| App bundle (intermediate) | `dist/asr/` → `asr.exe` + `_internal/` | Not distributed on its own |
| Build log | `dist/build.log` | Kept as CI artifact |

Versioning: **SemVer**, single source of truth = `pyproject.toml`. Git tag `vX.Y.Z` triggers the release workflow. `CHANGELOG.md` updated per release.

---

## 2. Pipeline Overview

```text
 pyproject.toml (version)
        │
        ▼
 ┌───────────────┐   ┌────────────────┐   ┌──────────────────┐   ┌──────────────┐
 │ quality gates │ → │  PyInstaller   │ → │  sign asr.exe    │ → │ Inno Setup   │
 │ ruff/mypy/    │   │  onedir bundle │   │  (Authenticode)  │   │ ISCC compile │
 │ pytest        │   │  + self-test   │   └──────────────────┘   └──────┬───────┘
 └───────────────┘   └────────────────┘                                 ▼
                                                      sign Setup.exe + uninstaller
                                                                        ▼
                                              SHA-256 → smoke install/uninstall → release
```

---

## 3. Repository Additions

```text
installer/
├── asr.spec                    # PyInstaller spec
├── launcher.py                 # frozen entry point (absolute imports)
├── installer.iss               # Inno Setup script (UTF-8 with BOM)
├── version_info.txt.tmpl       # Windows version resource template
├── assets/
│   └── asr.ico                 # multi-size: 16, 24, 32, 48, 64, 128, 256
└── languages/
    └── Indonesian.isl          # vendored unofficial translation (optional)
scripts/
├── build.ps1                   # end-to-end local/CI build
├── render_version_info.py      # pyproject → version resource
└── smoke_install.ps1           # silent install → verify → uninstall → verify
docs/
├── context.schema.json         # shipped with the app (generated)
└── context.sample.json         # shipped with the app
tests/
└── contract/
    └── test_installer_contract.py   # keeps .iss and Python constants in sync
.github/workflows/
└── release.yml
```

---

## 4. Prerequisites

| Tool | Purpose |
|---|---|
| Windows 10/11 x64 build machine or `windows-latest` runner | Real Windows semantics |
| Python 3.12+ and **uv** | Reproducible env from `uv.lock` |
| **PyInstaller** (dev dependency group) | Freeze the app |
| **Inno Setup 6.3+** (`ISCC.exe`) | Compile the installer |
| Code-signing credentials (when publishing) | See §8 |
| Windows Sandbox or a clean VM | Clean-machine testing (§13) |

---

## 5. Stage 1 — Freeze the App (PyInstaller)

### 5.1 Why a launcher script

Frozen apps run the entry script as a top-level module, so relative imports break. Keep a tiny launcher with an absolute import:

```python
# installer/launcher.py
from autosmartrename.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
```

### 5.2 Spec file

```python
# installer/asr.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent  # SPECPATH is provided by PyInstaller
SRC = ROOT / "src" / "autosmartrename"

a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(SRC / "config" / "defaults.toml"), "autosmartrename/config"),
        (str(SRC / "ui" / "resources"), "autosmartrename/ui/resources"),
    ],
    hiddenimports=[],
    excludes=[
        "tkinter",
        "unittest",
        "pydoc",
        # Qt modules the app never imports:
        "PyQt6.QtWebEngineCore",
        "PyQt6.QtWebEngineWidgets",
        "PyQt6.QtQml",
        "PyQt6.QtQuick",
        "PyQt6.QtMultimedia",
        "PyQt6.QtSql",
        "PyQt6.QtPdf",
        "PyQt6.QtBluetooth",
        "PyQt6.QtNfc",
        "PyQt6.Qt3DCore",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # onedir
    name="asr",
    console=False,  # GUI subsystem: no console window
    icon=str(ROOT / "installer" / "assets" / "asr.ico"),
    version=str(ROOT / "build" / "version_info.txt"),  # rendered by script
    upx=False,  # UPX hurts startup and raises AV false positives
    uac_admin=False,  # never request elevation
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="asr",  # → dist/asr/
)
```

### 5.3 Rules for frozen builds

- **Load data files via `importlib.resources`**, never via `__file__` + relative paths: `files("autosmartrename.config") / "defaults.toml"`. The destination paths in `datas` above must match the package paths.
- **Never write into the install directory** (it may be under `Program Files`). All writes go to `%APPDATA%` / `%LOCALAPPDATA%` via `platformdirs`.
- **Windowed mode has no console:** `sys.stdout` / `sys.stderr` can be `None`, so `print()` or argparse output can crash. Route everything through `logging`, and install a global `sys.excepthook` that logs the traceback and shows one friendly dialog.
- **Prune Qt:** after the first build, inspect `dist/asr/_internal/PyQt6/Qt6/` and remove plugins/translations the app never loads (via hook config or a post-`COLLECT` step). Re-run the smoke tests after pruning and track bundle size over time. Expect tens of MB; measure rather than guess.
- **Optional:** embed a manifest with `longPathAware` (also requires the OS `LongPathsEnabled` policy) if long-path support is turned on in config.

### 5.4 Version resource

A version resource gives the exe proper *Details → File version* metadata and helps reputation systems.

```text
# installer/version_info.txt.tmpl
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=(@MAJOR@, @MINOR@, @PATCH@, 0),
    prodvers=(@MAJOR@, @MINOR@, @PATCH@, 0),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '@COMPANY@'),
      StringStruct('FileDescription', '@NAME@'),
      StringStruct('FileVersion', '@VERSION@'),
      StringStruct('InternalName', 'asr'),
      StringStruct('LegalCopyright', '@COPYRIGHT@'),
      StringStruct('OriginalFilename', 'asr.exe'),
      StringStruct('ProductName', '@NAME@'),
      StringStruct('ProductVersion', '@VERSION@')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
```

`scripts/render_version_info.py` reads `pyproject.toml` and replaces the `@…@` tokens, writing `build/version_info.txt`. No version number is typed by hand anywhere else.

### 5.5 Built-in `--self-test`

Because the exe is windowed (no stdout), CI needs an exit-code-based check. The app exposes `asr.exe --self-test` which verifies, then exits `0` (ok) or non-zero:

1. `defaults.toml` is found through `importlib.resources` and passes schema validation.
2. The pure core can plan a tiny in-memory rename.
3. A `QApplication` can be constructed (Qt platform plugin loads) and a hidden main window instantiated.
4. The IPC server can listen and close using a throw-away name.

Failures are written to the log. This catches missing data files, missing Qt plugins, and pruning mistakes **before** an installer is ever built.

---

## 6. Stage 2 — Build the Installer (Inno Setup)

### 6.1 Script

Save as **UTF-8 with BOM** (required if the script contains non-ASCII characters). Generate the `AppId` GUID **once** (`[guid]::NewGuid()`) and **never change it** — it identifies the product for upgrades and uninstall.

```iss
; installer/installer.iss
; Compile with:
;   ISCC.exe /DAppVersion=0.1.0 /DAppVersion4=0.1.0.0 /DBuildDir=..\dist\asr installer\installer.iss
; Optional signing: add /DSign and /Sasrsign="<signtool command with $f>"

#ifndef AppVersion
  #error "Pass /DAppVersion=x.y.z"
#endif
#ifndef AppVersion4
  #error "Pass /DAppVersion4=x.y.z.0"
#endif
#ifndef BuildDir
  #define BuildDir "..\dist\asr"
#endif

#define AppName       "Auto Smart Renaming"
#define AppExeName    "asr.exe"
#define AppPublisher  "Your Name or Company"
#define AppURL        "https://example.com/auto-smart-renaming"
; The next two MUST equal the Python constants (enforced by tests/contract):
#define AppDataDir    "AutoSmartRenaming"
#define ShellKeyName  "AutoSmartRenaming"

[Setup]
AppId={{REPLACE-WITH-GUID-GENERATED-ONCE}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
VersionInfoVersion={#AppVersion4}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup

; --- install location & privileges (per-user by default, all-users on request)
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045

; --- output
OutputDir=..\dist\installer
OutputBaseFilename=AutoSmartRenaming-Setup-{#AppVersion}
SetupIconFile=assets\asr.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

; --- behavior
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
; LicenseFile=..\LICENSE

#ifdef Sign
SignTool=asrsign
SignedUninstaller=yes
#endif

[Languages]
Name: "english";    MessagesFile: "compiler:Default.isl"
Name: "indonesian"; MessagesFile: "languages\Indonesian.isl"

[Tasks]
Name: "shellmenu"; Description: "Add ""{#AppName}"" to the Explorer right-click menu"; GroupDescription: "Integration:"
Name: "sendto";    Description: "Add to the ""Send to"" menu"; GroupDescription: "Integration:"; Flags: unchecked

[InstallDelete]
; Onedir upgrades must not leave stale DLLs from the previous version behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#BuildDir}\*";               DestDir: "{app}";      Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\context.schema.json"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\context.sample.json"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\LICENSE";                  DestDir: "{app}";      Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{sendto}\{#AppName}";       Filename: "{app}\{#AppExeName}"; Parameters: "--from-sendto"; Tasks: sendto

[Registry]
; HKA = HKCU for per-user installs, HKLM for all-users installs.
Root: HKA; Subkey: "Software\Classes\*\shell\{#ShellKeyName}"; ValueType: string; ValueName: "MUIVerb"; ValueData: "{#AppName}"; Flags: uninsdeletekey; Tasks: shellmenu
Root: HKA; Subkey: "Software\Classes\*\shell\{#ShellKeyName}"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExeName}"",0"; Tasks: shellmenu
Root: HKA; Subkey: "Software\Classes\*\shell\{#ShellKeyName}\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" --from-shell ""%1"""; Tasks: shellmenu
; Add after spike S1 if the chosen delivery strategy needs it:
; Root: HKA; Subkey: "Software\Classes\*\shell\{#ShellKeyName}"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: shellmenu

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent runasoriginaluser unchecked

[Code]
var
  PurgeUserData: Boolean;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if UninstallSilent then
    { Silent uninstall keeps user data unless /PURGE=1 is passed. }
    PurgeUserData := ExpandConstant('{param:PURGE|0}') = '1'
  else
    PurgeUserData := MsgBox(
      'Also remove your settings and undo history?' + #13#10 +
      '(Choose No to keep them for a future installation.)',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and PurgeUserData then
  begin
    DelTree(ExpandConstant('{userappdata}\{#AppDataDir}'), True, True, True);
    DelTree(ExpandConstant('{localappdata}\{#AppDataDir}'), True, True, True);
  end;
end;
```

### 6.2 Design notes

- **`HKA` + `PrivilegesRequiredOverridesAllowed`:** default install is per-user (`%LOCALAPPDATA%\Programs\Auto Smart Renaming`, `HKCU` keys, no UAC). `Setup.exe /ALLUSERS` or the dialog switches to `%ProgramFiles%` + `HKLM` — same script, no duplication.
- **`uninsdeletekey`** removes the whole verb key (including `command`) on uninstall.
- **`[InstallDelete]` on `_internal`** is essential for onedir upgrades; otherwise old DLLs accumulate.
- **`CloseApplications=yes`** uses Windows Restart Manager to close a running instance (the single-instance collector may be alive) before replacing files. If this proves unreliable, add `AppMutex` and have the app create the matching named mutex.
- **Minimal wizard:** no Start-menu-group page, directory page hidden on upgrades, one Tasks page. Same Hick's-Law approach as the app UI.
- **User data is never deleted silently.** Interactive uninstall asks (default **No**); silent uninstall keeps data unless `/PURGE=1`.
- **Indonesian** is an *unofficial* Inno translation: download `Indonesian.isl` from the Inno Setup translations page, vendor it into `installer/languages/`, and review it before shipping. Remove the `[Languages]` line if you prefer English-only.
- **Windows 11:** the verb appears under **"Show more options"**; the installer wizard should say so on the finish page or in the README (see main blueprint §2.8).

---

## 7. Keeping the Installer and the App in Sync

The registry keys exist in two places: `[Registry]` in `installer.iss` (for installed builds) and `shell_registry.py` (for `--install-shell`, portable/dev use). To prevent drift, a **contract test** asserts they agree:

```python
# tests/contract/test_installer_contract.py
import re
from pathlib import Path

from autosmartrename import meta
from autosmartrename.adapters.windows import shell_registry

ISS = Path("installer/installer.iss").read_text(encoding="utf-8-sig")


def _define(name: str) -> str:
    match = re.search(rf'^#define\s+{name}\s+"([^"]+)"', ISS, re.MULTILINE)
    assert match, f"{name} not defined in installer.iss"
    return match.group(1)


def test_app_data_dir_matches() -> None:
    assert _define("AppDataDir") == meta.APP_DIR_NAME


def test_shell_key_matches() -> None:
    assert _define("ShellKeyName") == shell_registry.VERB_KEY


def test_command_line_template_matches() -> None:
    expected = shell_registry.command_template(exe_placeholder="{app}\\asr.exe")
    assert expected in ISS.replace('""', '"')
```

---

## 8. Code Signing

**Why:** unsigned installers trigger SmartScreen warnings and are more likely to be flagged by antivirus; many organizations block them outright.

**What to sign:**
1. `asr.exe` (before Inno packages it).
2. The installer **and** the generated uninstaller (`SignTool` + `SignedUninstaller=yes`).
3. Optionally all bundled `.dll` / `.pyd` files (helps strict environments; not required for most users).

**How:**
- Use RFC 3161 timestamping (`/tr <timestamp-url> /td sha256 /fd sha256`) so signatures stay valid after the certificate expires.
- Since mid-2023, public code-signing keys must live on **hardware/HSM or a managed cloud signing service**. In CI that means a cloud signing service or HSM-backed certificate, or a self-hosted runner with the token attached. Store credentials only in CI secrets, never in the repo.
- Local/dev builds run **unsigned** (`-Sign` switch off). Release builds are signed.

Inno side (command passed to `ISCC.exe`; `$f` is Inno's file placeholder):

```text
/DSign "/Sasrsign=signtool.exe sign <your signtool args> /fd sha256 /tr <timestamp-url> /td sha256 $f"
```

Note: SmartScreen reputation accumulates over time and signing does not guarantee instant trust; plan for the first releases to still show a warning to some users.

---

## 9. Build Script

```powershell
# scripts/build.ps1  —  usage: ./scripts/build.ps1 [-Sign] [-SkipChecks]
[CmdletBinding()]
param([switch]$Sign, [switch]$SkipChecks)

$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..")

function Invoke-Checked {
    param([Parameter(Mandatory)][string]$File, [string[]]$ArgumentList = @())
    & $File @ArgumentList
    if ($LASTEXITCODE -ne 0) { throw "$File failed with exit code $LASTEXITCODE" }
}

# --- version (single source of truth: pyproject.toml)
$version = (uv run python -c "import tomllib,pathlib;print(tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])").Trim()
$numeric = [regex]::Match($version, '^\d+\.\d+\.\d+').Value
if (-not $numeric) { throw "Version '$version' must start with MAJOR.MINOR.PATCH" }
$version4 = "$numeric.0"
Write-Host "Building Auto Smart Renaming $version"

# --- clean
Remove-Item -Recurse -Force dist, build -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force build | Out-Null

# --- quality gates
Invoke-Checked uv @("sync", "--locked")
if (-not $SkipChecks) {
    Invoke-Checked uv @("run", "ruff", "check", ".")
    Invoke-Checked uv @("run", "ruff", "format", "--check", ".")
    Invoke-Checked uv @("run", "mypy", "src")
    Invoke-Checked uv @("run", "lint-imports")
    Invoke-Checked uv @("run", "pytest", "-q")
}

# --- freeze
Invoke-Checked uv @("run", "python", "scripts/render_version_info.py")
Invoke-Checked uv @("run", "pyinstaller", "--noconfirm", "--clean", "installer/asr.spec")

# --- self-test the frozen exe (windowed exe has no stdout: use the exit code)
$p = Start-Process "dist\asr\asr.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Frozen self-test failed (exit $($p.ExitCode))" }

# --- sign app exe
if ($Sign) {
    Invoke-Checked signtool (@("sign") + ($env:SIGNTOOL_ARGS -split ' ') + @("dist\asr\asr.exe"))
}

# --- locate ISCC
$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "ISCC.exe not found. Install Inno Setup 6." }

# --- compile installer
$isccArgs = @("/DAppVersion=$version", "/DAppVersion4=$version4", "/DBuildDir=..\dist\asr")
if ($Sign) {
    $isccArgs += "/DSign"
    $isccArgs += "/Sasrsign=signtool.exe sign $($env:SIGNTOOL_ARGS) `$f"
}
$isccArgs += "installer\installer.iss"
Invoke-Checked $iscc $isccArgs

# --- checksum
$setup = "dist\installer\AutoSmartRenaming-Setup-$version.exe"
$hash = (Get-FileHash -Algorithm SHA256 $setup).Hash.ToLower()
"$hash  $(Split-Path $setup -Leaf)" | Set-Content "$setup.sha256" -Encoding ascii
Write-Host "Done: $setup"
```

---

## 10. CI/CD (GitHub Actions)

```yaml
# .github/workflows/release.yml
name: release
on:
  push:
    tags: ["v*"]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  build:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4          # pin actions to commit SHAs in production
      - uses: astral-sh/setup-uv@v6
        with:
          enable-cache: true
      - name: Install Inno Setup
        run: choco install innosetup --no-progress -y
      - name: Build (unsigned unless signing secrets are configured)
        shell: pwsh
        run: ./scripts/build.ps1
        env:
          SIGNTOOL_ARGS: ${{ secrets.SIGNTOOL_ARGS }}
      - name: Smoke test: silent install → verify → uninstall → verify
        shell: pwsh
        run: ./scripts/smoke_install.ps1
      - uses: actions/upload-artifact@v4
        with:
          name: installer
          path: dist/installer/*
      - name: Publish release
        if: startsWith(github.ref, 'refs/tags/v')
        uses: softprops/action-gh-release@v2
        with:
          files: dist/installer/*
```

When signing is enabled, call `./scripts/build.ps1 -Sign` and provide the signing credentials/tooling the chosen service requires as secrets.

### 10.1 Install/uninstall smoke test

```powershell
# scripts/smoke_install.ps1
$ErrorActionPreference = "Stop"
$setup = (Get-ChildItem dist\installer\AutoSmartRenaming-Setup-*.exe | Select-Object -First 1).FullName
$root  = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$dir   = Join-Path $root "asr-install"
$log   = Join-Path $root "asr-install.log"

# 1) silent per-user install
Start-Process $setup -Wait -ArgumentList @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
    "/TASKS=shellmenu", "/DIR=`"$dir`"", "/LOG=`"$log`""
)

# 2) installed files + shell verb (-LiteralPath: the key name contains '*')
if (-not (Test-Path "$dir\asr.exe")) { throw "asr.exe missing after install" }
$key = 'HKCU:\Software\Classes\*\shell\AutoSmartRenaming'
if (-not (Test-Path -LiteralPath $key)) { throw "Shell verb not registered" }
$cmd = (Get-ItemProperty -LiteralPath "$key\command")."(default)"
if ($cmd -notlike "*$dir*--from-shell*") { throw "Unexpected verb command: $cmd" }

# 3) installed app passes its own self-test
$p = Start-Process "$dir\asr.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Installed self-test failed" }

# 4) silent uninstall
Start-Process "$dir\unins000.exe" -Wait -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")

# The uninstaller re-launches itself from %TEMP% and the original exits early,
# so -Wait returns too soon. Poll until the folder is gone.
$deadline = (Get-Date).AddSeconds(60)
while ((Test-Path $dir) -and ((Get-Date) -lt $deadline)) { Start-Sleep -Milliseconds 500 }

if (Test-Path $dir)                    { throw "Install directory still present" }
if (Test-Path -LiteralPath $key)       { throw "Shell verb not removed" }
Write-Host "Install/uninstall smoke test passed"
```

---

## 11. Install Layout, Upgrade & Uninstall Behavior

| Item | Per-user install (default) | All-users install |
|---|---|---|
| Program files | `%LOCALAPPDATA%\Programs\Auto Smart Renaming\` | `%ProgramFiles%\Auto Smart Renaming\` |
| Shell verb | `HKCU\Software\Classes\*\shell\AutoSmartRenaming` | `HKLM\Software\Classes\*\shell\AutoSmartRenaming` |
| Settings | `%APPDATA%\AutoSmartRenaming\settings.toml` | same (per user) |
| Journal & logs | `%LOCALAPPDATA%\AutoSmartRenaming\{journal,logs}\` | same (per user) |
| Uninstaller | `{app}\unins000.exe` + entry in *Apps & features* | same |

**Upgrade:** run a newer `Setup.exe` → same `AppId` → in-place upgrade; previous install dir is reused; `_internal` is cleared first; registry entries are rewritten; **user data is untouched**.

**Downgrade:** not specially blocked in v1 (user data formats are versioned, so older builds fail with a clear message). Add a `[Code]` guard if this becomes a support burden.

**Uninstall:** removes program files, Start-menu/Send-To shortcuts, and the shell verb; asks before removing user data (default: keep).

**App obligations (so the installer can do its job):**
- Never write into `{app}`.
- Settings/journal/log directory names come from `meta.APP_DIR_NAME` (contract-tested against `AppDataDir`).
- `--from-shell`, `--from-sendto`, `--self-test`, `--install-shell`, `--uninstall-shell` are stable CLI flags (changing one is a breaking change for the installer).

---

## 12. Security & Antivirus Hygiene

- **No UPX**, no packers, no obfuscators.
- **Sign** everything user-facing (§8) and publish the SHA-256 beside each release.
- **Reproducible inputs:** `uv sync --locked` and a committed `uv.lock`; run `pip-audit` (or equivalent) in CI and fail on known-vulnerable dependencies.
- **Build only on clean CI runners**; never ship a binary built on a developer laptop.
- **Least privilege:** `asInvoker`/`uac_admin=False`, per-user install by default, no services, no scheduled tasks, no startup entries.
- **No network code** in the shipped app (also reduces AV heuristics).
- If a vendor flags a release, submit the false-positive report with the signed installer and the hash; keep a note in `docs/` of the outcome.
- Optional: generate an SBOM (CycloneDX) and attach it to each release.

---

## 13. Verification Matrix (release gate)

Test on **clean** machines (Windows Sandbox or fresh VMs), not the dev box:

| # | Scenario | Pass criteria |
|---|---|---|
| 1 | Fresh install, Windows 11, standard user | No UAC; app launches; verb under *Show more options* |
| 2 | Fresh install, Windows 10 22H2 | Same; verb in main context menu |
| 3 | All-users install (admin) | Files in Program Files; `HKLM` verb works for another user |
| 4 | Silent install/uninstall (`/VERYSILENT`) | Exit code 0; no leftovers; log written |
| 5 | Upgrade from previous release | No stale files in `_internal`; settings/journal preserved |
| 6 | Install while app (collector) is running | App closed by Restart Manager; no "file in use" errors |
| 7 | Select 1 / 15 / 16 / 200 files → verb | One window, full batch (per spike S1 decision) |
| 8 | Path with spaces and non-ASCII characters | Verb launches; rename works |
| 9 | Uninstall (interactive) → choose No / Yes | Data kept / removed accordingly |
| 10 | Uninstall (silent) with and without `/PURGE=1` | Data kept / removed accordingly |
| 11 | Missing VC++ runtime on clean image | App starts (runtime bundled); otherwise add the redistributable check |
| 12 | Defender scan + SmartScreen on downloaded installer | No detection; signed publisher shown (if signed) |
| 13 | High DPI (150 %/200 %) + dark mode + keyboard-only | UI legible and operable |
| 14 | Cold start timing | Meets main blueprint §2.6 targets |

---

## 14. Production Release Checklist

- [ ] All quality gates green (`ruff`, `mypy --strict`, `lint-imports`, `pytest`, contract tests)
- [ ] `uv.lock` committed; dependency audit clean
- [ ] Version bumped in `pyproject.toml`; `CHANGELOG.md` updated; tag `vX.Y.Z` created
- [ ] Frozen `--self-test` passes; bundle size within budget
- [ ] `asr.exe`, installer, and uninstaller **signed and timestamped**
- [ ] Installer smoke test (silent install → verify → uninstall → verify) passes in CI
- [ ] Verification matrix (§13) executed on clean Windows 10 and 11
- [ ] SHA-256 published; release notes mention the Windows 11 "Show more options" behavior
- [ ] `AppId` unchanged since the first release
- [ ] Rollback plan: previous release installer remains downloadable

---

## 15. Troubleshooting Guide

| Symptom | Likely cause | Fix |
|---|---|---|
| Right-click entry missing on Windows 11 | Verb is in the classic menu | Shift+F10 / "Show more options" (native menu = later milestone) |
| Entry missing after install | `shellmenu` task unchecked | Re-run installer and tick the task, or `asr --install-shell` |
| One window per selected file | IPC collector not active | Check collector debounce and named-pipe name; see spike S1 notes |
| "Unknown publisher" warning | Unsigned build | Sign (§8); reputation builds over time |
| Silent uninstall seems to finish instantly | Uninstaller re-launches from `%TEMP%` | Poll for folder removal (see smoke script) |
| App fails to start on a clean machine | Missing DLL / data file / Qt plugin | Run `--self-test`; check log; re-check pruning and `datas` paths |
| Stale behavior after upgrade | Old files in `_internal` | Confirm `[InstallDelete]` entry is present |
| Inno compile error on non-ASCII text | Script not saved as UTF-8 with BOM | Re-save with BOM |

---

## 16. Open Decisions

1. **Signing route and budget:** managed cloud signing vs. HSM-backed OV/EV certificate vs. ship unsigned for early testers.
2. **Default install scope:** per-user (proposed) vs. all-users.
3. **Installer languages:** English only, or English + the unofficial Indonesian translation (needs review).
4. **`MultiSelectModel` and Send-To defaults:** finalize after spike S1 (main blueprint §2.8).
5. **VC++ redistributable:** rely on PyInstaller's bundled runtime DLLs (proposed) or add an explicit redistributable check/bundle after clean-VM tests.
6. **Auto-update:** keep out of scope (no-network principle) or introduce an explicit, opt-in update checker later.
