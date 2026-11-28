//! COM implementations for `IShellExtInit`, `IContextMenu`, `IExplorerCommand`, and `IClassFactory`.

use std::ffi::c_void;
use std::path::PathBuf;
use std::ptr::{copy_nonoverlapping, null_mut};
use std::sync::atomic::{AtomicU32, AtomicUsize, Ordering};
use std::sync::Mutex;

use crate::icon::{create_menu_icon_bitmap, delete_gdi_object};
use crate::launcher::{find_asr_exe, launch_asr_with_paths};
use crate::win32::{
    alloc_cotask_wide, extract_hdrop_paths, extract_shell_item_array_paths, to_wide,
    InsertMenuItemW, BOOL, CLASS_E_CLASSNOTAVAILABLE, CLASS_E_NOAGGREGATION, CLSID_ASR_SHELL_EXT,
    CMF_DEFAULTONLY, CMINVOKECOMMANDINFO, ECF_DEFAULT, ECS_ENABLED, E_FAIL, E_INVALIDARG,
    E_NOINTERFACE, E_NOTIMPL, E_POINTER, GCS_HELPTEXTW, GCS_VERBW, GUID, HKEY, HMENU, HRESULT,
    IID_ICLASSFACTORY, IID_ICONTEXTMENU, IID_IEXPLORERCOMMAND, IID_ISHELLEXTINIT, IID_IUNKNOWN,
    IUnknownVtbl, MENUITEMINFOW, MENU_TEXT, MENU_TOOLTIP, MENU_VERB, MFT_STRING, MIIM_BITMAP,
    MIIM_FTYPE, MIIM_ID, MIIM_STRING, S_FALSE, S_OK,
};

static OBJECT_COUNT: AtomicU32 = AtomicU32::new(0);
static LOCK_COUNT: AtomicU32 = AtomicU32::new(0);

#[repr(C)]
struct IShellExtInitVtbl {
    base: IUnknownVtbl,
    Initialize:
        unsafe extern "system" fn(*mut c_void, *const c_void, *mut c_void, HKEY) -> HRESULT,
}

#[repr(C)]
struct IContextMenuVtbl {
    base: IUnknownVtbl,
    QueryContextMenu: unsafe extern "system" fn(*mut c_void, HMENU, u32, u32, u32, u32) -> HRESULT,
    InvokeCommand: unsafe extern "system" fn(*mut c_void, *const CMINVOKECOMMANDINFO) -> HRESULT,
    GetCommandString:
        unsafe extern "system" fn(*mut c_void, usize, u32, *const u32, *mut u8, u32) -> HRESULT,
}

#[repr(C)]
struct IExplorerCommandVtbl {
    base: IUnknownVtbl,
    GetTitle: unsafe extern "system" fn(*mut c_void, *mut c_void, *mut *mut u16) -> HRESULT,
    GetIcon: unsafe extern "system" fn(*mut c_void, *mut c_void, *mut *mut u16) -> HRESULT,
    GetToolTip: unsafe extern "system" fn(*mut c_void, *mut c_void, *mut *mut u16) -> HRESULT,
    GetCanonicalName: unsafe extern "system" fn(*mut c_void, *mut GUID) -> HRESULT,
    GetState: unsafe extern "system" fn(*mut c_void, *mut c_void, BOOL, *mut u32) -> HRESULT,
    Invoke: unsafe extern "system" fn(*mut c_void, *mut c_void, *mut c_void) -> HRESULT,
    GetFlags: unsafe extern "system" fn(*mut c_void, *mut u32) -> HRESULT,
    EnumSubCommands: unsafe extern "system" fn(*mut c_void, *mut *mut c_void) -> HRESULT,
}

#[repr(C)]
struct ShellExtCom {
    vtbl_shell_ext_init: *const IShellExtInitVtbl,
    vtbl_context_menu: *const IContextMenuVtbl,
    vtbl_explorer_cmd: *const IExplorerCommandVtbl,
    ref_count: AtomicU32,
    paths: Mutex<Vec<PathBuf>>,
    menu_bmp: AtomicUsize,
}

impl Drop for ShellExtCom {
    fn drop(&mut self) {
        let raw = *self.menu_bmp.get_mut();
        if raw != 0 {
            unsafe { delete_gdi_object(raw as *mut c_void) };
        }
    }
}

unsafe fn from_iface<const SLOT: usize>(this: *mut c_void) -> *mut ShellExtCom {
    let base = (this as *mut *const c_void).sub(SLOT);
    base as *mut ShellExtCom
}

unsafe fn write_out_cotask_wide(out: *mut *mut u16, text: &str) -> HRESULT {
    if out.is_null() {
        return E_POINTER;
    }
    let ptr = alloc_cotask_wide(text);
    *out = ptr;
    if ptr.is_null() {
        E_FAIL
    } else {
        S_OK
    }
}

unsafe extern "system" fn com_query_interface<const SLOT: usize>(
    this: *mut c_void,
    riid: *const GUID,
    ppv: *mut *mut c_void,
) -> HRESULT {
    if ppv.is_null() || riid.is_null() {
        return E_POINTER;
    }
    *ppv = null_mut();
    let obj = from_iface::<SLOT>(this);
    let iid = *riid;
    if iid == IID_IUNKNOWN || iid == IID_ISHELLEXTINIT {
        *ppv = (&raw mut (*obj).vtbl_shell_ext_init) as *mut c_void;
    } else if iid == IID_ICONTEXTMENU {
        *ppv = (&raw mut (*obj).vtbl_context_menu) as *mut c_void;
    } else if iid == IID_IEXPLORERCOMMAND {
        *ppv = (&raw mut (*obj).vtbl_explorer_cmd) as *mut c_void;
    } else {
        return E_NOINTERFACE;
    }
    (*obj).ref_count.fetch_add(1, Ordering::Relaxed);
    S_OK
}

unsafe extern "system" fn com_add_ref<const SLOT: usize>(this: *mut c_void) -> u32 {
    let obj = from_iface::<SLOT>(this);
    (*obj).ref_count.fetch_add(1, Ordering::Relaxed) + 1
}

unsafe extern "system" fn com_release<const SLOT: usize>(this: *mut c_void) -> u32 {
    let obj = from_iface::<SLOT>(this);
    let prev = (*obj).ref_count.fetch_sub(1, Ordering::Release);
    if prev == 1 {
        std::sync::atomic::fence(Ordering::Acquire);
        drop(Box::from_raw(obj));
        OBJECT_COUNT.fetch_sub(1, Ordering::Relaxed);
        return 0;
    }
    prev - 1
}

unsafe extern "system" fn shell_ext_initialize(
    this: *mut c_void,
    _pidl_folder: *const c_void,
    pdtobj: *mut c_void,
    _hkey_prog_id: HKEY,
) -> HRESULT {
    let obj = from_iface::<0>(this);
    let extracted = extract_hdrop_paths(pdtobj);
    if extracted.is_empty() {
        return E_INVALIDARG;
    }
    if let Ok(mut guard) = (*obj).paths.lock() {
        *guard = extracted;
    }
    S_OK
}

unsafe extern "system" fn ctx_query_context_menu(
    this: *mut c_void,
    hmenu: HMENU,
    index_menu: u32,
    id_cmd_first: u32,
    _id_cmd_last: u32,
    u_flags: u32,
) -> HRESULT {
    if (u_flags & CMF_DEFAULTONLY) != 0 {
        return S_OK;
    }
    let obj = from_iface::<1>(this);
    let has_paths = (*obj).paths.lock().map(|g| !g.is_empty()).unwrap_or(false);
    if !has_paths {
        return S_OK;
    }
    let cached = (*obj).menu_bmp.load(Ordering::Acquire);
    let hbmp = if cached != 0 {
        cached as *mut c_void
    } else if let Some(exe) = find_asr_exe() {
        let created = create_menu_icon_bitmap(&exe);
        if !created.is_null()
            && (*obj)
                .menu_bmp
                .compare_exchange(0, created as usize, Ordering::AcqRel, Ordering::Acquire)
                .is_err()
        {
            delete_gdi_object(created);
            (*obj).menu_bmp.load(Ordering::Acquire) as *mut c_void
        } else {
            created
        }
    } else {
        null_mut()
    };

    let mut text = to_wide(MENU_TEXT);
    let mask = MIIM_ID | MIIM_STRING | MIIM_FTYPE | if hbmp.is_null() { 0 } else { MIIM_BITMAP };
    let mii = MENUITEMINFOW {
        cbSize: std::mem::size_of::<MENUITEMINFOW>() as u32,
        fMask: mask,
        fType: MFT_STRING,
        fState: 0,
        wID: id_cmd_first,
        hSubMenu: null_mut(),
        hbmpChecked: null_mut(),
        hbmpUnchecked: null_mut(),
        dwItemData: 0,
        dwTypeData: text.as_mut_ptr(),
        cch: (text.len() - 1) as u32,
        hbmpItem: hbmp,
    };
    if InsertMenuItemW(hmenu, index_menu, 1, &mii) == 0 {
        return E_FAIL;
    }
    1 // MAKE_HRESULT(SEVERITY_SUCCESS, 0, 1)
}

unsafe extern "system" fn ctx_invoke_command(
    this: *mut c_void,
    pici: *const CMINVOKECOMMANDINFO,
) -> HRESULT {
    if pici.is_null() {
        return E_INVALIDARG;
    }
    let verb_ptr = (*pici).lpVerb as usize;
    if (verb_ptr >> 16) != 0 {
        let cstr = std::ffi::CStr::from_ptr((*pici).lpVerb as *const i8);
        if cstr.to_str().ok() != Some(MENU_VERB) {
            return E_INVALIDARG;
        }
    } else if (verb_ptr & 0xFFFF) != 0 {
        return E_INVALIDARG;
    }

    let obj = from_iface::<1>(this);
    let paths = match (*obj).paths.lock() {
        Ok(guard) => guard.clone(),
        Err(_) => return E_FAIL,
    };
    launch_asr_with_paths(&paths)
}

unsafe extern "system" fn ctx_get_command_string(
    _this: *mut c_void,
    id_cmd: usize,
    u_type: u32,
    _reserved: *const u32,
    psz_name: *mut u8,
    cch_max: u32,
) -> HRESULT {
    if id_cmd != 0 || psz_name.is_null() || cch_max == 0 {
        return E_INVALIDARG;
    }
    let text = match u_type {
        GCS_VERBW => MENU_VERB,
        GCS_HELPTEXTW => MENU_TOOLTIP,
        _ => return E_NOTIMPL,
    };
    let wide = to_wide(text);
    let copy_len = wide.len().min(cch_max as usize);
    let dst = psz_name as *mut u16;
    copy_nonoverlapping(wide.as_ptr(), dst, copy_len);
    *dst.add(copy_len - 1) = 0;
    S_OK
}

unsafe extern "system" fn exp_get_title(
    _this: *mut c_void,
    _items: *mut c_void,
    ppsz_name: *mut *mut u16,
) -> HRESULT {
    write_out_cotask_wide(ppsz_name, MENU_TEXT)
}

unsafe extern "system" fn exp_get_icon(
    _this: *mut c_void,
    _items: *mut c_void,
    ppsz_icon: *mut *mut u16,
) -> HRESULT {
    if ppsz_icon.is_null() {
        return E_POINTER;
    }
    let Some(exe) = find_asr_exe() else {
        *ppsz_icon = null_mut();
        return E_NOTIMPL;
    };
    let icon_spec = format!("{},0", exe.to_string_lossy());
    write_out_cotask_wide(ppsz_icon, &icon_spec)
}

unsafe extern "system" fn exp_get_tooltip(
    _this: *mut c_void,
    _items: *mut c_void,
    ppsz_infotip: *mut *mut u16,
) -> HRESULT {
    write_out_cotask_wide(ppsz_infotip, MENU_TOOLTIP)
}

unsafe extern "system" fn exp_get_canonical_name(
    _this: *mut c_void,
    pguid: *mut GUID,
) -> HRESULT {
    if pguid.is_null() {
        return E_POINTER;
    }
    *pguid = CLSID_ASR_SHELL_EXT;
    S_OK
}

unsafe extern "system" fn exp_get_state(
    _this: *mut c_void,
    _items: *mut c_void,
    _ok_slow: BOOL,
    pcmd_state: *mut u32,
) -> HRESULT {
    if pcmd_state.is_null() {
        return E_POINTER;
    }
    *pcmd_state = ECS_ENABLED;
    S_OK
}

unsafe extern "system" fn exp_invoke(
    _this: *mut c_void,
    items: *mut c_void,
    _pbc: *mut c_void,
) -> HRESULT {
    let paths = extract_shell_item_array_paths(items);
    launch_asr_with_paths(&paths)
}

unsafe extern "system" fn exp_get_flags(_this: *mut c_void, pflags: *mut u32) -> HRESULT {
    if pflags.is_null() {
        return E_POINTER;
    }
    *pflags = ECF_DEFAULT;
    S_OK
}

unsafe extern "system" fn exp_enum_subcommands(
    _this: *mut c_void,
    pp_enum: *mut *mut c_void,
) -> HRESULT {
    if !pp_enum.is_null() {
        *pp_enum = null_mut();
    }
    E_NOTIMPL
}

static VTBL_SHELL_EXT_INIT: IShellExtInitVtbl = IShellExtInitVtbl {
    base: IUnknownVtbl {
        QueryInterface: com_query_interface::<0>,
        AddRef: com_add_ref::<0>,
        Release: com_release::<0>,
    },
    Initialize: shell_ext_initialize,
};

static VTBL_CONTEXT_MENU: IContextMenuVtbl = IContextMenuVtbl {
    base: IUnknownVtbl {
        QueryInterface: com_query_interface::<1>,
        AddRef: com_add_ref::<1>,
        Release: com_release::<1>,
    },
    QueryContextMenu: ctx_query_context_menu,
    InvokeCommand: ctx_invoke_command,
    GetCommandString: ctx_get_command_string,
};

static VTBL_EXPLORER_COMMAND: IExplorerCommandVtbl = IExplorerCommandVtbl {
    base: IUnknownVtbl {
        QueryInterface: com_query_interface::<2>,
        AddRef: com_add_ref::<2>,
        Release: com_release::<2>,
    },
    GetTitle: exp_get_title,
    GetIcon: exp_get_icon,
    GetToolTip: exp_get_tooltip,
    GetCanonicalName: exp_get_canonical_name,
    GetState: exp_get_state,
    Invoke: exp_invoke,
    GetFlags: exp_get_flags,
    EnumSubCommands: exp_enum_subcommands,
};

#[repr(C)]
struct IClassFactoryVtbl {
    base: IUnknownVtbl,
    CreateInstance:
        unsafe extern "system" fn(*mut c_void, *mut c_void, *const GUID, *mut *mut c_void) -> HRESULT,
    LockServer: unsafe extern "system" fn(*mut c_void, BOOL) -> HRESULT,
}

#[repr(C)]
struct ClassFactoryCom {
    vtbl: *const IClassFactoryVtbl,
    ref_count: AtomicU32,
}

unsafe extern "system" fn cf_query_interface(
    this: *mut c_void,
    riid: *const GUID,
    ppv: *mut *mut c_void,
) -> HRESULT {
    if ppv.is_null() || riid.is_null() {
        return E_POINTER;
    }
    *ppv = null_mut();
    let iid = *riid;
    if iid == IID_IUNKNOWN || iid == IID_ICLASSFACTORY {
        *ppv = this;
        cf_add_ref(this);
        return S_OK;
    }
    E_NOINTERFACE
}

unsafe extern "system" fn cf_add_ref(this: *mut c_void) -> u32 {
    let cf = this as *mut ClassFactoryCom;
    (*cf).ref_count.fetch_add(1, Ordering::Relaxed) + 1
}

unsafe extern "system" fn cf_release(this: *mut c_void) -> u32 {
    let cf = this as *mut ClassFactoryCom;
    let prev = (*cf).ref_count.fetch_sub(1, Ordering::Release);
    if prev == 1 {
        std::sync::atomic::fence(Ordering::Acquire);
        drop(Box::from_raw(cf));
        OBJECT_COUNT.fetch_sub(1, Ordering::Relaxed);
        return 0;
    }
    prev - 1
}

unsafe extern "system" fn cf_create_instance(
    _this: *mut c_void,
    punk_outer: *mut c_void,
    riid: *const GUID,
    ppv: *mut *mut c_void,
) -> HRESULT {
    if ppv.is_null() {
        return E_POINTER;
    }
    *ppv = null_mut();
    if !punk_outer.is_null() {
        return CLASS_E_NOAGGREGATION;
    }
    let obj = Box::into_raw(Box::new(ShellExtCom {
        vtbl_shell_ext_init: &VTBL_SHELL_EXT_INIT,
        vtbl_context_menu: &VTBL_CONTEXT_MENU,
        vtbl_explorer_cmd: &VTBL_EXPLORER_COMMAND,
        ref_count: AtomicU32::new(1),
        paths: Mutex::new(Vec::new()),
        menu_bmp: AtomicUsize::new(0),
    }));
    OBJECT_COUNT.fetch_add(1, Ordering::Relaxed);
    let hr = com_query_interface::<0>(obj as *mut c_void, riid, ppv);
    com_release::<0>(obj as *mut c_void);
    hr
}

unsafe extern "system" fn cf_lock_server(_this: *mut c_void, lock: BOOL) -> HRESULT {
    if lock != 0 {
        LOCK_COUNT.fetch_add(1, Ordering::Relaxed);
    } else {
        LOCK_COUNT.fetch_sub(1, Ordering::Relaxed);
    }
    S_OK
}

static VTBL_CLASS_FACTORY: IClassFactoryVtbl = IClassFactoryVtbl {
    base: IUnknownVtbl {
        QueryInterface: cf_query_interface,
        AddRef: cf_add_ref,
        Release: cf_release,
    },
    CreateInstance: cf_create_instance,
    LockServer: cf_lock_server,
};

pub(crate) unsafe fn get_class_factory(
    rclsid: *const GUID,
    riid: *const GUID,
    ppv: *mut *mut c_void,
) -> HRESULT {
    if ppv.is_null() || rclsid.is_null() || riid.is_null() {
        return E_POINTER;
    }
    *ppv = null_mut();
    if *rclsid != CLSID_ASR_SHELL_EXT {
        return CLASS_E_CLASSNOTAVAILABLE;
    }
    let cf = Box::into_raw(Box::new(ClassFactoryCom {
        vtbl: &VTBL_CLASS_FACTORY,
        ref_count: AtomicU32::new(1),
    }));
    OBJECT_COUNT.fetch_add(1, Ordering::Relaxed);
    let hr = cf_query_interface(cf as *mut c_void, riid, ppv);
    cf_release(cf as *mut c_void);
    hr
}

pub(crate) fn can_unload_now() -> HRESULT {
    if OBJECT_COUNT.load(Ordering::Relaxed) == 0 && LOCK_COUNT.load(Ordering::Relaxed) == 0 {
        S_OK
    } else {
        S_FALSE
    }
}
