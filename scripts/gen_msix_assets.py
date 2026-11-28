"""Generate multi-scale and target-size PNG assets for Windows 11 Sparse MSIX."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QIcon

_TARGET_SIZES = (16, 24, 32, 44, 48, 256)
_SMALL_SCALES = (100, 125, 150, 200, 400)
_STANDARD_SCALES = (100, 125, 150, 200)


def _save_scaled(icon: QIcon, out_path: Path, pixels: int) -> None:
    pixmap = icon.pixmap(pixels, pixels)
    if pixmap.width() != pixels or pixmap.height() != pixels:
        pixmap = pixmap.scaled(
            pixels,
            pixels,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    pixmap.toImage().save(str(out_path), "PNG")


def main() -> int:
    """Render all Windows MSIX scale and target-size tile PNGs from installer/assets/asr.ico."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])

    repo_root = Path(__file__).resolve().parent.parent
    ico_path = repo_root / "installer" / "assets" / "asr.ico"
    assets_dir = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else (repo_root / "installer" / "sparse_msix" / "Assets")
    )
    assets_dir.mkdir(parents=True, exist_ok=True)

    icon = QIcon(str(ico_path))
    if icon.isNull():
        raise RuntimeError(f"Unable to load icon at {ico_path}")

    _save_scaled(icon, assets_dir / "StoreLogo.png", 50)
    for scale in _STANDARD_SCALES:
        _save_scaled(icon, assets_dir / f"StoreLogo.scale-{scale}.png", round(50 * scale / 100))

    _save_scaled(icon, assets_dir / "Logo.png", 150)
    for scale in _STANDARD_SCALES:
        _save_scaled(icon, assets_dir / f"Logo.scale-{scale}.png", round(150 * scale / 100))

    _save_scaled(icon, assets_dir / "SmallLogo.png", 44)
    for scale in _SMALL_SCALES:
        _save_scaled(icon, assets_dir / f"SmallLogo.scale-{scale}.png", round(44 * scale / 100))

    for size in _TARGET_SIZES:
        _save_scaled(icon, assets_dir / f"SmallLogo.targetsize-{size}.png", size)
        _save_scaled(
            icon,
            assets_dir / f"SmallLogo.targetsize-{size}_altform-unplated.png",
            size,
        )
        _save_scaled(
            icon,
            assets_dir / f"SmallLogo.targetsize-{size}_altform-lightunplated.png",
            size,
        )

    print(f"Generated MSIX assets in {assets_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
