# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for Auto Smart Renaming (onedir, trimmed Qt + native COM DLL)."""

from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src" / "autosmartrename"

_EXCLUDED_QT_TRANSLATIONS_PREFIX = "PyQt6/Qt6/translations/"
_KEEP_QT_TRANSLATIONS = {"qt_en.qm", "qtbase_en.qm"}
_EXCLUDED_QT_PATH_PARTS = (
    "PyQt6/Qt6/plugins/tls/",
    "PyQt6/Qt6/plugins/networkinformation/",
    "PyQt6/Qt6/plugins/generic/",
    "PyQt6/Qt6/plugins/iconengines/",
)
_EXCLUDED_QT_FILES = {
    "qminimal.dll",
    "qoffscreen.dll",
    "qgif.dll",
    "qicns.dll",
    "qjpeg.dll",
    "qsvg.dll",
    "qtga.dll",
    "qtiff.dll",
    "qwbmp.dll",
    "qwebp.dll",
    "Qt6Svg.dll",
}


def _keep_qt_entry(dest_path: str) -> bool:
    normalized = dest_path.replace("\\", "/")
    filename = normalized.rsplit("/", 1)[-1]
    if filename in _EXCLUDED_QT_FILES:
        return False
    if any(part in normalized for part in _EXCLUDED_QT_PATH_PARTS):
        return False
    if normalized.startswith(_EXCLUDED_QT_TRANSLATIONS_PREFIX):
        return filename in _KEEP_QT_TRANSLATIONS
    return True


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
        "pytest",
        "hypothesis",
        "mypy",
        "ruff",
        "ast_serialize",
        "librt",
        "setuptools",
        "pkg_resources",
        "rich",
        "pygments",
        "click",
        "import_linter",
        "grimp",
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
        "PyQt6.QtSvg",
    ],
    noarchive=False,
)

a.binaries = [entry for entry in a.binaries if _keep_qt_entry(entry[0])]
a.datas = [entry for entry in a.datas if _keep_qt_entry(entry[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="asr",
    console=False,
    icon=str(ROOT / "installer" / "assets" / "asr.ico"),
    version=str(ROOT / "build" / "version_info.txt"),
    upx=False,
    uac_admin=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="asr",
)
