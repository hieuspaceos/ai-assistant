"""agent_spawn.py — port ctypes của [TroLy.AgentSpawn] (chat-bridge.ps1).

Spawn "não" dưới user hạn chế `troly-agent` trên Windows:
CreateProcessWithLogonW + anonymous pipes + Job Object
KILL_ON_JOB_CLOSE — tương đương Seatbelt trên macOS. Credential
DPAPI do setup-agent-user.ps1 tạo sẵn trong .devin/agent-user.cred.

Chỉ dùng được trên Windows — import module an toàn ở OS khác
(mọi hàm ctypes nằm sau guard), nhưng spawn() luôn trả lỗi.
"""

import ctypes
import io
import os
import shutil
import sys

IS_WIN = sys.platform == "win32"

if IS_WIN:
    import msvcrt
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _adv = ctypes.WinDLL("advapi32", use_last_error=True)
    _c32 = ctypes.WinDLL("crypt32", use_last_error=True)

    class _SA(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD),
                    ("lpSecurityDescriptor", wintypes.LPVOID),
                    ("bInheritHandle", wintypes.BOOL)]

    class _PI(ctypes.Structure):
        _fields_ = [("hProcess", wintypes.HANDLE),
                    ("hThread", wintypes.HANDLE),
                    ("dwProcessId", wintypes.DWORD),
                    ("dwThreadId", wintypes.DWORD)]

    class _SI(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD),
                    ("lpReserved", wintypes.LPWSTR),
                    ("lpDesktop", wintypes.LPWSTR),
                    ("lpTitle", wintypes.LPWSTR),
                    ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                    ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                    ("dwXCountChars", wintypes.DWORD),
                    ("dwYCountChars", wintypes.DWORD),
                    ("dwFillAttribute", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD),
                    ("wShowWindow", wintypes.WORD),
                    ("cbReserved2", wintypes.WORD),
                    ("lpReserved2", wintypes.LPVOID),
                    ("hStdInput", wintypes.HANDLE),
                    ("hStdOutput", wintypes.HANDLE),
                    ("hStdError", wintypes.HANDLE)]

    class _JOBBASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _IOC(ctypes.Structure):
        _fields_ = [("ReadOperationCount", ctypes.c_uint64),
                    ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64),
                    ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64),
                    ("OtherTransferCount", ctypes.c_uint64)]

    class _JOBEXT(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _JOBBASIC),
                    ("IoInfo", _IOC),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    # restype/argtypes BẮT BUỘC: mặc định ctypes trả c_int → handle
    # 64-bit (pseudo-handle -2 của GetCurrentProcess, job, pipe…)
    # bị truncate → WinError 6 "The handle is invalid".
    _PH = ctypes.POINTER(wintypes.HANDLE)
    _k32.GetCurrentProcess.restype = wintypes.HANDLE
    _k32.GetCurrentProcess.argtypes = []
    _k32.CreatePipe.restype = wintypes.BOOL
    _k32.CreatePipe.argtypes = [_PH, _PH, ctypes.POINTER(_SA),
                                wintypes.DWORD]
    _k32.DuplicateHandle.restype = wintypes.BOOL
    _k32.DuplicateHandle.argtypes = [wintypes.HANDLE, wintypes.HANDLE,
                                     wintypes.HANDLE, _PH,
                                     wintypes.DWORD, wintypes.BOOL,
                                     wintypes.DWORD]
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                 wintypes.DWORD, ctypes.POINTER(_SA),
                                 wintypes.DWORD, wintypes.DWORD,
                                 wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _k32.SetInformationJobObject.restype = wintypes.BOOL
    _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE,
                                             ctypes.c_int,
                                             wintypes.LPVOID,
                                             wintypes.DWORD]
    _k32.AssignProcessToJobObject.restype = wintypes.BOOL
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE,
                                              wintypes.HANDLE]
    _k32.TerminateJobObject.restype = wintypes.BOOL
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateProcess.restype = wintypes.BOOL
    _k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.GetExitCodeProcess.restype = wintypes.BOOL
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE,
                                        ctypes.POINTER(wintypes.DWORD)]
    _k32.WaitForSingleObject.restype = wintypes.DWORD
    _k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k32.LocalFree.restype = wintypes.HANDLE
    _k32.LocalFree.argtypes = [wintypes.HLOCAL]
    _adv.CreateProcessWithLogonW.restype = wintypes.BOOL
    _adv.CreateProcessWithLogonW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPWSTR,
        wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR,
        ctypes.POINTER(_SI), ctypes.POINTER(_PI)]
    _c32.CryptUnprotectData.restype = wintypes.BOOL
    _c32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_BLOB), ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_BLOB), wintypes.LPVOID, wintypes.LPVOID,
        wintypes.DWORD, ctypes.POINTER(_BLOB)]

    _LOGON_WITH_PROFILE = 1
    _CREATE_UNICODE_ENVIRONMENT = 0x400
    _CREATE_NO_WINDOW = 0x08000000
    _STARTF_USESTDHANDLES = 0x100
    _DUPLICATE_SAME_ACCESS = 2
    _GENERIC_WRITE = 0x40000000
    _FILE_SHARE_RW = 3
    _OPEN_EXISTING = 3
    _JobObjectExtendedLimitInformation = 9
    _KILL_ON_JOB_CLOSE = 0x2000
    _STILL_ACTIVE = 259
    _INFINITE = 0xFFFFFFFF


def read_cred(fp):
    """Đọc .devin/agent-user.cred → password plaintext hoặc None.

    File là output ConvertFrom-SecureString (setup-agent-user.ps1:75):
    blob DPAPI scope CurrentUser, hex-encoded, không entropy.
    """
    if not IS_WIN:
        return None
    try:
        # Set-Content -Encoding UTF8 của PS5.1 ghi kèm BOM → utf-8-sig
        raw = open(fp, "rb").read().decode("utf-8-sig").strip()
        blob = bytes.fromhex(raw)
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not blob:
        return None
    in_buf = ctypes.create_string_buffer(blob, len(blob))
    din = _BLOB(len(blob), ctypes.cast(in_buf,
                                       ctypes.POINTER(ctypes.c_byte)))
    dout = _BLOB()
    if not _c32.CryptUnprotectData(ctypes.byref(din), None, None, None,
                                   None, 0, ctypes.byref(dout)):
        return None
    try:
        pw = ctypes.string_at(dout.pbData, dout.cbData)
        return pw.decode("utf-16-le", errors="strict") or None
    except (UnicodeDecodeError, ValueError):
        return None
    finally:
        _k32.LocalFree(ctypes.cast(dout.pbData, wintypes.HLOCAL))


def _inheritable_dup(h):
    """đầu pipe phía child cần inherit; đầu phía bridge giữ không-inherit."""
    dup = wintypes.HANDLE()
    if not _k32.DuplicateHandle(_k32.GetCurrentProcess(), h,
                                _k32.GetCurrentProcess(),
                                ctypes.byref(dup), 0, True,
                                _DUPLICATE_SAME_ACCESS):
        raise ctypes.WinError(ctypes.get_last_error())
    return dup.value


def _nul_write():
    sa = _SA(ctypes.sizeof(_SA), None, False)
    return _k32.CreateFileW("NUL", _GENERIC_WRITE, _FILE_SHARE_RW,
                            ctypes.byref(sa), _OPEN_EXISTING, 0, None)


def sandbox_env(agent_user, bridge_token):
    """envBlock cho process troly-agent — allowlist Y HỆT ps1
    Start-BrainSandboxed (:975-988). Trả chuỗi 'K=V\\0...\\0\\0'
    (unicode double-null); Windows muốn block sort alpha."""
    home = "C:\\Users\\" + agent_user
    e = {
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "windir": os.environ.get("windir", r"C:\Windows"),
        "SystemDrive": os.environ.get("SystemDrive", "C:"),
        "ComSpec": os.environ.get("ComSpec", r"C:\Windows\system32\cmd.exe"),
        "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
        "PATH": os.environ.get("PATH", ""),
        "TEMP": r"C:\Windows\Temp", "TMP": r"C:\Windows\Temp",
        "USERPROFILE": home, "HOMEDRIVE": "C:",
        "HOMEPATH": "\\Users\\" + agent_user,
        "APPDATA": home + r"\AppData\Roaming",
        "LOCALAPPDATA": home + r"\AppData\Local",
        "USERNAME": agent_user,
        "USERDOMAIN": os.environ.get("COMPUTERNAME", ""),
        "COMPUTERNAME": os.environ.get("COMPUTERNAME", ""),
        # npx adapter: cache RIÊNG trong profile troly-agent — dùng
        # chung ~/.npm của chủ thì agent ghi được package vào cache
        # chủ → chủ npx exec code agent đặt = thoát sandbox.
        "NPM_CONFIG_CACHE": home + r"\.npm-cache",
        "BRIDGE_TOKEN": bridge_token or "",
    }
    # CREATE_UNICODE_ENVIRONMENT: block phải sort theo ordinal.
    return "".join(k + "=" + e[k] + "\0" for k in sorted(e)) + "\0"


class SpawnError(Exception):
    pass


class AgentProc:
    """Process con chạy dưới user khác — shim giống Popen tối thiểu mà
    Acp dùng: stdin/stdout/stderr (text), pid, terminate/kill/wait/poll.
    stderr đi pipe thật (không NUL như bản C# — ctypes dễ hơn, bỏ
    luôn khoảng trống đã-ghi ở ps1:1072)."""

    def __init__(self):
        self.pid = None
        self._hproc = None
        self._hjob = None
        self.stdin = None
        self.stdout = None
        self.stderr = None
        self.returncode = None

    # --- quản lý handle ---
    def _close(self, h):
        if h:
            _k32.CloseHandle(h)

    def poll(self):
        if self.returncode is not None:
            return self.returncode
        if not self._hproc:
            return self.returncode
        code = wintypes.DWORD()
        if _k32.GetExitCodeProcess(self._hproc, ctypes.byref(code)):
            if code.value == _STILL_ACTIVE:
                return None
            self.returncode = code.value
        return self.returncode

    def wait(self, timeout=None):
        if not self._hproc:
            return self.returncode
        ms = _INFINITE if timeout is None else int(timeout * 1000)
        r = _k32.WaitForSingleObject(self._hproc, ms)
        if r == 0:                       # WAIT_OBJECT_0
            self.poll()
        elif r == 0x102:                 # WAIT_TIMEOUT
            import subprocess
            raise subprocess.TimeoutExpired("AgentProc", timeout)
        return self.returncode

    def terminate(self):
        self.kill()

    def kill(self):
        # Job Object: bridge own job → kill cây kể cả process con của
        # não chạy dưới troly-agent (TerminateProcess trên process user
        # khác cần quyền bridge không có).
        if self._hjob:
            _k32.TerminateJobObject(self._hjob, 1)
        elif self._hproc:
            _k32.TerminateProcess(self._hproc, 1)

    def close(self):
        for f in (self.stdin, self.stdout, self.stderr):
            try:
                if f:
                    f.close()
            except OSError:
                pass
        self._close(self._hproc)
        self._close(self._hjob)
        self._hproc = self._hjob = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def _wrap_in(h):
    return io.TextIOWrapper(io.FileIO(
        msvcrt.open_osfhandle(h, os.O_WRONLY), "w"),
        encoding="utf-8", errors="replace", newline="\n",
        line_buffering=True)


def _wrap_out(h):
    return io.TextIOWrapper(io.FileIO(
        msvcrt.open_osfhandle(h, os.O_RDONLY), "r"),
        encoding="utf-8", errors="replace")


def spawn(cmdline, workdir, env_block, agent_user, password):
    """CreateProcessWithLogonW + pipes + Job Object. Trả AgentProc —
    raise SpawnError khi bất kỳ bước nào fail (caller degrade về
    Popen thường)."""
    if not IS_WIN:
        raise SpawnError("agent_spawn chỉ chạy trên Windows")
    sa = _SA(ctypes.sizeof(_SA), None, False)
    in_r, in_w = wintypes.HANDLE(), wintypes.HANDLE()
    out_r, out_w = wintypes.HANDLE(), wintypes.HANDLE()
    err_r, err_w = wintypes.HANDLE(), wintypes.HANDLE()
    if not (_k32.CreatePipe(ctypes.byref(in_r), ctypes.byref(in_w),
                            ctypes.byref(sa), 0)
            and _k32.CreatePipe(ctypes.byref(out_r), ctypes.byref(out_w),
                                ctypes.byref(sa), 0)
            and _k32.CreatePipe(ctypes.byref(err_r), ctypes.byref(err_w),
                                ctypes.byref(sa), 0)):
        raise SpawnError("CreatePipe: " + str(ctypes.get_last_error()))
    c_in = c_out = c_err = None
    keep = [in_r.value, in_w.value, out_r.value, out_w.value,
            err_r.value, err_w.value]
    try:
        c_in = _inheritable_dup(in_r.value)
        c_out = _inheritable_dup(out_w.value)
        c_err = _inheritable_dup(err_w.value)
        si = _SI()
        si.cb = ctypes.sizeof(_SI)
        si.dwFlags = _STARTF_USESTDHANDLES
        si.hStdInput = c_in
        si.hStdOutput = c_out
        si.hStdError = c_err
        env_buf = ctypes.create_unicode_buffer(env_block)
        pi = _PI()
        ok = _adv.CreateProcessWithLogonW(
            agent_user, ".", password, _LOGON_WITH_PROFILE,
            None, cmdline,
            _CREATE_UNICODE_ENVIRONMENT | _CREATE_NO_WINDOW,
            ctypes.cast(env_buf, wintypes.LPVOID),
            workdir, ctypes.byref(si), ctypes.byref(pi))
        if not ok:
            raise SpawnError("CreateProcessWithLogonW: " +
                             str(ctypes.get_last_error()))
        job = _k32.CreateJobObjectW(None, None)
        if job:
            ext = _JOBEXT()
            ext.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
            _k32.SetInformationJobObject(
                job, _JobObjectExtendedLimitInformation,
                ctypes.byref(ext), ctypes.sizeof(_JOBEXT))
            _k32.AssignProcessToJobObject(job, pi.hProcess)
        _k32.CloseHandle(pi.hThread)

        p = AgentProc()
        p.pid = pi.dwProcessId
        p._hproc = pi.hProcess
        p._hjob = job
        # bridge giữ đầu của mình (không-inherit); open_osfhandle
        # chuyển ownership sang FileIO → đóng file = đóng handle.
        p.stdin = _wrap_in(in_w.value)
        p.stdout = _wrap_out(out_r.value)
        p.stderr = _wrap_out(err_r.value)
        keep = [out_w.value, in_r.value, err_w.value]  # đầu phía child
        return p
    finally:
        for h in keep:
            _k32.CloseHandle(h)
        for h in (c_in, c_out, c_err):
            if h:
                _k32.CloseHandle(h)


def spawn_brain(brain, workdir, cred_fp, bridge_token):
    """Entry chính cho chat-bridge.py: trả AgentProc nếu sandbox được,
    None khi không có cred (degrade), raise SpawnError khi có cred
    nhưng spawn fail (caller bắt → warn + degrade)."""
    pw = read_cred(cred_fp)
    if pw is None:
        return None
    agent_user = "troly-agent"
    # Resolve cmd → full path: PATH-search của child có thể fail khi
    # troly-agent không enumerate được dir chứa binary (deny-read chỉ
    # cho traverse) — ps1:970-973.
    cmd = shutil.which(brain["cmd"]) or brain["cmd"]
    cmdline = '"' + cmd + '"'
    for a in brain.get("args") or []:
        cmdline += ' "' + str(a) + '"'
    env_block = sandbox_env(agent_user, bridge_token)
    return spawn(cmdline, workdir, env_block, agent_user, pw)
