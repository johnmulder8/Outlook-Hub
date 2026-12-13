"""Native Windows taskbar overlay. No third-party COM library needed."""
import ctypes as C
from ctypes import wintypes as W
import os, sys, tempfile, uuid
from icon_badges import overlay_ico


def taskbar_message():
    if sys.platform != 'win32':return 0
    return C.windll.user32.RegisterWindowMessageW('TaskbarButtonCreated')


def is_taskbar_message(message, registered):
    if sys.platform != 'win32' or not registered:return False
    return C.cast(int(message), C.POINTER(W.MSG)).contents.message == registered


def set_overlay(hwnd, label, description):
    """Return False on unsupported/failed native API; caller keeps icon fallback."""
    if sys.platform != 'win32':return False
    ptr=C.c_void_p();icon=None;path=None;init=False
    try:
        ole=C.WinDLL('ole32');user=C.WinDLL('user32')
        ole.CoInitializeEx.argtypes=[C.c_void_p,W.DWORD];ole.CoInitializeEx.restype=C.c_long
        hr=ole.CoInitializeEx(None,2)
        if hr >= 0:init=True
        elif hr & 0xffffffff != 0x80010106:return False
        clsid=(C.c_ubyte*16).from_buffer_copy(uuid.UUID('56FDF344-FD6D-11d0-958A-006097C9A090').bytes_le)
        iid=(C.c_ubyte*16).from_buffer_copy(uuid.UUID('EA1AFB91-9E28-4B86-90E9-9E9F8A5EEA84').bytes_le)
        ole.CoCreateInstance.argtypes=[C.c_void_p,C.c_void_p,W.DWORD,C.c_void_p,C.POINTER(C.c_void_p)];ole.CoCreateInstance.restype=C.c_long
        if ole.CoCreateInstance(C.byref(clsid),None,1,C.byref(iid),C.byref(ptr)) < 0:return False
        vtable=C.cast(ptr,C.POINTER(C.POINTER(C.c_void_p))).contents
        if C.WINFUNCTYPE(C.c_long,C.c_void_p)(vtable[3])(ptr)<0:return False
        if label:
            with tempfile.NamedTemporaryFile(suffix='.ico',delete=False) as f:
                path=f.name;f.write(overlay_ico(label))
            user.LoadImageW.argtypes=[W.HINSTANCE,W.LPCWSTR,W.UINT,C.c_int,C.c_int,W.UINT];user.LoadImageW.restype=W.HANDLE
            icon=user.LoadImageW(None,path,1,16,16,0x10)
            if not icon:return False
        fn=C.WINFUNCTYPE(C.c_long,C.c_void_p,W.HWND,W.HANDLE,W.LPCWSTR)(vtable[18])
        return fn(ptr,hwnd,icon,description)>=0
    except (OSError,ValueError,AttributeError):return False
    finally:
        if icon:
            user.DestroyIcon.argtypes=[W.HANDLE];user.DestroyIcon(icon)
        if ptr:
            vtable=C.cast(ptr,C.POINTER(C.POINTER(C.c_void_p))).contents
            C.WINFUNCTYPE(W.ULONG,C.c_void_p)(vtable[2])(ptr)
        if init:ole.CoUninitialize()
        if path:
            try:os.unlink(path)
            except OSError:pass
