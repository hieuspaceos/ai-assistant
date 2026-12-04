#!/usr/bin/env python3
"""uninstall.py — gỡ Trợ Lý AI portable trên Windows.

Mặc định GIỮ workspace/ + .devin/ (dữ liệu học viên sống hơn app). Chỉ
xoá hẳn folder app khi user xác nhận rõ hoặc truyền --full --yes.
"""
import argparse, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win_integrate                              # noqa: E402

APP_DIR = os.path.abspath(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def deletion_items(app_dir, full=False):
    app_dir = os.path.abspath(app_dir)
    if full:
        return [app_dir]
    items = []
    try:
        for name in sorted(os.listdir(app_dir)):
            if name.lower() in win_integrate.KEEP_DATA_DIRS:
                continue
            items.append(os.path.join(app_dir, name))
    except OSError:
        pass
    return items


def deletion_batch(items):
    # Command truyền thẳng cho cmd.exe — CreateProcessW giữ Unicode, tránh
    # bẫy file .bat ANSI/OEM làm hỏng đường dẫn có dấu.
    parts = ["ping -n 3 127.0.0.1 >nul"]
    for path in items:
        if os.path.isdir(path):
            parts.append('if exist "%s\\" rmdir /s /q "%s"' % (path, path))
        else:
            parts.append('if exist "%s" del /f /q "%s"' % (path, path))
    return " & ".join(parts)


def spawn_delayed_delete(items, dry_run=False):
    command = deletion_batch(items)
    if dry_run:
        return {"ok": True, "dry_run": True, "cmd": command}
    if sys.platform != "win32":
        return {"ok": False, "error": "chỉ hỗ trợ Windows", "cmd": command}
    flags = getattr(subprocess, "DETACHED_PROCESS", 0x8) | \
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
    subprocess.Popen([os.environ.get("COMSPEC", "cmd.exe"), "/c", command],
                     creationflags=flags, close_fds=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True, "cmd": command}


def ask_delete_data():
    if not sys.stdin.isatty():
        return False
    print("Go Tro Ly AI.")
    print("Du lieu cua ban nam trong workspace/ va .devin/.")
    ans = input("Ban co muon xoa luon du lieu nay khong? [y/N] ")
    return ans.strip().lower() in ("y", "yes", "co", "c", "có")


def uninstall(app_dir=APP_DIR, full=False, yes=False, dry_run=False):
    app_dir = os.path.abspath(app_dir)
    if not full and yes:
        # --yes chỉ xác nhận luồng giữ dữ liệu; full vẫn phải có cờ riêng.
        full = False
    elif not full and not yes and not dry_run:
        full = ask_delete_data()
    items = deletion_items(app_dir, full=full)
    kill = win_integrate.kill_app_processes(
        app_dir, exclude_pids=(os.getpid(),), dry_run=dry_run)
    integrate = win_integrate.uninstall(app_dir, dry_run=dry_run)
    delete = spawn_delayed_delete(items, dry_run=dry_run)
    out = {"ok": bool(kill.get("ok", True)) and bool(integrate.get("ok")) and
           bool(delete.get("ok")), "kill": kill, "integrate": integrate,
           "delete": delete, "items": items, "mode":
           "full" if full else "keep-data"}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gỡ Trợ Lý AI portable")
    ap.add_argument("--dry-run", action="store_true",
                    help="in các bước sẽ làm, không đụng máy")
    ap.add_argument("--full", action="store_true",
                    help="xoá cả workspace/ + .devin/ (dữ liệu học viên)")
    ap.add_argument("--yes", action="store_true",
                    help="không hỏi console; với --full nghĩa là xác nhận xoá dữ liệu")
    ap.add_argument("app_dir", nargs="?", default=APP_DIR)
    ns = ap.parse_args(argv)
    if ns.full and not ns.yes and not ns.dry_run:
        if not sys.stdin.isatty():
            print("--full can xac nhan ro rang: them --yes hoac chay trong console.")
            return 1
        ans = input("--full se xoa luon du lieu hoc vien. Go YES de xac nhan: ")
        if ans != "YES":
            print("Huy — khong xoa gi.")
            return 1
    out = uninstall(ns.app_dir, full=ns.full, yes=ns.yes,
                    dry_run=ns.dry_run)
    import json
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.stdout.flush()
    if not ns.dry_run and sys.platform == "win32" and out.get("ok"):
        # python.exe đang chạy nằm trong folder bị xoá — trả control cho
        # cmd detached rồi thoát ngay để release image lock.
        os._exit(0)
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
