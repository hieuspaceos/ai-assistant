#!/usr/bin/env python3
"""test-consent-chain.py — consents.jsonl hash-chain (harness-lessons
ph-04): seq + prev=sha256(bytes-dòng-trước) + consents.head.

1. Live: bridge thật ghi 5 rows qua /api/fs-op (deny+ok đều ghi)
   → audit_verify báo chain OK, 5 chained; head file khớp đuôi.
2. Sửa 1 dòng giữa → break đúng seq; xoá 2 dòng cuối (giữ .head)
   → truncated.
3. Legacy (thiếu seq) → "N legacy + M chained"; genesis sau legacy
   phải có prev=null.
4. Static: ps1 Write-ConsentAudit có seq/prev/SHA256 + head file
   (parity — pwsh không có trên máy dev nên check tĩnh).

Chạy: python3 tests/test-consent-chain.py"""
import hashlib, json, os, secrets, shutil, socket, subprocess, sys
import tempfile, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
TOKEN = "test-" + secrets.token_hex(12)

fails, passed = [], []

def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]
    s.close(); return p

def call(url, body):
    req = urllib.request.Request(url, method="POST",
                                 data=json.dumps(body).encode())
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Bridge-Token", TOKEN)
    req.add_header("Origin", "http://localhost")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}

def wait_health(url, tries=60):
    import time
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return True
        except Exception:
            time.sleep(0.2)
    return False

import audit_verify as av


def live_chain():
    workdir = tempfile.mkdtemp(prefix="chain-test-")
    os.makedirs(os.path.join(workdir, ".devin"))
    os.makedirs(os.path.join(workdir, "workspace"))
    json.dump({"id": "none", "cmd": "__no_such_brain__", "args": []},
              open(os.path.join(workdir, "brain.json"), "w"))
    open(os.path.join(workdir, ".devin", "bridge.token"), "w").write(TOKEN)
    json.dump({"version": 1, "folders": []},
              open(os.path.join(workdir, "workspace", "permissions.json"), "w"))
    port = free_port()
    proc = subprocess.Popen([sys.executable,
                             os.path.join(TOOLS, "chat-bridge.py"),
                             str(port), workdir],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    cfp = os.path.join(workdir, ".logs", "consents.jsonl")
    try:
        base = f"http://127.0.0.1:{port}"
        check("health", wait_health(base + "/api/health"))
        # 5 rows: deny (ngoài vùng ghi) + ok (copy trong workspace)
        ws = os.path.join(workdir, "workspace")
        os.makedirs(ws, exist_ok=True)
        open(os.path.join(ws, "a.txt"), "w").write("x")
        for i in range(5):
            if i % 2:
                st, _ = call(base + "/api/fs-op",
                             {"op": "delete", "src": "/etc/passwd"})
                check(f"fs-op deny {i}", st == 200 or st == 403)
            else:
                st, _ = call(base + "/api/fs-op",
                             {"op": "copy", "src": "workspace/a.txt",
                              "dst": f"workspace/b{i}.txt"})
                check(f"fs-op {i}", st in (200, 400, 403))
        import time; time.sleep(0.3)
        rows = [json.loads(l) for l in open(cfp) if l.strip()]
        check("5 rows ghi được", len(rows) == 5, str(len(rows)))
        check("row đầu genesis seq=0 prev=null",
              rows and rows[0].get("seq") == 0 and rows[0].get("prev") is None)
        check("seq tăng dần 0..4",
              [r.get("seq") for r in rows] == list(range(5)))
        raw_lines = [l.strip() for l in
                     open(cfp, "rb").read().split(b"\n") if l.strip()]
        check("prev = sha256(dòng trước) đúng",
              all(rows[i]["prev"] == hashlib.sha256(raw_lines[i-1]).hexdigest()
                  for i in range(1, len(rows))))
        r = av.verify(cfp)
        check("verify chain OK", not r["breaks"] and not r["truncated"]
              and r["chained"] == 5, str(r))
        head = json.load(open(cfp + ".head"))
        check("head file khớp đuôi",
              head["seq"] == 4 and head["hash"] == r["head_hash"])
        # consumer cũ bỏ qua field lạ — rows vẫn parse đủ field cũ
        check("field cũ còn nguyên",
              all(k in rows[0] for k in
                  ("audit_id", "action", "who", "result")))
    finally:
        proc.terminate()
        shutil.rmtree(workdir, ignore_errors=True)


def synthetic():
    """Tamper/truncate/legacy trên file tự tạo — không cần bridge."""
    d = tempfile.mkdtemp(prefix="chain-ver-")
    fp = os.path.join(d, "consents.jsonl")
    try:
        lines = []
        prev = None
        for i in range(5):
            row = {"audit_id": f"r{i}", "seq": i, "prev": prev}
            lb = json.dumps(row).encode()
            prev = hashlib.sha256(lb).hexdigest()
            lines.append(lb)
        open(fp, "wb").write(b"\n".join(lines) + b"\n")
        json.dump({"seq": 4, "hash": hashlib.sha256(lines[-1]).hexdigest()},
                  open(fp + ".head", "w"))

        r = av.verify(fp)
        check("synthetic: chain OK 5", not r["breaks"] and r["chained"] == 5,
              str(r["breaks"]))

        # sửa nội dung dòng giữa → break ở seq SAU nó (prev không khớp)
        lines2 = list(lines)
        row2 = json.loads(lines2[2]); row2["result"] = "tampered"
        lines2[2] = json.dumps(row2).encode()
        open(fp, "wb").write(b"\n".join(lines2) + b"\n")
        r = av.verify(fp)
        check("sửa dòng 3 → break ở seq 3",
              any("seq 3" in b for b in r["breaks"]), str(r["breaks"]))

        # xoá 2 dòng cuối (giữ head) → truncated
        open(fp, "wb").write(b"\n".join(lines[:3]) + b"\n")
        r = av.verify(fp)
        check("xoá 2 dòng cuối → truncated",
              not r["breaks"] and r["truncated"], str(r))

        # legacy trước chain: genesis sau legacy có prev=null
        open(fp, "wb").write(
            b'{"audit_id":"old"}\n' + b"\n".join(lines[:3]) + b"\n")
        try:
            os.remove(fp + ".head")
        except OSError:
            pass
        r = av.verify(fp)
        check("legacy + chained báo đúng",
              r["legacy"] == 1 and r["chained"] == 3 and not r["breaks"],
              str(r))

        # genesis giữa chuỗi (prev=null sau dòng chained) → break
        open(fp, "wb").write(b"\n".join(lines[:3] + [lines[0]]) + b"\n")
        r = av.verify(fp)
        check("genesis giữa chuỗi → break",
              any("giữa chuỗi" in b for b in r["breaks"]), str(r["breaks"]))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def static_ps1():
    src = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8-sig").read()
    check("ps1: seq+prev trong Write-ConsentAudit",
          "$row.seq" in src and "$row.prev" in src)
    check("ps1: sha256 bytes-dòng + head file",
          "SHA256" in src and ".head" in src)
    check("ps1: bootstrap đọc tail 1 lần",
          "ConsentLoaded" in src and "Get-Content $ConsentFp -Tail 1" in src)


live_chain()
synthetic()
static_ps1()
print(f"PASS {len(passed)} · FAIL {len(fails)}")
sys.exit(1 if fails else 0)
