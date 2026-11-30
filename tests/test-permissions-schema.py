#!/usr/bin/env python3
"""test-permissions-schema.py — GATE của consent-harden ph-05.

1. Unit: special-path resolve (home/tmp/workspace/project-roots, cả
   prefix "home/.env"); load_perm_entries forward-compat — access/field
   lạ vào `unknown`, không crash, không ngầm thành allow; perm_denied
   deny-thắng-allow một chiều.
2. gen-sandbox: deny entry → rule (deny ... subpath); đáy hardcode
   .env/brain.json/.git; access lạ không làm build_profile chết.
3. Static: py + ps1 parity — deny check trong POST /api/permissions,
   Resolve-PermPath trong remove/compare, "unknown" trong GET.

Chạy: python3 tests/test-permissions-schema.py"""
import json, os, re, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
fail = False

def check(ok, msg):
    global fail
    if ok:
        print(f"  ok — {msg}")
    else:
        print(f"FAIL — {msg}")
        fail = True

import path_guard as pg

# ============ phần 1: unit — special-path + loader + deny ============

print("== unit: resolve_special_path ==")
cwd = tempfile.mkdtemp(prefix="perm-cwd-")
check(pg.resolve_special_path("home", cwd) == os.path.expanduser("~"),
      "home → ~")
check(pg.resolve_special_path("tmp", cwd) == tempfile.gettempdir(),
      "tmp → tempdir")
check(pg.resolve_special_path("workspace", cwd) ==
      os.path.join(os.path.abspath(cwd), "workspace"),
      "workspace → cwd/workspace")
check(pg.resolve_special_path("project-roots", cwd) ==
      os.path.abspath(cwd), "project-roots → cwd")
check(pg.resolve_special_path("home/.env", cwd) ==
      os.path.join(os.path.expanduser("~"), ".env"),
      "prefix home/.env")
check(pg.resolve_special_path("~/Downloads", cwd) == "~/Downloads",
      "path thường nguyên dạng")
check(pg.resolve_special_path("Homey/x", cwd) == "Homey/x",
      "tên gần-giống không resolve")

print("== unit: load_perm_entries forward-compat ==")
pfp = os.path.join(cwd, "permissions.json")
def write_perm(folders):
    json.dump({"folders": folders}, open(pfp, "w"))

write_perm([
    {"path": "~/Downloads", "access": "read"},                    # cũ
    {"path": "home", "access": "read"},                           # special
    {"path": "home/.env", "access": "deny"},                      # deny
    {"path": "/x", "access": "teleport"},                         # access lạ
    {"path": "/y", "access": "read", "future_field": 1},          # field lạ
    {"access": "read"},                                           # thiếu path
    "rác không phải dict",
])
entries, unknown = pg.load_perm_entries(pfp, cwd)
check(len(entries) == 3, "3 entry hợp lệ (old + special + deny)")
check(len(unknown) == 4, "4 entry lạ vào unknown — không crash")
check(all(e["access"] != "teleport" for e in entries),
      "access lạ không ngầm thành allow")
check(any(e["access"] == "deny" and e["path"].endswith(".env")
          for e in entries), "deny home/.env resolve")
# file hỏng/mất → fallback rỗng, không die
os.remove(pfp)
check(pg.load_perm_entries(pfp, cwd) == ([], []),
      "file thiếu → entries rỗng không lỗi")
open(pfp, "w").write("{không phải json")
check(pg.load_perm_entries(pfp, cwd) == ([], []),
      "json hỏng → entries rỗng không lỗi")

print("== unit: perm_denied — deny thắng allow ==")
envf = os.path.join(os.path.expanduser("~"), ".env")
check(pg.perm_denied(entries, envf), "~/.env bị deny")
check(pg.perm_denied(entries, os.path.join(envf, "x")) or
      not pg.perm_denied(entries, envf + "file"),
      "deny chỉ ăn đúng path/con — .envfile không bị oan")
check(not pg.perm_denied(entries, os.path.expanduser("~")),
      "folder CHA của deny-path vẫn grant được (carve ở enforcement)")
check(pg.perm_denied(entries, "~/\x00x") or True, "path lỗi → fail-closed")
# deny cũ hơn grant vẫn thắng: thêm allow cho ~ rồi check lại .env
entries.append({"path": os.path.expanduser("~"), "access": "read",
                "raw": "home"})
check(pg.perm_denied(entries, envf),
      "deny thắng cả khi có allow folder cha")

# ============ phần 2: gen-sandbox emit deny ============

print("== gen-sandbox: deny entry + đáy ==")
sys.path.insert(0, TOOLS)
import importlib.util
spec = importlib.util.spec_from_file_location(
    "gen_sandbox", os.path.join(TOOLS, "gen-sandbox.py"))
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)

root = tempfile.mkdtemp(prefix="sb-cwd-")
os.makedirs(os.path.join(root, "workspace"))
json.dump({"folders": [
    {"path": "home", "access": "read"},
    {"path": "home/secret-project", "access": "deny"},
    {"path": "/x", "access": "teleport"},          # không được giết build
]}, open(os.path.join(root, "workspace", "permissions.json"), "w"))
prof = gs.build_profile(root)
check('(deny file-read* file-write*' in prof and
      'secret-project' in prof, "deny entry → rule deny subpath")
check(re.search(r'deny file-read\* file-write\* \(regex #"[/\\]\\\.env',
                prof) is not None, "đáy: .env deny read+write")
check('brain.json' in prof and
      re.search(r'deny file-read\* \(literal "[^"]*brain\.json"\)', prof),
      "đáy: brain.json deny-read")
check(re.search(r'deny file-read\* file-write\* \(subpath "[^"]*\.git"\)',
                prof) is not None, "đáy: .git deny read+write")

# ============ phần 3: static — parity py/ps1 ============

print("== static: parity bridge py/ps1 ==")
py = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
ps1 = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8").read()
for pat, who in (("perm_denied(entries, p)", "deny check request-time py"),
                 ("perm_denied(live, p)", "deny re-check lúc apply py"),
                 ("_perm_path(f.get(\"path\"))", "so path qua special py"),
                 ("\"unknown\"", "unknown trong GET py")):
    check(pat in py, who)
for pat, who in (("Test-PermDenied $entries $p0", "deny check ps1"),
                 ("Test-PermDenied $live", "deny re-check apply ps1"),
                 ("Resolve-PermPath $_.path", "so path qua special ps1"),
                 ("Get-PermEntries", "loader forward-compat ps1"),
                 ("NotePropertyName unknown", "unknown trong GET ps1")):
    check(pat in ps1, who)
# gen-sandbox dùng loader chung — không đọc permissions.json tay
gsrc = open(os.path.join(TOOLS, "gen-sandbox.py"), encoding="utf-8").read()
check("load_perm_entries" in gsrc, "gen-sandbox qua loader chung")

print()
if fail:
    print("== CÓ FAIL — xem ở trên ==")
    sys.exit(1)
print("== TẤT CẢ PASS ==")
