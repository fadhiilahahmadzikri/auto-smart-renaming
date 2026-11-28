//! Extracts the application's small icon into a premultiplied 32bpp ARGB `HBITMAP` for classic menus.

use std::ffi::c_void;
use std::path::Path;
use std::ptr::null_mut;

use crate::win32::{to_wide, BOOL, HBITMAP, HDC, HICON, HWND};

const DIB_RGB_COLORS: u32 = 0;
const BI_RGB: u32 = 0;

#[repr(C)]
struct ICONINFO {
    fIcon: BOOL,
    xHotspot: u32,
    yHotspot: u32,
    hbmMask: HBITMAP,
    hbmColor: HBITMAP,
}

#[repr(C)]
struct BITMAP {
    bmType: i32,
    bmWidth: i32,
    bmHeight: i32,
    bmWidthBytes: i32,
    bmPlanes: u16,
    bmBitsPixel: u16,
    bmBits: *mut c_void,
}

#[repr(C)]
struct BITMAPINFOHEADER {
    biSize: u32,
    biWidth: i32,
    biHeight: i32,
    biPlanes: u16,
    biBitCount: u16,
    biCompression: u32,
    biSizeImage: u32,
    biXPelsPerMeter: i32,
    biYPelsPerMeter: i32,
    biClrUsed: u32,
    biClrImportant: u32,
}

#[link(name = "shell32")]
extern "system" {
    fn ExtractIconExW(
        lpszFile: *const u16,
        nIconIndex: i32,
        phiconLarge: *mut HICON,
        phiconSmall: *mut HICON,
        nIcons: u32,
    ) -> u32;
}

#[link(name = "user32")]
extern "system" {
    fn GetIconInfo(hIcon: HICON, piconinfo: *mut ICONINFO) -> BOOL;
    fn DestroyIcon(hIcon: HICON) -> BOOL;
    fn GetDC(hWnd: HWND) -> HDC;
    fn ReleaseDC(hWnd: HWND, hDC: HDC) -> i32;
}

#[link(name = "gdi32")]
extern "system" {
    fn CreateDIBSection(
        hdc: HDC,
        pbmi: *const BITMAPINFOHEADER,
        usage: u32,
        ppvBits: *mut *mut c_void,
        hSection: *mut c_void,
        offset: u32,
    ) -> HBITMAP;
    fn GetDIBits(
        hdc: HDC,
        hbm: HBITMAP,
        start: u32,
        cLines: u32,
        lpvBits: *mut c_void,
        lpbmi: *mut BITMAPINFOHEADER,
        usage: u32,
    ) -> i32;
    fn GetObjectW(h: *mut c_void, c: i32, pv: *mut c_void) -> i32;
    fn DeleteObject(ho: *mut c_void) -> BOOL;
}

pub(crate) unsafe fn delete_gdi_object(obj: *mut c_void) {
    if !obj.is_null() {
        DeleteObject(obj);
    }
}

pub(crate) unsafe fn create_menu_icon_bitmap(exe_path: &Path) -> HBITMAP {
    let exe_wide = to_wide(&exe_path.to_string_lossy());
    let mut hicon: HICON = null_mut();
    if ExtractIconExW(exe_wide.as_ptr(), 0, null_mut(), &mut hicon, 1) == 0 || hicon.is_null() {
        return null_mut();
    }

    let mut ii: ICONINFO = std::mem::zeroed();
    if GetIconInfo(hicon, &mut ii) == 0 {
        DestroyIcon(hicon);
        return null_mut();
    }

    let mut result: HBITMAP = null_mut();
    if !ii.hbmColor.is_null() {
        let mut bmp: BITMAP = std::mem::zeroed();
        if GetObjectW(
            ii.hbmColor,
            std::mem::size_of::<BITMAP>() as i32,
            (&raw mut bmp) as *mut c_void,
        ) > 0
            && bmp.bmWidth > 0
            && bmp.bmHeight > 0
            && bmp.bmWidth <= 256
            && bmp.bmHeight <= 256
        {
            let w = bmp.bmWidth;
            let h = bmp.bmHeight;
            let mut bmi: BITMAPINFOHEADER = std::mem::zeroed();
            bmi.biSize = std::mem::size_of::<BITMAPINFOHEADER>() as u32;
            bmi.biWidth = w;
            bmi.biHeight = -h;
            bmi.biPlanes = 1;
            bmi.biBitCount = 32;
            bmi.biCompression = BI_RGB;

            let hdc = GetDC(null_mut());
            if !hdc.is_null() {
                let mut bits: *mut c_void = null_mut();
                let hbmp = CreateDIBSection(hdc, &bmi, DIB_RGB_COLORS, &mut bits, null_mut(), 0);
                if !hbmp.is_null() && !bits.is_null() {
                    if GetDIBits(hdc, ii.hbmColor, 0, h as u32, bits, &mut bmi, DIB_RGB_COLORS) != 0
                    {
                        let byte_len = (w as usize) * (h as usize) * 4;
                        let pixels = std::slice::from_raw_parts_mut(bits as *mut u8, byte_len);
                        for px in pixels.chunks_exact_mut(4) {
                            let a = px[3] as u32;
                            if a == 0 {
                                px[0] = 0;
                                px[1] = 0;
                                px[2] = 0;
                            } else if a < 255 {
                                px[0] = ((px[0] as u32 * a + 127) / 255) as u8;
                                px[1] = ((px[1] as u32 * a + 127) / 255) as u8;
                                px[2] = ((px[2] as u32 * a + 127) / 255) as u8;
                            }
                        }
                        result = hbmp;
                    } else {
                        DeleteObject(hbmp);
                    }
                }
                ReleaseDC(null_mut(), hdc);
            }
        }
    }

    delete_gdi_object(ii.hbmMask);
    delete_gdi_object(ii.hbmColor);
    DestroyIcon(hicon);
    result
}
