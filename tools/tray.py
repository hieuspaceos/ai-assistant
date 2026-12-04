#!/usr/bin/env python3
"""tray.py — icon khay Windows cho Trợ Lý AI, ctypes thuần.

Process riêng chạy bằng pythonw.exe: một hidden window nhận callback của
Shell_NotifyIconW, menu chuột phải Mở/Khởi động lại/Thoát. Không dùng
pystray/Pillow; trên non-Windows file chỉ import/compile được để test.
"""
import ctypes, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win_integrate                              # noqa: E402

APP_DIR = os.path.abspath(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
MUTEX_NAME = r"Local\TroLyTrayMutex"
WM_APP = 0x8000
WM_TRAYICON = WM_APP + 41
WM_TRAY_REMOVE = WM_APP + 42
WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B
NIM_ADD = 0x0
NIM_DELETE = 0x2
NIF_MESSAGE = 0x1
NIF_ICON = 0x2
NIF_TIP = 0x4
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x10
LR_DEFAULTSIZE = 0x40
IDI_APPLICATION = 32512
MF_STRING = 0x0
MF_SEPARATOR = 0x800
TPM_RETURNCMD = 0x100
TPM_NONOTIFY = 0x80
TPM_RIGHTBUTTON = 0x2
IDM_OPEN = 101
IDM_RESTART = 102
IDM_QUIT = 103

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
UINT = ctypes.c_uint
DWORD = ctypes.c_ulong
HWND = ctypes.c_void_p
HICON = ctypes.c_void_p
HMENU = ctypes.c_void_p
HINSTANCE = ctypes.c_void_p
HBRUSH = ctypes.c_void_p
HCURSOR = ctypes.c_void_p
LPWSTR = ctypes.c_wchar_p
BOOL = ctypes.c_int
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, UINT, WPARAM, LPARAM) \
    if hasattr(ctypes, "WINFUNCTYPE") else ctypes.CFUNCTYPE(
        LRESULT, HWND, UINT, WPARAM, LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", HWND), ("message", UINT),
                ("wParam", WPARAM), ("lParam", LPARAM),
                ("time", DWORD), ("pt", POINT)]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", UINT), ("style", UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", HINSTANCE), ("hIcon", HICON),
                ("hCursor", HCURSOR), ("hbrBackground", HBRUSH),
                ("lpszMenuName", LPWSTR), ("lpszClassName", LPWSTR),
                ("hIconSm", HICON)]


class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", DWORD), ("hWnd", HWND), ("uID", UINT),
        ("uFlags", UINT), ("uCallbackMessage", UINT),
        ("hIcon", HICON), ("szTip", ctypes.c_wchar * 128),
        ("dwState", DWORD), ("dwStateMask", DWORD),
        ("szInfo", ctypes.c_wchar * 256), ("uVersion", UINT),
        ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", DWORD),
        ("guidItem", GUID), ("hBalloonIcon", HICON)]


def log(msg):
    try:
        fp = os.path.join(APP_DIR, ".devin", "tray.log")
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


class TrayApp:
    def __init__(self, app_dir=APP_DIR):
        self.app_dir = os.path.abspath(app_dir)
        self.hwnd = None
        self.hicon = None
        self.icon_owned = False
        self.nid = None
        self.mutex = None
        self.mutex_released = False
        self._wndproc_ref = None

    def portal_url(self):
        token = ""
        try:
            token = open(os.path.join(self.app_dir, ".devin",
                                      "bridge.token"),
                         encoding="utf-8").read().strip()
        except OSError:
            pass
        return "http://127.0.0.1:8080/web/?t=" + token

    def open_portal(self):
        url = self.portal_url()
        try:
            os.startfile(url)                    # noqa: attr-defined
        except Exception as e:
            log("open portal: " + str(e))

    def kill_others(self):
        # exclude chính tray — tray phải sống đủ lâu để NIM_DELETE,
        # không tự bắn giữa chừng.
        return win_integrate.kill_app_processes(
            self.app_dir, exclude_pids=(os.getpid(),))

    def quit_app(self):
        r = self.kill_others()
        if r.get("errors"):
            log("quit kill errors: " + "; ".join(r["errors"]))
        self.stop()

    def restart_app(self):
        r = self.kill_others()
        if r.get("errors"):
            log("restart kill errors: " + "; ".join(r["errors"]))
        # Nhả mutex trước khi start.bat spawn tray mới — nếu không instance
        # mới thấy mutex cũ và thoát, mất icon sau restart.
        self.remove_icon()
        self.release_mutex()
        time.sleep(0.8)
        bat = os.path.join(self.app_dir, "start.bat")
        try:
            os.startfile(bat)                    # noqa: attr-defined
        except Exception as e:
            log("restart start.bat: " + str(e))
        self.stop()

    def show_menu(self):
        user32 = ctypes.windll.user32
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        try:
            user32.AppendMenuW(menu, MF_STRING, IDM_OPEN, "Mở Trợ Lý AI")
            user32.AppendMenuW(menu, MF_STRING, IDM_RESTART, "Khởi động lại")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, IDM_QUIT, "Thoát")
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            cmd = user32.TrackPopupMenu(
                menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON,
                pt.x, pt.y, 0, self.hwnd, None)
            user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
            if cmd == IDM_OPEN:
                self.open_portal()
            elif cmd == IDM_RESTART:
                self.restart_app()
            elif cmd == IDM_QUIT:
                self.quit_app()
        finally:
            user32.DestroyMenu(menu)

    def wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY_REMOVE:
            # uninstall muốn gỡ icon trước khi force-kill tray — khỏi icon ma
            self.remove_icon()
            return 0
        if msg == WM_TRAYICON:
            if lparam in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self.show_menu()
            elif lparam == WM_LBUTTONDBLCLK:
                self.open_portal()
            return 0
        if msg == WM_DESTROY:
            ctypes.windll.user32.PostQuitMessage(0)
            return 0
        return ctypes.windll.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def load_icon(self):
        user32 = ctypes.windll.user32
        icon_fp = os.path.join(self.app_dir, "web", "troly.ico")
        self.hicon = user32.LoadImageW(
            None, icon_fp, IMAGE_ICON, 0, 0,
            LR_LOADFROMFILE | LR_DEFAULTSIZE)
        if self.hicon:
            self.icon_owned = True
        else:
            self.hicon = user32.LoadIconW(None, IDI_APPLICATION)
            self.icon_owned = False
        return bool(self.hicon)

    def add_icon(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self.hicon
        nid.szTip = "Trợ Lý AI — đang chạy"
        self.nid = nid
        if not ctypes.windll.shell32.Shell_NotifyIconW(NIM_ADD,
                                                       ctypes.byref(nid)):
            raise RuntimeError("Shell_NotifyIconW(NIM_ADD) thất bại")

    def remove_icon(self):
        if self.nid is not None:
            try:
                ctypes.windll.shell32.Shell_NotifyIconW(
                    NIM_DELETE, ctypes.byref(self.nid))
            except Exception:
                pass
            self.nid = None

    def release_mutex(self):
        if self.mutex and not self.mutex_released:
            try:
                ctypes.windll.kernel32.ReleaseMutex(self.mutex)
                ctypes.windll.kernel32.CloseHandle(self.mutex)
            except Exception:
                pass
            self.mutex_released = True
            self.mutex = None

    def stop(self):
        self.remove_icon()
        if self.hwnd:
            ctypes.windll.user32.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)

    def create_window(self):
        user32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        hinst = k32.GetModuleHandleW(None)
        self._wndproc_ref = WNDPROC(self.wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = "TroLyTrayWindow"
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            err = k32.GetLastError()
            if err != 1410:      # ERROR_CLASS_ALREADY_EXISTS
                raise RuntimeError("RegisterClassExW lỗi %s" % err)
        hwnd_message = ctypes.c_void_p(-3)
        self.hwnd = user32.CreateWindowExW(
            0, wc.lpszClassName, "Trợ Lý AI Tray", 0,
            0, 0, 0, 0, hwnd_message, None, hinst, None)
        if not self.hwnd:
            raise RuntimeError("CreateWindowExW thất bại")

    def acquire_mutex(self):
        k32 = ctypes.windll.kernel32
        self.mutex = k32.CreateMutexW(None, True, MUTEX_NAME)
        if not self.mutex:
            raise RuntimeError("CreateMutexW thất bại")
        if k32.GetLastError() == 183:       # ERROR_ALREADY_EXISTS
            k32.CloseHandle(self.mutex)
            self.mutex = None
            return False
        return True

    def run(self):
        if not self.acquire_mutex():
            return 0
        try:
            self.create_window()
            if not self.load_icon():
                raise RuntimeError("không load được icon")
            self.add_icon()
            user32 = ctypes.windll.user32
            msg = MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            return 0
        except Exception as e:
            log("tray run: " + str(e))
            return 1
        finally:
            self.remove_icon()
            if self.hicon and self.icon_owned:
                try:
                    ctypes.windll.user32.DestroyIcon(self.hicon)
                except Exception:
                    pass
            self.release_mutex()


def setup_prototypes():
    """Prototype pointer-width — tránh truncate HWND/HICON trên x64."""
    if sys.platform != "win32":
        return
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    u.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    u.RegisterClassExW.restype = ctypes.c_ushort
    u.CreateWindowExW.argtypes = [DWORD, LPWSTR, LPWSTR, DWORD,
                                  ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int,
                                  HWND, HMENU, HINSTANCE,
                                  ctypes.c_void_p]
    u.CreateWindowExW.restype = HWND
    u.DefWindowProcW.argtypes = [HWND, UINT, WPARAM, LPARAM]
    u.DefWindowProcW.restype = LRESULT
    u.GetMessageW.argtypes = [ctypes.POINTER(MSG), HWND, UINT, UINT]
    u.GetMessageW.restype = ctypes.c_int
    u.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    u.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    u.PostMessageW.argtypes = [HWND, UINT, WPARAM, LPARAM]
    u.PostQuitMessage.argtypes = [ctypes.c_int]
    u.LoadImageW.argtypes = [HINSTANCE, LPWSTR, UINT,
                             ctypes.c_int, ctypes.c_int, UINT]
    u.LoadImageW.restype = HICON
    u.LoadIconW.argtypes = [HINSTANCE, ctypes.c_void_p]
    u.LoadIconW.restype = HICON
    u.DestroyIcon.argtypes = [HICON]
    u.CreatePopupMenu.restype = HMENU
    u.AppendMenuW.argtypes = [HMENU, UINT, ctypes.c_size_t, LPWSTR]
    u.TrackPopupMenu.argtypes = [HMENU, UINT, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, HWND, ctypes.c_void_p]
    u.DestroyMenu.argtypes = [HMENU]
    u.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    u.SetForegroundWindow.argtypes = [HWND]
    k.GetModuleHandleW.argtypes = [LPWSTR]
    k.GetModuleHandleW.restype = HINSTANCE
    k.CreateMutexW.argtypes = [ctypes.c_void_p, BOOL, LPWSTR]
    k.CreateMutexW.restype = ctypes.c_void_p
    k.ReleaseMutex.argtypes = [ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]


def main():
    if sys.platform != "win32":
        print("tray.py chỉ chạy trên Windows")
        return 0
    setup_prototypes()
    return TrayApp().run()


if __name__ == "__main__":
    sys.exit(main())
