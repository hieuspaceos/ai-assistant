#!/usr/bin/env python3
"""test-fs-op.py — endpoint /api/fs-op (no-llm-macro ph-01): macro
chạy thẳng không tốn não. Kiểm: allow/deny theo vùng ghi, delete →
.trash, từ chối xoá trong .trash, tool allowlist, ../ traversal.

Chạy: python3 tests/test-fs-op.py"""
import json, os, secrets, shutil, socket, subprocess, sys, tempfile
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
TOKEN = "test-" + secrets.token_hex(12)

fails, passed = [], []

def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]
    s.close(); return p

def call(url, body, token=TOKEN):
    req = urllib.request.Request(url, method="POST",
                                 data=json.dumps(body).encode())
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Bridge-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}

def wait_health(url, tries=60):
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return True
        except Exception:
            import time; time.sleep(0.2)
    return False

def main():
    workdir = tempfile.mkdtemp(prefix="fsop-test-")
    os.makedirs(os.path.join(workdir, ".devin"))
    os.makedirs(os.path.join(workdir, "workspace"))
    os.makedirs(os.path.join(workdir, "tools"))
    # tools thật được symlink vào để op "tool" gọi được script repo
    os.symlink(os.path.join(TOOLS, "gom-file.py"),
               os.path.join(workdir, "tools", "gom-file.py"))
    json.dump({"id": "none", "cmd": "__no_such_brain__", "args": []},
              open(os.path.join(workdir, "brain.json"), "w"))
    open(os.path.join(workdir, ".devin", "bridge.token"), "w").write(TOKEN)
    json.dump({"version": 1, "folders": [
        {"path": "~/Downloads", "access": "read"}]},   # chỉ đọc
        open(os.path.join(workdir, "workspace", "permissions.json"), "w"))
    port = free_port()
    proc = subprocess.Popen([sys.executable,
                             os.path.join(TOOLS, "chat-bridge.py"),
                             str(port), workdir],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        check("health", wait_health(base + "/api/health"))
        # realpath: macOS /var→/private/var — bridge trả path đã resolve
        ws = os.path.realpath(os.path.join(workdir, "workspace"))

        # dữ liệu mồi
        os.makedirs(os.path.join(ws, "inbox"))
        with open(os.path.join(ws, "inbox", "a.txt"), "w") as f:
            f.write("x")

        # --- copy trong workspace → OK ---
        st, d = call(base + "/api/fs-op",
                     {"op": "copy",
                      "src": os.path.join(ws, "inbox", "a.txt"),
                      "dst": os.path.join(ws, "b.txt")})
        check("copy trong workspace", st == 200 and d.get("ok"),
              f"{st} {d}")
        check("copy đã ghi file",
              os.path.isfile(os.path.join(ws, "b.txt")))

        # --- copy_tree ---
        st, d = call(base + "/api/fs-op",
                     {"op": "copy_tree", "src": os.path.join(ws, "inbox"),
                      "dst": os.path.join(ws, "inbox2")})
        check("copy_tree", st == 200 and d.get("ok"), f"{st} {d}")

        # --- dst ngoài vùng ghi → 403 ---
        outside = os.path.join(workdir, "outside.txt")
        st, d = call(base + "/api/fs-op",
                     {"op": "copy",
                      "src": os.path.join(ws, "inbox", "a.txt"),
                      "dst": outside})
        check("copy ra ngoài → 403", st == 403, f"{st} {d}")
        check("không ghi ra ngoài", not os.path.exists(outside))

        # --- grant read-only cũng bị chặn ---
        dl = os.path.expanduser("~/Downloads")
        st, d = call(base + "/api/fs-op",
                     {"op": "copy",
                      "src": os.path.join(ws, "inbox", "a.txt"),
                      "dst": os.path.join(dl, "fsop-test.txt")})
        check("dst dưới grant read-only → 403", st == 403, f"{st} {d}")

        # --- ../ traversal thoát workspace → 403 ---
        st, d = call(base + "/api/fs-op",
                     {"op": "copy",
                      "src": os.path.join(ws, "inbox", "a.txt"),
                      "dst": os.path.join(ws, "..", "escape.txt")})
        check("dst ../ → 403", st == 403, f"{st} {d}")
        check("không thoát ra ngoài",
              not os.path.exists(os.path.join(workdir, "escape.txt")))

        # --- delete → .trash ---
        st, d = call(base + "/api/fs-op",
                     {"op": "delete", "src": os.path.join(ws, "b.txt")})
        check("delete → trash", st == 200 and d.get("ok"), f"{st} {d}")
        check("file vào .trash",
              not os.path.exists(os.path.join(ws, "b.txt"))
              and d.get("dst", "").startswith(
                  os.path.join(ws, ".trash")))

        # --- xoá trong .trash → từ chối ---
        victim = os.path.join(d["dst"], "b.txt")
        st, d = call(base + "/api/fs-op", {"op": "delete", "src": victim})
        check("xoá trong .trash → 403", st == 403, f"{st} {d}")

        # --- move ---
        st, d = call(base + "/api/fs-op",
                     {"op": "move",
                      "src": os.path.join(ws, "inbox2", "a.txt"),
                      "dst": os.path.join(ws, "moved.txt")})
        check("move", st == 200 and d.get("ok"), f"{st} {d}")

        # --- tool: script lạ → 403 ---
        st, d = call(base + "/api/fs-op",
                     {"op": "tool", "script": "evil.py", "args": []})
        check("tool script lạ → 403", st == 403, f"{st} {d}")
        st, d = call(base + "/api/fs-op",
                     {"op": "tool", "script": "../chat-bridge.py",
                      "args": []})
        check("tool path-trick → 403", st == 403, f"{st} {d}")

        # --- tool: arg metachar → 403 ---
        st, d = call(base + "/api/fs-op",
                     {"op": "tool", "script": "gom-file.py",
                      "args": ["x;rm -rf ~"]})
        check("tool arg metachar → 403", st == 403, f"{st} {d}")

        # --- tool: chạy script repo thật trong workspace ---
        messy = os.path.join(ws, "messy")
        os.makedirs(messy)
        for n in ("p.pdf", "q.jpg"):
            open(os.path.join(messy, n), "w").write("x")
        st, d = call(base + "/api/fs-op",
                     {"op": "tool", "script": "gom-file.py",
                      "args": [messy]})
        check("tool gom-file chạy", st == 200 and d.get("ok"), f"{st} {d}")
        check("gom-file đã gom",
              os.path.isfile(os.path.join(messy, "tai-lieu", "p.pdf")))

        # --- không token → 401 ---
        st, _ = call(base + "/api/fs-op",
                     {"op": "copy", "src": "a", "dst": "b"}, token=None)
        check("thiếu token → 401", st == 401, str(st))

        # --- audit: consents.jsonl có dòng fsop ---
        cfp = os.path.join(workdir, ".logs", "consents.jsonl")
        rows = [json.loads(l) for l in open(cfp)] \
            if os.path.isfile(cfp) else []
        check("audit fsop ghi consents",
              any(r.get("audit_id") == "fsop" for r in rows))
        check("audit có cả deny",
              any(r.get("result") == "deny" for r in rows))
    finally:
        proc.terminate()
        shutil.rmtree(workdir, ignore_errors=True)

    print(f"\n{len(passed)} PASS / {len(fails)} FAIL")
    if fails:
        for f in fails:
            print("  -", f)
        sys.exit(1)

if __name__ == "__main__":
    main()
