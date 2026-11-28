//! Native Windows COM shell extension (`IShellExtInit` + `IContextMenu` + `IExplorerCommand`).
//!
//! Bypasses the static registry verb 15-file limit and the 32 KB command-line cap by reading
//! all selected paths via `CF_HDROP` / `IShellItemArray`, writing them to a UTF-8 `--paths-file`,
//! and launching `asr.exe --from-shell --paths-file <tmp> --cleanup-paths-file`.

#![allow(non_snake_case)]
#![allow(non_camel_case_types)]

mod com_handlers;
mod icon;
mod launcher;
mod win32;

use std::ffi::c_void;

pub use win32::GUID;
use win32::HRESULT;

#[no_mangle]
pub unsafe extern "system" fn DllGetClassObject(
    rclsid: *const GUID,
    riid: *const GUID,
    ppv: *mut *mut c_void,
) -> HRESULT {
    com_handlers::get_class_factory(rclsid, riid, ppv)
}

#[no_mangle]
pub extern "system" fn DllCanUnloadNow() -> HRESULT {
    com_handlers::can_unload_now()
}
