//! Process launcher locating `asr.exe` beside this DLL and writing UTF-8 `--paths-file`.

use std::ffi::OsString;
use std::fs::File;
use std::io::Write;
use std::os::windows::ffi::OsStringExt;
use std::path::{Path, PathBuf};
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicU32, Ordering};

use crate::win32::{
    to_wide, CloseHandle, CreateProcessW, GetCurrentProcessId, GetModuleFileNameW,
    GetModuleHandleExW, CREATE_UNICODE_ENVIRONMENT, EXE_FILENAME, E_FAIL,
    GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS, GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, HMODULE,
    HRESULT, PROCESS_INFORMATION, STARTUPINFOW, S_OK,
};

static TEMP_SEQ: AtomicU32 = AtomicU32::new(1);

pub(crate) fn find_asr_exe() -> Option<PathBuf> {
    unsafe {
        let mut hmod: HMODULE = null_mut();
        let flags = GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS
            | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT;
        if GetModuleHandleExW(flags, find_asr_exe as *const u16, &mut hmod) == 0 {
            return None;
        }
        let mut buf = vec![0u16; 32768];
        let len = GetModuleFileNameW(hmod, buf.as_mut_ptr(), buf.len() as u32) as usize;
        if len == 0 {
            return None;
        }
        buf.truncate(len);
        let dll_path = PathBuf::from(OsString::from_wide(&buf));
        let candidate = dll_path.parent()?.join(EXE_FILENAME);
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

pub(crate) fn launch_asr_with_paths(paths: &[PathBuf]) -> HRESULT {
    if paths.is_empty() {
        return S_OK;
    }
    let Some(exe_path) = find_asr_exe() else {
        return E_FAIL;
    };

    let pid = unsafe { GetCurrentProcessId() };
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let paths_file = std::env::temp_dir().join(format!("asr-shell-{pid}-{seq}.paths"));

    let Ok(mut file) = File::create(&paths_file) else {
        return E_FAIL;
    };
    for p in paths {
        if writeln!(file, "{}", p.to_string_lossy()).is_err() {
            return E_FAIL;
        }
    }
    if file.flush().is_err() {
        return E_FAIL;
    }
    drop(file);

    let cmd_str = format!(
        "\"{}\" --from-shell --paths-file \"{}\" --cleanup-paths-file",
        exe_path.to_string_lossy(),
        paths_file.to_string_lossy()
    );
    let mut cmd_wide = to_wide(&cmd_str);
    let exe_wide = to_wide(&exe_path.to_string_lossy());
    let work_dir_wide = exe_path
        .parent()
        .map(Path::to_string_lossy)
        .map(|s| to_wide(&s));

    let mut si: STARTUPINFOW = unsafe { std::mem::zeroed() };
    si.cb = std::mem::size_of::<STARTUPINFOW>() as u32;
    let mut pi: PROCESS_INFORMATION = unsafe { std::mem::zeroed() };

    let ok = unsafe {
        CreateProcessW(
            exe_wide.as_ptr(),
            cmd_wide.as_mut_ptr(),
            null(),
            null(),
            0,
            CREATE_UNICODE_ENVIRONMENT,
            null(),
            work_dir_wide.as_ref().map_or(null(), |w| w.as_ptr()),
            &si,
            &mut pi,
        )
    };
    if ok == 0 {
        let _ = std::fs::remove_file(&paths_file);
        return E_FAIL;
    }
    unsafe {
        if !pi.hThread.is_null() {
            CloseHandle(pi.hThread);
        }
        if !pi.hProcess.is_null() {
            CloseHandle(pi.hProcess);
        }
    }
    S_OK
}
