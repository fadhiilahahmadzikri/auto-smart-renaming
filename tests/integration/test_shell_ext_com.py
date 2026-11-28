"""Integration tests exercising the compiled native Rust COM shell extension DLL."""

from __future__ import annotations

import ctypes
import struct
import sys
from pathlib import Path

import pytest

from autosmartrename.adapters.windows.shell_registry import (
    SHELL_EXT_CLSID,
    SHELL_EXT_DLL_NAME,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only COM DLL test")

_DLL_PATH = (
    Path(__file__).resolve().parents[2]
    / "native"
    / "asr_shell_ext"
    / "target"
    / "release"
    / SHELL_EXT_DLL_NAME
)


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> _Guid:
        raw = bytes.fromhex(text.strip("{}").replace("-", ""))
        return cls(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_ubyte * 8)(*raw[8:16]),
        )


class _FormatEtc(ctypes.Structure):
    _fields_ = [
        ("cfFormat", ctypes.c_uint16),
        ("ptd", ctypes.c_void_p),
        ("dwAspect", ctypes.c_uint32),
        ("lindex", ctypes.c_int32),
        ("tymed", ctypes.c_uint32),
    ]


class _StgMedium(ctypes.Structure):
    _fields_ = [
        ("tymed", ctypes.c_uint32),
        ("hGlobal", ctypes.c_void_p),
        ("pUnkForRelease", ctypes.c_void_p),
    ]


def _vtbl_fn(ptr: ctypes.c_void_p, idx: int, restype, *argtypes: object):  # noqa: ANN202
    vtbl_ptr = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    vtbl = ctypes.cast(vtbl_ptr, ctypes.POINTER(ctypes.c_void_p))
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtbl[idx])


def _build_hdrop_bytes(paths: list[Path]) -> bytes:
    header = struct.pack("<IIIIi", 20, 0, 0, 0, 1)
    body = "".join(f"{p}\0" for p in paths) + "\0"
    return header + body.encode("utf-16-le")


class _FakeDataObject:
    """Minimal IDataObject COM wrapper supplying CF_HDROP with arbitrary file count."""

    def __init__(self, paths: list[Path]) -> None:
        payload = _build_hdrop_bytes(paths)
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]

        self._hglobal = kernel32.GlobalAlloc(0x0042, len(payload))
        mem = kernel32.GlobalLock(self._hglobal)
        ctypes.memmove(mem, payload, len(payload))
        kernel32.GlobalUnlock(self._hglobal)

        qi_type = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.POINTER(_Guid),
            ctypes.POINTER(ctypes.c_void_p),
        )
        addref_type = ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)
        release_type = ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)
        getdata_type = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.POINTER(_FormatEtc),
            ctypes.POINTER(_StgMedium),
        )

        self._callbacks = [
            qi_type(lambda _this, _riid, _ppv: -2147467262),
            addref_type(lambda _this: 1),
            release_type(lambda _this: 1),
            getdata_type(self._get_data),
        ]
        self._vtbl = (ctypes.c_void_p * 4)(
            *[ctypes.cast(cb, ctypes.c_void_p) for cb in self._callbacks]
        )
        self._obj = (ctypes.c_void_p * 1)(ctypes.cast(self._vtbl, ctypes.c_void_p))
        self.ptr = ctypes.c_void_p(ctypes.addressof(self._obj))

    def _get_data(self, _this, fe_ptr, med_ptr) -> int:
        fe = fe_ptr.contents
        if fe.cfFormat != 15:
            return -2147221404
        med = med_ptr.contents
        med.tymed = 1
        med.hGlobal = self._hglobal
        med.pUnkForRelease = None
        return 0


def test_native_com_dll_accepts_250_files_and_exposes_explorer_command(tmp_path: Path) -> None:
    if not _DLL_PATH.is_file():
        pytest.skip(f"Native DLL not built at {_DLL_PATH}")

    dll = ctypes.WinDLL(str(_DLL_PATH))
    dll.DllGetClassObject.argtypes = [
        ctypes.POINTER(_Guid),
        ctypes.POINTER(_Guid),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    dll.DllGetClassObject.restype = ctypes.c_long
    dll.DllCanUnloadNow.restype = ctypes.c_long

    clsid = _Guid.from_str(SHELL_EXT_CLSID)
    iid_cf = _Guid.from_str("{00000001-0000-0000-C000-000000000046}")
    iid_shell_ext_init = _Guid.from_str("{000214E8-0000-0000-C000-000000000046}")
    iid_context_menu = _Guid.from_str("{000214E4-0000-0000-C000-000000000046}")
    iid_explorer_cmd = _Guid.from_str("{A08CE4D0-FA25-44AB-B57C-C7B1C323E0B9}")

    cf = ctypes.c_void_p()
    assert dll.DllGetClassObject(ctypes.byref(clsid), ctypes.byref(iid_cf), ctypes.byref(cf)) == 0

    create_inst = _vtbl_fn(
        cf,
        3,
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.POINTER(_Guid),
        ctypes.POINTER(ctypes.c_void_p),
    )
    ext_init = ctypes.c_void_p()
    assert create_inst(cf, None, ctypes.byref(iid_shell_ext_init), ctypes.byref(ext_init)) == 0

    # Pass 250 files (well beyond the 15-file static Explorer verb limit).
    many_files = [tmp_path / f"img_{i:03d}.png" for i in range(250)]
    data_obj = _FakeDataObject(many_files)
    init_fn = _vtbl_fn(
        ext_init,
        3,
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )
    assert init_fn(ext_init, None, data_obj.ptr, None) == 0

    qi_fn = _vtbl_fn(
        ext_init,
        0,
        ctypes.c_long,
        ctypes.POINTER(_Guid),
        ctypes.POINTER(ctypes.c_void_p),
    )
    ctx_menu = ctypes.c_void_p()
    assert qi_fn(ext_init, ctypes.byref(iid_context_menu), ctypes.byref(ctx_menu)) == 0

    user32 = ctypes.windll.user32
    user32.CreatePopupMenu.restype = ctypes.c_void_p
    user32.DestroyMenu.argtypes = [ctypes.c_void_p]
    hmenu = user32.CreatePopupMenu()
    try:
        query_cm = _vtbl_fn(
            ctx_menu,
            3,
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
        )
        assert query_cm(ctx_menu, hmenu, 0, 1, 100, 0) == 1

        get_cmd_str = _vtbl_fn(
            ctx_menu,
            5,
            ctypes.c_long,
            ctypes.c_size_t,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
        )
        buf = ctypes.create_unicode_buffer(64)
        assert get_cmd_str(ctx_menu, 0, 4, None, buf, 64) == 0
        assert buf.value == "AutoSmartRenaming"
    finally:
        user32.DestroyMenu(hmenu)

    exp_cmd = ctypes.c_void_p()
    assert qi_fn(ext_init, ctypes.byref(iid_explorer_cmd), ctypes.byref(exp_cmd)) == 0
    get_title = _vtbl_fn(
        exp_cmd,
        3,
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_wchar_p),
    )
    title_ptr = ctypes.c_wchar_p()
    assert get_title(exp_cmd, None, ctypes.byref(title_ptr)) == 0
    assert title_ptr.value == "Auto Smart Renaming"
    ctypes.windll.ole32.CoTaskMemFree(title_ptr)

    for iface in (exp_cmd, ctx_menu, ext_init, cf):
        rel = _vtbl_fn(iface, 2, ctypes.c_uint32)
        rel(iface)

    assert dll.DllCanUnloadNow() == 0
