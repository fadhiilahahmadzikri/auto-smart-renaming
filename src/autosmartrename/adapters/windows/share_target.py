"""Windows Share Target (windows.shareTarget) activation extraction via WinRT."""

from __future__ import annotations

import asyncio
import ctypes
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from winrt.windows.applicationmodel import AppInstance
from winrt.windows.applicationmodel.activation import (
    ActivationKind,
    ShareTargetActivatedEventArgs,
)
from winrt.windows.applicationmodel.datatransfer import StandardDataFormats
from winrt.windows.storage import IStorageItem, StorageFile, StorageFolder

if TYPE_CHECKING:
    import logging

_ERROR_SUCCESS = 0
_ERROR_INSUFFICIENT_BUFFER = 122


def _extract_storage_item_path(item: IStorageItem) -> Path | None:
    try:
        storage_file = item.as_(StorageFile)
        return Path(storage_file.path) if storage_file.path else None
    except OSError:
        pass
    try:
        storage_folder = item.as_(StorageFolder)
        return Path(storage_folder.path) if storage_folder.path else None
    except OSError:
        return None


def has_package_identity() -> bool:
    """Return True when running with Windows AppX/Sparse MSIX package identity."""
    if sys.platform != "win32":
        return False
    length = ctypes.c_uint32(0)
    get_pkg = ctypes.windll.kernel32.GetCurrentPackageFullName
    rc = int(get_pkg(ctypes.byref(length), None))
    return rc in {_ERROR_SUCCESS, _ERROR_INSUFFICIENT_BUFFER}


async def _collect_shared_storage_paths(logger: logging.Logger) -> tuple[Path, ...] | None:
    activated = AppInstance.get_activated_event_args()
    if activated is None or activated.kind != ActivationKind.SHARE_TARGET:
        return None

    share_args = activated.as_(ShareTargetActivatedEventArgs)
    operation = share_args.share_operation
    operation.report_started()
    collected: list[Path] = []
    try:
        data_view = operation.data
        if data_view.contains(StandardDataFormats.storage_items):
            storage_items = await data_view.get_storage_items_async()
            for item in storage_items:
                resolved_path = _extract_storage_item_path(item)
                if resolved_path is not None:
                    collected.append(resolved_path)
        operation.report_completed()
    except Exception as exc:  # pragma: no cover - defensive OS share boundary
        logger.exception("Failed reading Windows Share payload")
        operation.report_error(str(exc))
        return ()
    return tuple(collected)


def extract_share_target_paths(logger: logging.Logger) -> tuple[Path, ...] | None:
    """Extract file paths when activated from Windows Share, or return None otherwise."""
    if not has_package_identity():
        return None
    try:
        return asyncio.run(_collect_shared_storage_paths(logger))
    except Exception:
        logger.exception("Unable to inspect WinRT ShareTarget activation")
        return None
