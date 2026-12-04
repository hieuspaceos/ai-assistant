#!/usr/bin/env python3
"""win_integrate.py — lớp tích hợp Windows cho bản portable Trợ Lý AI.

Một module duy nhất lo:
  - shortcut Start Menu/Desktop/Startup (.lnk qua WScript.Shell COM)
  - bật/tắt autostart theo workspace/config.json
  - entry HKCU Uninstall cho Settings > Apps
  - helper giết process app cho tray/uninstall

Chạy được import trên non-Windows để unit-test phần path/args; mọi thao
tác đụng winreg/process/PowerShell đều guard theo sys.platform hoặc
cờ dry_run.
"""
import base64, ctypes, json, ntpath, os, re, subprocess, sys, time

APP_NAME = "Trợ Lý AI"
UNINSTALL_REG = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\TroLyAI"
STATE_FILE = os.path.join(".devin", "win-integrate.json")
KEEP_DATA_DIRS = {"workspace", ".devin"}


def is_windows():
    return sys.platform == "win32"


def app_root(app_dir=None):
    if app_dir and re.match(r"^[A-Za-z]:[\\/]", str(app_dir)):
        # Unit-test trên non-Windows vẫn cần giữ nguyên drive path Windows.
        return ntpath.normpath(str(app_dir))
    return os.path.abspath(app_dir or os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))


def load_json(fp, default):
    try:
        with open(fp, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(fp, data):
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    tmp = fp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, fp)


def config_fp(app_dir):
    return os.path.join(app_root(app_dir), "workspace", "config.json")


def load_config(app_dir):
    return load_json(config_fp(app_dir), {})


def autostart_enabled(app_dir):
    # Mặc định bật; user tắt thì config có autostart:false và ensure
    # không bao giờ tự tạo lại Startup shortcut.
    return load_config(app_dir).get("autostart") is not False


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def _ps_encoded(script):
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def powershell_command(script):
    return ["powershell", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-EncodedCommand",
            _ps_encoded(script)]


def run_powershell(script, timeout=15, dry_run=False):
    cmd = powershell_command(script)
    if dry_run:
        return {"ok": True, "cmd": cmd, "script": script, "dry_run": True}
    if not is_windows():
        raise RuntimeError("chỉ chạy shortcut/process integration trên Windows")
    p = subprocess.run(cmd, capture_output=True, text=True,
                       timeout=timeout)
    return {"ok": p.returncode == 0, "cmd": cmd, "script": script,
            "stdout": p.stdout, "stderr": p.stderr,
            "returncode": p.returncode}


def _guid_bytes_le(text):
    import uuid
    return uuid.UUID(text).bytes_le


class _GUID16(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


def known_folder(folder_guid):
    """SHGetKnownFolderPath — cần cho Desktop vì OneDrive thường redirect."""
    if not is_windows():
        return None
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        g = _GUID16()
        raw = _guid_bytes_le(folder_guid)
        for i, b in enumerate(raw):
            g.bytes[i] = b
        out = ctypes.c_wchar_p()
        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(_GUID16), ctypes.c_ulong,
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        hr = shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None,
                                          ctypes.byref(out))
        if hr == 0 and out.value:
            path = out.value
            ole32.CoTaskMemFree(ctypes.cast(out, ctypes.c_void_p))
            return path
    except Exception:
        pass
    return None


def shell_paths(app_dir=None, env=None):
    use_real_env = env is None
    env = dict(os.environ if env is None else env)
    app_dir = app_root(app_dir)
    userprofile = env.get("USERPROFILE") or ntpath.join("C:\\Users", "User")
    appdata = env.get("APPDATA") or ntpath.join(
        userprofile, "AppData", "Roaming")
    programs = ntpath.join(
        appdata, "Microsoft", "Windows", "Start Menu", "Programs")
    desktop = None
    if use_real_env:
        # FOLDERID_Desktop — OneDrive redirect thì env USERPROFILE\Desktop sai.
        desktop = known_folder("{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}")
    desktop = desktop or ntpath.join(userprofile, "Desktop")
    app_menu_dir = ntpath.join(programs, APP_NAME)
    return {
        "app_dir": app_dir,
        "programs": programs,
        "app_menu_dir": app_menu_dir,
        "start_menu_lnk": ntpath.join(app_menu_dir, APP_NAME + ".lnk"),
        "desktop_lnk": ntpath.join(desktop, APP_NAME + ".lnk"),
        "startup_dir": ntpath.join(programs, "Startup"),
        "startup_lnk": ntpath.join(programs, "Startup", APP_NAME + ".lnk"),
        "uninstall_lnk": ntpath.join(app_menu_dir, "Gỡ Trợ Lý AI.lnk"),
        "icon": ntpath.join(app_dir, "web", "troly.ico"),
        "start_bat": ntpath.join(app_dir, "start.bat"),
        "python": ntpath.join(app_dir, "python", "python.exe"),
        "uninstall_py": ntpath.join(app_dir, "tools", "uninstall.py"),
        "state": ntpath.join(app_dir, STATE_FILE),
    }


def shortcut_specs(app_dir=None, env=None, include_autostart=None):
    p = shell_paths(app_dir, env)
    include_autostart = autostart_enabled(p["app_dir"]) \
        if include_autostart is None else bool(include_autostart)
    common = {
        "working_dir": p["app_dir"],
        "icon": p["icon"] + ",0",
        "window_style": 7,
    }
    specs = [
        dict(common, path=p["start_menu_lnk"], target=p["start_bat"],
             arguments="", description="Mở Trợ Lý AI"),
        dict(common, path=p["desktop_lnk"], target=p["start_bat"],
             arguments="", description="Mở Trợ Lý AI"),
        dict(common, path=p["uninstall_lnk"], target=p["python"],
             arguments='"%s"' % p["uninstall_py"], window_style=1,
             description="Gỡ Trợ Lý AI"),
    ]
    if include_autostart:
        specs.append(dict(common, path=p["startup_lnk"],
                          target=p["start_bat"], arguments="",
                          description="Mở Trợ Lý AI cùng Windows"))
    return specs


def shortcut_script(specs):
    lines = ["$ws = New-Object -ComObject WScript.Shell"]
    for s in specs:
        lines += [
            "$sc = $ws.CreateShortcut(%s)" % _ps_quote(s["path"]),
            "$sc.TargetPath = %s" % _ps_quote(s["target"]),
            "$sc.Arguments = %s" % _ps_quote(s.get("arguments", "")),
            "$sc.WorkingDirectory = %s" % _ps_quote(s["working_dir"]),
            "$sc.WindowStyle = %d" % int(s.get("window_style", 7)),
            "$sc.IconLocation = %s" % _ps_quote(s.get("icon", "")),
            "$sc.Description = %s" % _ps_quote(s.get("description", "")),
            "$sc.Save()",
        ]
    return "\n".join(lines)


def write_shortcuts(specs, dry_run=False):
    if not dry_run:
        for s in specs:
            os.makedirs(os.path.dirname(s["path"]), exist_ok=True)
    return run_powershell(shortcut_script(specs), dry_run=dry_run)


def version_of(app_dir):
    try:
        with open(os.path.join(app_root(app_dir), "VERSION"),
                  encoding="utf-8") as f:
            return f.read().strip() or "0"
    except OSError:
        return "0"


def write_uninstall_key(app_dir=None, dry_run=False):
    app_dir = app_root(app_dir)
    p = shell_paths(app_dir)
    vals = {
        "DisplayName": APP_NAME,
        "DisplayVersion": version_of(app_dir),
        "Publisher": "TroLy",
        "DisplayIcon": p["icon"],
        "InstallLocation": app_dir,
        "UninstallString": '"%s" "%s"' % (p["python"], p["uninstall_py"]),
    }
    if dry_run or not is_windows():
        return {"ok": True, "key": "HKCU\\" + UNINSTALL_REG,
                "values": vals, "dry_run": dry_run or not is_windows()}
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL_REG,
                            0, winreg.KEY_SET_VALUE) as k:
        for name, val in vals.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, 40960)
    return {"ok": True, "key": "HKCU\\" + UNINSTALL_REG, "values": vals}


def delete_uninstall_key(dry_run=False):
    if dry_run or not is_windows():
        return {"ok": True, "key": "HKCU\\" + UNINSTALL_REG,
                "dry_run": dry_run or not is_windows()}
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG)
    except FileNotFoundError:
        pass
    return {"ok": True, "key": "HKCU\\" + UNINSTALL_REG}


def _state_fp(app_dir):
    return os.path.join(app_root(app_dir), STATE_FILE)


def _load_state(app_dir):
    return load_json(_state_fp(app_dir), {})


def _save_state(app_dir, state):
    save_json(_state_fp(app_dir), state)


def ensure(app_dir=None, dry_run=False):
    """Tạo/đảm bảo shortcut + uninstall entry. Idempotent.

    Shortcut chỉ ghi lại khi thiếu hoặc app_dir đổi — ensure chạy mỗi boot
    nên không spawn PowerShell vô ích. Registry HKCU ghi idempotent rẻ.
    """
    app_dir = app_root(app_dir)
    p = shell_paths(app_dir)
    specs = shortcut_specs(app_dir)
    state = _load_state(app_dir)
    missing = [s for s in specs if not os.path.exists(s["path"])]
    actions = []
    errors = []
    stale_state = state.get("app_dir") != app_dir
    if missing or stale_state or dry_run:
        try:
            r = write_shortcuts(specs, dry_run=dry_run)
            actions.append({"action": "write-shortcuts",
                            "count": len(specs), "ok": r.get("ok")})
            if not r.get("ok"):
                errors.append((r.get("stderr") or "powershell lỗi").strip())
        except Exception as e:
            errors.append(str(e))
            actions.append({"action": "write-shortcuts", "ok": False,
                            "error": str(e)})
    else:
        actions.append({"action": "write-shortcuts", "skipped": True})
    try:
        actions.append({"action": "uninstall-key",
                        **write_uninstall_key(app_dir, dry_run=dry_run)})
    except Exception as e:
        errors.append(str(e))
        actions.append({"action": "uninstall-key", "ok": False,
                        "error": str(e)})
    shortcut_failed = any(a.get("action") == "write-shortcuts" and
                          a.get("ok") is False for a in actions)
    if not dry_run and not shortcut_failed:
        _save_state(app_dir, {"app_dir": app_dir, "version": version_of(app_dir),
                              "updated": int(time.time())})
    return {"ok": not errors, "actions": actions, "errors": errors,
            "autostart": autostart_enabled(app_dir)}


def autostart(mode, app_dir=None, dry_run=False):
    """autostart on|off|status — source of truth là workspace/config.json."""
    app_dir = app_root(app_dir)
    p = shell_paths(app_dir)
    cfg = load_config(app_dir)
    if mode == "status":
        return {"enabled": cfg.get("autostart") is not False,
                "lnk_exists": os.path.exists(p["startup_lnk"]),
                "path": p["startup_lnk"]}
    if mode not in ("on", "off"):
        raise ValueError("mode phải là on/off/status")
    enabled = mode == "on"
    cfg["autostart"] = enabled
    actions = []
    if enabled:
        if not is_windows() and not dry_run:
            actions.append({"action": "create", "path": p["startup_lnk"],
                            "skipped": True, "unsupported": True,
                            "ok": True})
        else:
            spec = [s for s in shortcut_specs(app_dir, include_autostart=True)
                    if s["path"] == p["startup_lnk"]]
            r = write_shortcuts(spec, dry_run=dry_run)
            actions.append({"action": "create", "path": p["startup_lnk"],
                            "ok": r.get("ok")})
            if not r.get("ok"):
                return {"ok": False, "enabled": enabled, "actions": actions,
                        "error": (r.get("stderr") or "không tạo được shortcut").strip()}
    else:
        try:
            if not dry_run:
                os.unlink(p["startup_lnk"])
            actions.append({"action": "remove", "path": p["startup_lnk"],
                            "ok": True})
        except FileNotFoundError:
            actions.append({"action": "remove", "path": p["startup_lnk"],
                            "missing": True, "ok": True})
        except OSError as e:
            return {"ok": False, "enabled": enabled, "actions": actions,
                    "error": str(e)}
    if not dry_run:
        save_json(config_fp(app_dir), cfg)
    return {"ok": True, "enabled": enabled, "actions": actions,
            "path": p["startup_lnk"]}


def uninstall(app_dir=None, dry_run=False):
    """Gỡ integration — KHÔNG xoá folder app (uninstall.py lo phần đó)."""
    app_dir = app_root(app_dir)
    p = shell_paths(app_dir)
    removed = []
    for fp in (p["startup_lnk"], p["start_menu_lnk"], p["desktop_lnk"],
               p["uninstall_lnk"]):
        try:
            if not dry_run:
                os.unlink(fp)
            removed.append({"path": fp, "removed": True})
        except FileNotFoundError:
            removed.append({"path": fp, "removed": False, "missing": True})
        except OSError as e:
            removed.append({"path": fp, "removed": False, "error": str(e)})
    if not dry_run:
        try:
            os.rmdir(p["app_menu_dir"])
        except OSError:
            pass
    reg = delete_uninstall_key(dry_run=dry_run)
    ok = all(x.get("removed") or x.get("missing") for x in removed)
    return {"ok": ok, "shortcuts": removed, "registry": reg}


def signal_tray_remove():
    """Báo tray gỡ icon trước khi bị force-kill — tránh icon ma trong khay."""
    if not is_windows():
        return False
    try:
        u = ctypes.windll.user32
        u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        u.FindWindowW.restype = ctypes.c_void_p
        u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                   ctypes.c_size_t, ctypes.c_ssize_t]
        hwnd = u.FindWindowW("TroLyTrayWindow", None)
        if hwnd:
            WM_APP = 0x8000
            u.PostMessageW(hwnd, WM_APP + 42, 0, 0)   # WM_TRAY_REMOVE
            return True
    except Exception:
        pass
    return False


# ---------- process cleanup: tray Thoát + uninstall dùng chung ----------

def _kill_script(app_dir, exclude_pids):
    ids = ",".join(str(int(x)) for x in exclude_pids) or "0"
    return r'''
$dir = %s
$exclude = @(%s)
$items = Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -and $_.ProcessId -ne $PID -and
  -not ($exclude -contains $_.ProcessId) -and
  $_.CommandLine.IndexOf($dir, [StringComparison]::OrdinalIgnoreCase) -ge 0
}
$bridge = @($items | Where-Object { $_.CommandLine -match 'chat-bridge\.py' })
$rest = @($items | Where-Object { $_.CommandLine -notmatch 'chat-bridge\.py' })
foreach ($proc in ($bridge + $rest)) {
  try {
    Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
    Wait-Process -Id $proc.ProcessId -Timeout 5 -ErrorAction SilentlyContinue
    Write-Output ("killed " + $proc.ProcessId)
  } catch {}
}
''' % (_ps_quote(app_dir), ids)


def _kill_by_image_fallback(app_dir, exclude_pids):
    """Fallback ctypes: giết process có image nằm trong python/ của app.

    Không đọc được cmdline, nhưng đủ cho python/pythonw bundle khi WMI/
    PowerShell không có. Không bao giờ giết current process.
    """
    if not is_windows():
        return []
    killed = []
    try:
        k32 = ctypes.windll.kernel32
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        PROCESS_TERMINATE = 0x0001
        TH32CS_SNAPPROCESS = 0x2

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_wchar * 260)]

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap in (-1, ctypes.c_void_p(-1).value):
            return []
        try:
            ent = PROCESSENTRY32W()
            ent.dwSize = ctypes.sizeof(ent)
            ok = k32.Process32FirstW(snap, ctypes.byref(ent))
            root = os.path.normcase(os.path.abspath(app_dir))
            while ok:
                pid = int(ent.th32ProcessID)
                if pid and pid not in exclude_pids and pid != os.getpid():
                    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,
                                        False, pid)
                    if h:
                        buf = ctypes.create_unicode_buffer(1024)
                        size = ctypes.c_ulong(len(buf))
                        image = None
                        try:
                            if k32.QueryFullProcessImageNameW(
                                    h, 0, buf, ctypes.byref(size)):
                                image = os.path.normcase(os.path.abspath(
                                    buf.value))
                        finally:
                            k32.CloseHandle(h)
                        if image and image.startswith(root + os.sep):
                            h2 = k32.OpenProcess(PROCESS_TERMINATE, False, pid)
                            if h2:
                                if k32.TerminateProcess(h2, 1):
                                    killed.append(pid)
                                k32.CloseHandle(h2)
                ok = k32.Process32NextW(snap, ctypes.byref(ent))
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return killed


def kill_pidfile(fp):
    try:
        pid = int(open(fp, encoding="utf-8").read().strip())
    except Exception:
        return None
    try:
        if is_windows():
            k32 = ctypes.windll.kernel32
            # Kiểm image trước: pidfile cũ sau crash có thể trỏ vào PID đã
            # được Windows cấp lại cho process vô can.
            hq = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED
            if not hq:
                return None
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = ctypes.c_ulong(len(buf))
                if not k32.QueryFullProcessImageNameW(
                        hq, 0, buf, ctypes.byref(size)):
                    return None
                if ntpath.basename(buf.value).lower() != "ttyd.exe":
                    return None
            finally:
                k32.CloseHandle(hq)
            h = k32.OpenProcess(0x0001, False, pid)   # PROCESS_TERMINATE
            if h:
                k32.TerminateProcess(h, 1)
                k32.CloseHandle(h)
                return pid
        else:
            os.kill(pid, 15)
            return pid
    except Exception:
        return None
    return None


def kill_app_processes(app_dir=None, exclude_pids=(), dry_run=False):
    """Giết cây process của app theo cmdline chứa app_dir.

    Bridge bị giết đầu tiên trong script PowerShell — Job KILL_ON_JOB_CLOSE
    của nó kéo não con xuống cùng. ttyd không nằm dưới app dir nên giết
    thêm qua .devin/ttyd.pid. Fallback ctypes chỉ đủ cho bundle python.
    """
    app_dir = app_root(app_dir)
    exclude = {int(os.getpid())} | {int(x) for x in exclude_pids}
    ttyd_fp = os.path.join(app_dir, ".devin", "ttyd.pid")
    if dry_run:
        return {"ok": True, "dry_run": True, "scan": "cmdline chứa app dir",
                "app_dir": app_dir, "exclude": sorted(exclude),
                "pidfiles": [ttyd_fp]}
    if not is_windows():
        return {"ok": False, "error": "chỉ hỗ trợ Windows",
                "pidfiles": [ttyd_fp]}
    killed = []
    errors = []
    if signal_tray_remove():
        time.sleep(0.25)
    try:
        r = run_powershell(_kill_script(app_dir, exclude), timeout=12)
        if r.get("ok"):
            killed += [int(x) for x in
                       re.findall(r"killed\s+(\d+)", r.get("stdout", ""))]
        else:
            errors.append((r.get("stderr") or "powershell lỗi").strip())
    except Exception as e:
        errors.append(str(e))
    if errors:
        killed += _kill_by_image_fallback(app_dir, exclude)
    ttyd = kill_pidfile(ttyd_fp)
    if ttyd:
        killed.append(ttyd)
    return {"ok": not errors or bool(killed), "killed": killed,
            "errors": errors, "pidfiles": [ttyd_fp]}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    app_dir = None
    if argv and os.path.isdir(os.path.abspath(argv[-1])):
        app_dir = argv.pop()
    cmd = argv[0] if argv else "ensure"
    try:
        if cmd == "ensure":
            out = ensure(app_dir, dry_run=dry)
        elif cmd == "autostart":
            mode = argv[1] if len(argv) > 1 else "status"
            out = autostart(mode, app_dir, dry_run=dry)
        elif cmd == "uninstall":
            out = uninstall(app_dir, dry_run=dry)
        elif cmd == "kill":
            out = kill_app_processes(app_dir, dry_run=dry)
        else:
            raise SystemExit(
                "dùng: python win_integrate.py [ensure|autostart on|off|status|"
                "uninstall|kill] [app_dir] [--dry-run]")
    except Exception as e:
        print("win_integrate: lỗi —", e)
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
