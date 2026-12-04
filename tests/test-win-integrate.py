#!/usr/bin/env python3
"""test-win-integrate.py — unit cho lớp Windows first-class.

Chạy được trên non-Windows: test path/shortcut script/config/idempotence
qua mock fs; phần winreg/process thật chỉ chạy trên Windows.
"""
import base64, json, os, shutil, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tray                                      # noqa: E402
import uninstall                                 # noqa: E402
import win_integrate as wi                       # noqa: E402

fail = False

def check(ok, msg):
    global fail
    print(("  ok — " if ok else "FAIL — ") + msg)
    if not ok:
        fail = True

print("== path + shortcut script ==")
env = {"APPDATA": r"C:\Users\A\AppData\Roaming",
       "USERPROFILE": r"C:\Users\A"}
p = wi.shell_paths(r"C:\TroLyAI", env=env)
check(p["start_menu_lnk"] == r"C:\Users\A\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Trợ Lý AI\Trợ Lý AI.lnk",
      "Start Menu path đúng")
check(p["desktop_lnk"] == r"C:\Users\A\Desktop\Trợ Lý AI.lnk",
      "Desktop path đúng")
check(p["startup_lnk"].endswith(r"Programs\Startup\Trợ Lý AI.lnk"),
      "Startup path đúng")
specs = wi.shortcut_specs(r"C:\TroLyAI", env=env, include_autostart=True)
check(len(specs) == 4, "mặc định có 4 shortcut (start menu/desktop/uninstall/startup)")
script = wi.shortcut_script(specs)
check("$sc.WindowStyle = 7" in script, "shortcut mở minimized")
check("WScript.Shell" in script and ".Save()" in script,
      "shortcut script dùng WScript.Shell COM")
cmd = wi.powershell_command(script)
decoded = base64.b64decode(cmd[-1]).decode("utf-16le")
check(decoded == script, "EncodedCommand decode về đúng script")

apos = wi.shortcut_script(wi.shortcut_specs(r"C:\Tro Ly's AI", env=env,
                                            include_autostart=False))
check("Tro Ly''s AI" in apos, "quote apostrophe trong PowerShell đúng")

print("== config autostart là source of truth ==")
tmp = tempfile.mkdtemp(prefix="winint-test-")
try:
    os.makedirs(os.path.join(tmp, "workspace"))
    json.dump({"autostart": False},
              open(os.path.join(tmp, "workspace", "config.json"), "w"))
    specs_off = wi.shortcut_specs(tmp, env=env)
    check(len(specs_off) == 3 and all(
        s["path"] != wi.shell_paths(tmp, env=env)["startup_lnk"]
        for s in specs_off),
        "autostart:false → ensure không tạo Startup lnk")
    json.dump({"autostart": True},
              open(os.path.join(tmp, "workspace", "config.json"), "w"))
    st = wi.autostart("status", tmp)
    check(st["enabled"] is True, "autostart status đọc config")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("== ensure idempotent trên mock fs ==")
tmp = tempfile.mkdtemp(prefix="winint-ensure-")
orig_shell, orig_write, orig_reg = wi.shell_paths, wi.write_shortcuts, wi.write_uninstall_key
try:
    os.makedirs(os.path.join(tmp, "workspace"))
    json.dump({}, open(os.path.join(tmp, "workspace", "config.json"), "w"))
    fp = {
        "app_dir": tmp,
        "start_menu_lnk": os.path.join(tmp, "menu", "Trợ Lý AI.lnk"),
        "desktop_lnk": os.path.join(tmp, "desktop", "Trợ Lý AI.lnk"),
        "startup_lnk": os.path.join(tmp, "startup", "Trợ Lý AI.lnk"),
        "uninstall_lnk": os.path.join(tmp, "menu", "Gỡ Trợ Lý AI.lnk"),
        "icon": os.path.join(tmp, "web", "troly.ico"),
        "start_bat": os.path.join(tmp, "start.bat"),
        "python": os.path.join(tmp, "python", "python.exe"),
        "uninstall_py": os.path.join(tmp, "tools", "uninstall.py"),
        "state": os.path.join(tmp, ".devin", "win-integrate.json"),
    }
    calls = []
    def fake_shell(app_dir=None, env=None):
        return fp
    def fake_write(specs, dry_run=False):
        calls.append(len(specs))
        for s in specs:
            os.makedirs(os.path.dirname(s["path"]), exist_ok=True)
            open(s["path"], "w").write("lnk")
        return {"ok": True}
    def fake_reg(app_dir=None, dry_run=False):
        return {"ok": True, "dry_run": dry_run}
    wi.shell_paths = fake_shell
    wi.write_shortcuts = fake_write
    wi.write_uninstall_key = fake_reg
    r1 = wi.ensure(tmp)
    r2 = wi.ensure(tmp)
    check(r1["ok"] and len(calls) == 1, "ensure lần đầu ghi shortcut")
    check(len(calls) == 1, "ensure lần hai skip khi file+state còn nguyên")
    os.unlink(fp["desktop_lnk"])
    wi.ensure(tmp)
    check(len(calls) == 2, "thiếu shortcut → ensure tự sửa")
finally:
    wi.shell_paths, wi.write_shortcuts, wi.write_uninstall_key = orig_shell, orig_write, orig_reg
    shutil.rmtree(tmp, ignore_errors=True)

print("== uninstall dry-run + keep-data ==")
tmp = tempfile.mkdtemp(prefix="winint-uninstall-")
try:
    for d in ("workspace", ".devin", "tools", "web"):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    open(os.path.join(tmp, "start.bat"), "w").write("@echo off")
    out = uninstall.uninstall(tmp, yes=True, dry_run=True)
    check(out["mode"] == "keep-data", "mặc định keep-data")
    names = {os.path.basename(x) for x in out["items"]}
    check("workspace" not in names and ".devin" not in names,
          "workspace/.devin không nằm trong danh sách xoá")
    check("start.bat" in names and "tools" in names,
          "file/folder app nằm trong danh sách xoá")
    check(out["kill"].get("dry_run") and out["delete"].get("dry_run"),
          "dry-run không đụng process/file")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("== tray logic cross-platform ==")
tmp = tempfile.mkdtemp(prefix="winint-tray-")
try:
    os.makedirs(os.path.join(tmp, ".devin"))
    open(os.path.join(tmp, ".devin", "bridge.token"), "w").write("tok123")
    t = tray.TrayApp(tmp)
    check(t.portal_url() == "http://127.0.0.1:8080/web/?t=tok123",
          "tray mở đúng URL portal 127.0.0.1 + token")
    check(tray.WM_TRAYICON == tray.WM_APP + 41 and tray.IDM_QUIT == 103,
          "tray constants/menu id ổn định")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("== dry-run không tạo file ngoài vùng test ==")
before = os.path.exists(os.path.expanduser("~/AppData"))
wi.ensure(r"C:\TroLyAI", dry_run=True)
after = os.path.exists(os.path.expanduser("~/AppData"))
check(before == after, "ensure --dry-run không mkdir ngoài máy")

print("FAIL" if fail else "ALL PASS")
sys.exit(1 if fail else 0)
