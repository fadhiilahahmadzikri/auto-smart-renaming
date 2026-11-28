//! Win32 constants, GUID definitions, COM vtable layouts, FFI imports, and data extractors.

use std::ffi::{c_void, OsString};
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::PathBuf;
use std::ptr::{copy_nonoverlapping, null, null_mut};

pub(crate) type HRESULT = i32;
pub(crate) type BOOL = i32;
pub(crate) type HWND = *mut c_void;
pub(crate) type HMENU = *mut c_void;
pub(crate) type HMODULE = *mut c_void;
pub(crate) type HKEY = *mut c_void;
pub(crate) type HDROP = *mut c_void;
pub(crate) type HICON = *mut c_void;
pub(crate) type HBITMAP = *mut c_void;
pub(crate) type HDC = *mut c_void;

pub(crate) const S_OK: HRESULT = 0;
pub(crate) const S_FALSE: HRESULT = 1;
pub(crate) const E_NOINTERFACE: HRESULT = -2147467262; // 0x80004002
pub(crate) const E_POINTER: HRESULT = -2147467261; // 0x80004003
pub(crate) const E_FAIL: HRESULT = -2147467259; // 0x80004005
pub(crate) const E_INVALIDARG: HRESULT = -2147024809; // 0x80070057
pub(crate) const E_NOTIMPL: HRESULT = -2147467263; // 0x80004001
pub(crate) const CLASS_E_NOAGGREGATION: HRESULT = -2147221232; // 0x80040110
pub(crate) const CLASS_E_CLASSNOTAVAILABLE: HRESULT = -2147221231; // 0x80040111

const CF_HDROP: u16 = 15;
const DVASPECT_CONTENT: u32 = 1;
const TYMED_HGLOBAL: u32 = 1;
pub(crate) const CMF_DEFAULTONLY: u32 = 0x0000_0001;
pub(crate) const MIIM_ID: u32 = 0x0000_0002;
pub(crate) const MIIM_STRING: u32 = 0x0000_0040;
pub(crate) const MIIM_BITMAP: u32 = 0x0000_0080;
pub(crate) const MIIM_FTYPE: u32 = 0x0000_0100;
pub(crate) const MFT_STRING: u32 = 0x0000_0000;
pub(crate) const GCS_VERBW: u32 = 0x0004;
pub(crate) const GCS_HELPTEXTW: u32 = 0x0005;
const SIGDN_FILESYSPATH: u32 = 0x8005_8000;
pub(crate) const ECS_ENABLED: u32 = 0x0;
pub(crate) const ECF_DEFAULT: u32 = 0x0;
pub(crate) const CREATE_UNICODE_ENVIRONMENT: u32 = 0x0000_0400;
pub(crate) const GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS: u32 = 0x0000_0004;
pub(crate) const GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT: u32 = 0x0000_0002;

pub(crate) const MENU_TEXT: &str = "Auto Smart Renaming";
pub(crate) const MENU_VERB: &str = "AutoSmartRenaming";
pub(crate) const MENU_TOOLTIP: &str = "Rename selected files with Auto Smart Renaming";
pub(crate) const EXE_FILENAME: &str = "asr.exe";

#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct GUID {
    pub data1: u32,
    pub data2: u16,
    pub data3: u16,
    pub data4: [u8; 8],
}

// {D54A2A7B-7410-4D3E-9162-7A9C3F19B801}
pub(crate) const CLSID_ASR_SHELL_EXT: GUID = GUID {
    data1: 0xD54A_2A7B,
    data2: 0x7410,
    data3: 0x4D3E,
    data4: [0x91, 0x62, 0x7A, 0x9C, 0x3F, 0x19, 0xB8, 0x01],
};

// {00000000-0000-0000-C000-000000000046}
pub(crate) const IID_IUNKNOWN: GUID = GUID {
    data1: 0x0000_0000,
    data2: 0x0000,
    data3: 0x0000,
    data4: [0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46],
};

// {00000001-0000-0000-C000-000000000046}
pub(crate) const IID_ICLASSFACTORY: GUID = GUID {
    data1: 0x0000_0001,
    data2: 0x0000,
    data3: 0x0000,
    data4: [0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46],
};

// {000214E8-0000-0000-C000-000000000046}
pub(crate) const IID_ISHELLEXTINIT: GUID = GUID {
    data1: 0x0002_14E8,
    data2: 0x0000,
    data3: 0x0000,
    data4: [0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46],
};

// {000214E4-0000-0000-C000-000000000046}
pub(crate) const IID_ICONTEXTMENU: GUID = GUID {
    data1: 0x0002_14E4,
    data2: 0x0000,
    data3: 0x0000,
    data4: [0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46],
};

// {A08CE4D0-FA25-44AB-B57C-C7B1C323E0B9}
pub(crate) const IID_IEXPLORERCOMMAND: GUID = GUID {
    data1: 0xA08C_E4D0,
    data2: 0xFA25,
    data3: 0x44AB,
    data4: [0xB5, 0x7C, 0xC7, 0xB1, 0xC3, 0x23, 0xE0, 0xB9],
};

#[repr(C)]
struct FORMATETC {
    cfFormat: u16,
    ptd: *const c_void,
    dwAspect: u32,
    lindex: i32,
    tymed: u32,
}

#[repr(C)]
struct STGMEDIUM {
    tymed: u32,
    hGlobal: *mut c_void,
    pUnkForRelease: *mut c_void,
}

#[repr(C)]
pub(crate) struct MENUITEMINFOW {
    pub(crate) cbSize: u32,
    pub(crate) fMask: u32,
    pub(crate) fType: u32,
    pub(crate) fState: u32,
    pub(crate) wID: u32,
    pub(crate) hSubMenu: HMENU,
    pub(crate) hbmpChecked: *mut c_void,
    pub(crate) hbmpUnchecked: *mut c_void,
    pub(crate) dwItemData: usize,
    pub(crate) dwTypeData: *mut u16,
    pub(crate) cch: u32,
    pub(crate) hbmpItem: *mut c_void,
}

#[repr(C)]
pub(crate) struct CMINVOKECOMMANDINFO {
    pub(crate) cbSize: u32,
    pub(crate) fMask: u32,
    pub(crate) hwnd: HWND,
    pub(crate) lpVerb: *const u8,
    pub(crate) lpParameters: *const u8,
    pub(crate) lpDirectory: *const u8,
    pub(crate) nShow: i32,
    pub(crate) dwHotKey: u32,
    pub(crate) hIcon: *mut c_void,
}

#[repr(C)]
pub(crate) struct STARTUPINFOW {
    pub(crate) cb: u32,
    pub(crate) lpReserved: *mut u16,
    pub(crate) lpDesktop: *mut u16,
    pub(crate) lpTitle: *mut u16,
    pub(crate) dwX: u32,
    pub(crate) dwY: u32,
    pub(crate) dwXSize: u32,
    pub(crate) dwYSize: u32,
    pub(crate) dwXCountChars: u32,
    pub(crate) dwYCountChars: u32,
    pub(crate) dwFillAttribute: u32,
    pub(crate) dwFlags: u32,
    pub(crate) wShowWindow: u16,
    pub(crate) cbReserved2: u16,
    pub(crate) lpReserved2: *mut u8,
    pub(crate) hStdInput: *mut c_void,
    pub(crate) hStdOutput: *mut c_void,
    pub(crate) hStdError: *mut c_void,
}

#[repr(C)]
pub(crate) struct PROCESS_INFORMATION {
    pub(crate) hProcess: *mut c_void,
    pub(crate) hThread: *mut c_void,
    pub(crate) dwProcessId: u32,
    pub(crate) dwThreadId: u32,
}

#[repr(C)]
pub(crate) struct IUnknownVtbl {
    pub(crate) QueryInterface:
        unsafe extern "system" fn(*mut c_void, *const GUID, *mut *mut c_void) -> HRESULT,
    pub(crate) AddRef: unsafe extern "system" fn(*mut c_void) -> u32,
    pub(crate) Release: unsafe extern "system" fn(*mut c_void) -> u32,
}

#[repr(C)]
struct IDataObjectVtbl {
    base: IUnknownVtbl,
    GetData: unsafe extern "system" fn(*mut c_void, *mut FORMATETC, *mut STGMEDIUM) -> HRESULT,
}

#[repr(C)]
struct IShellItemVtbl {
    base: IUnknownVtbl,
    BindToHandler: *const c_void,
    GetParent: *const c_void,
    GetDisplayName: unsafe extern "system" fn(*mut c_void, u32, *mut *mut u16) -> HRESULT,
}

#[repr(C)]
struct IShellItemArrayVtbl {
    base: IUnknownVtbl,
    BindToHandler: *const c_void,
    GetPropertyStore: *const c_void,
    GetPropertyDescriptionList: *const c_void,
    GetAttributes: *const c_void,
    GetCount: unsafe extern "system" fn(*mut c_void, *mut u32) -> HRESULT,
    GetItemAt: unsafe extern "system" fn(*mut c_void, u32, *mut *mut c_void) -> HRESULT,
}

#[link(name = "ole32")]
extern "system" {
    fn CoTaskMemAlloc(cb: usize) -> *mut c_void;
    fn CoTaskMemFree(pv: *mut c_void);
    fn ReleaseStgMedium(pmedium: *mut STGMEDIUM);
}

#[link(name = "shell32")]
extern "system" {
    fn DragQueryFileW(hDrop: HDROP, iFile: u32, lpszFile: *mut u16, cch: u32) -> u32;
}

#[link(name = "user32")]
extern "system" {
    pub(crate) fn InsertMenuItemW(
        hmenu: HMENU,
        item: u32,
        fByPosition: BOOL,
        lpmi: *const MENUITEMINFOW,
    ) -> BOOL;
}

#[link(name = "kernel32")]
extern "system" {
    fn GlobalLock(hMem: *mut c_void) -> *mut c_void;
    fn GlobalUnlock(hMem: *mut c_void) -> BOOL;
    pub(crate) fn GetModuleHandleExW(
        dwFlags: u32,
        lpModuleName: *const u16,
        phModule: *mut HMODULE,
    ) -> BOOL;
    pub(crate) fn GetModuleFileNameW(hModule: HMODULE, lpFilename: *mut u16, nSize: u32) -> u32;
    pub(crate) fn GetCurrentProcessId() -> u32;
    pub(crate) fn CloseHandle(hObject: *mut c_void) -> BOOL;
    pub(crate) fn CreateProcessW(
        lpApplicationName: *const u16,
        lpCommandLine: *mut u16,
        lpProcessAttributes: *const c_void,
        lpThreadAttributes: *const c_void,
        bInheritHandles: BOOL,
        dwCreationFlags: u32,
        lpEnvironment: *const c_void,
        lpCurrentDirectory: *const u16,
        lpStartupInfo: *const STARTUPINFOW,
        lpProcessInformation: *mut PROCESS_INFORMATION,
    ) -> BOOL;
}

pub(crate) fn to_wide(text: &str) -> Vec<u16> {
    OsString::from(text).encode_wide().chain(Some(0)).collect()
}

pub(crate) unsafe fn alloc_cotask_wide(text: &str) -> *mut u16 {
    let wide = to_wide(text);
    let bytes = wide.len() * std::mem::size_of::<u16>();
    let ptr = CoTaskMemAlloc(bytes) as *mut u16;
    if !ptr.is_null() {
        copy_nonoverlapping(wide.as_ptr(), ptr, wide.len());
    }
    ptr
}

pub(crate) unsafe fn extract_hdrop_paths(pdtobj: *mut c_void) -> Vec<PathBuf> {
    let mut result = Vec::new();
    if pdtobj.is_null() {
        return result;
    }
    let vtbl = *(pdtobj as *const *const IDataObjectVtbl);
    let mut fe = FORMATETC {
        cfFormat: CF_HDROP,
        ptd: null(),
        dwAspect: DVASPECT_CONTENT,
        lindex: -1,
        tymed: TYMED_HGLOBAL,
    };
    let mut stm: STGMEDIUM = std::mem::zeroed();
    let hr = ((*vtbl).GetData)(pdtobj, &mut fe, &mut stm);
    if hr < 0 {
        return result;
    }
    let hdrop = GlobalLock(stm.hGlobal) as HDROP;
    if !hdrop.is_null() {
        let count = DragQueryFileW(hdrop, u32::MAX, null_mut(), 0);
        for index in 0..count {
            let needed = DragQueryFileW(hdrop, index, null_mut(), 0);
            if needed == 0 {
                continue;
            }
            let mut buf = vec![0u16; (needed as usize) + 1];
            let written = DragQueryFileW(hdrop, index, buf.as_mut_ptr(), buf.len() as u32);
            if written > 0 {
                buf.truncate(written as usize);
                result.push(PathBuf::from(OsString::from_wide(&buf)));
            }
        }
        GlobalUnlock(stm.hGlobal);
    }
    ReleaseStgMedium(&mut stm);
    result
}

pub(crate) unsafe fn extract_shell_item_array_paths(psi_array: *mut c_void) -> Vec<PathBuf> {
    let mut result = Vec::new();
    if psi_array.is_null() {
        return result;
    }
    let arr_vtbl = *(psi_array as *const *const IShellItemArrayVtbl);
    let mut count: u32 = 0;
    if ((*arr_vtbl).GetCount)(psi_array, &mut count) < 0 {
        return result;
    }
    for index in 0..count {
        let mut item: *mut c_void = null_mut();
        if ((*arr_vtbl).GetItemAt)(psi_array, index, &mut item) < 0 || item.is_null() {
            continue;
        }
        let item_vtbl = *(item as *const *const IShellItemVtbl);
        let mut psz_name: *mut u16 = null_mut();
        if ((*item_vtbl).GetDisplayName)(item, SIGDN_FILESYSPATH, &mut psz_name) >= 0
            && !psz_name.is_null()
        {
            let mut len = 0usize;
            while *psz_name.add(len) != 0 {
                len += 1;
            }
            let slice = std::slice::from_raw_parts(psz_name, len);
            result.push(PathBuf::from(OsString::from_wide(slice)));
            CoTaskMemFree(psz_name as *mut c_void);
        }
        ((*item_vtbl).base.Release)(item);
    }
    result
}
