#!/usr/bin/env python3
"""test-consent-flow.py — GATE của consent-harden ph-06.

1. Live: dựng chat-bridge THẬT (não giả, TROLY_PERM_TTL=3 để test TTL):
   - typed-yes: "ok" trong chat → nudge, KHÔNG duyệt; "đồng ý" → duyệt
     card gate nội bộ + audit row typed-yes.
   - typed-yes KHÔNG có Origin trình duyệt → không được duyệt (agent có
     token vẫn không tự gõ "đồng ý" qua /api/prompt).
   - card hết TTL → perm_expired + audit "expired", respond → 404.
   - respond deny → audit "button"/"deny".
2. Static: ps1 parity (Write-ConsentAudit, sweep tick, typed-yes +
   Origin guard); chat.html render perm_expired + countdown; perm_expired
   không ghi history file (transient).

Chạy: python3 tests/test-consent-flow.py"""
import json, os, re, socket, subprocess, sys, tempfile, time
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
fail = False

def check(ok, msg):
    global fail
    if ok:
        print(f"  ok — {msg}")
    else:
        print(f"FAIL — {msg}")
        fail = True

def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p

PORT = free_port()
tmp = tempfile.mkdtemp(prefix="cf-test-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
json.dump({"id": "none", "cmd": "__no_such_brain__", "args": []},
          open(os.path.join(tmp, "brain.json"), "w"))
TOKEN = "cftesttoken123"
open(os.path.join(tmp, ".devin", "bridge.token"), "w").write(TOKEN)
env = dict(os.environ)
env["TROLY_NO_NATIVE_GATE"] = "1"   # tắt dialog macOS trong test
env["TROLY_PERM_TTL"] = "3"         # card 3s → test sweep được
proc = subprocess.Popen([sys.executable,
                         os.path.join(TOOLS, "chat-bridge.py"),
                         str(PORT), tmp],
                        cwd=tmp, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True)

ORIGIN = "http://localhost:8080"
def req(method, path, body=None, token=None, origin=None, raw=False):
    url = f"http://127.0.0.1:{PORT}{path}"
    r = urllib.request.Request(url, method=method)
    if body is not None:
        r.data = json.dumps(body).encode()
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("X-Bridge-Token", token)
    if origin:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            return resp.status, (resp.read() if raw else
                                 json.loads(resp.read().decode()))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}

def audit_rows():
    fp = os.path.join(tmp, ".logs", "consents.jsonl")
    if not os.path.exists(fp):
        return []
    return [json.loads(l) for l in open(fp, encoding="utf-8")
            if l.strip()]

def poll_evs(after=0):
    st, poll = req("GET", f"/api/poll?after={after}", token=TOKEN)
    return poll.get("events") or []

def poll_types(after=0):
    return [e.get("t") for e in poll_evs(after)]

try:
    for _ in range(50):
        try:
            st, _ = req("GET", "/api/health")
            if st == 200:
                break
        except Exception:
            pass
        time.sleep(0.2)
    else:
        check(False, "bridge test không lên được")
        raise SystemExit(1)

    print("== live: typed-yes ==")
    # card gate nội bộ — remove-connection với id giả (apply vô hại)
    st, r = req("POST", "/api/remove-connection", {"id": "app-1"},
                TOKEN, ORIGIN)
    check(st == 202 and str(r.get("pending", "")).startswith("local-"),
          f"gate tạo card local ({st} {r.get('pending')})")
    rid1 = r["pending"]
    # "ok" là chữ mơ hồ → nudge, KHÔNG duyệt (card còn sống)
    st, _ = req("POST", "/api/prompt", {"text": "ok"}, TOKEN, ORIGIN)
    check(st == 200, "gõ 'ok' → 200 (nuốt + nudge)")
    tys = poll_types()
    check("warn" in tys, f"'ok' bị nudge ({tys})")
    check("perm_done" not in tys, "'ok' KHÔNG duyệt card")
    st, _ = req("POST", "/api/respond",
                {"id": rid1, "optionId": "__cancel__"}, TOKEN, ORIGIN)
    check(st == 200, "card còn sống sau 'ok' → respond cancel 200")
    rows = audit_rows()
    check(any(r.get("who") == "button" and r.get("result") == "deny"
              for r in rows), f"audit: button/deny ({rows})")

    # "đồng ý" CÓ Origin → resolve ngay (không cần não)
    st, r = req("POST", "/api/remove-connection", {"id": "app-2"},
                TOKEN, ORIGIN)
    rid2 = r["pending"]
    st2, _ = req("POST", "/api/prompt", {"text": "đồng ý"}, TOKEN, ORIGIN)
    check(st2 == 200, "typed-yes có Origin → 200")
    rows = audit_rows()
    check(any(r.get("who") == "typed-yes" and r.get("result") == "allow:ok"
              and r.get("audit_id") == rid2
              for r in rows), f"audit: typed-yes/allow:ok ({rows})")
    st, _ = req("POST", "/api/respond",
                {"id": rid2, "optionId": "__cancel__"}, TOKEN, ORIGIN)
    check(st == 404, "typed-yes đã resolve — respond sau → 404")

    # "đồng ý" KHÔNG Origin → không được duyệt (agent tự gõ lách Origin).
    # Đường prompt thường chạy spawn_brain chậm — card có thể hết TTL trước
    # khi respond lại được, nên verify qua audit/event (deterministic):
    # KHÔNG được có row typed-yes cho rid3, stream không có perm_done rid3.
    st, r = req("POST", "/api/remove-connection", {"id": "app-2b"},
                TOKEN, ORIGIN)
    rid3 = r["pending"]
    st, _ = req("POST", "/api/prompt", {"text": "đồng ý"}, TOKEN)  # no Origin
    time.sleep(0.5)
    rows = audit_rows()
    check(not any(r.get("audit_id") == rid3 and r.get("who") == "typed-yes"
                  for r in rows),
          "typed-yes không Origin KHÔNG duyệt (không row audit)")
    evs = poll_evs()
    check(not any(e.get("t") == "perm_done" and str(e.get("id")) == rid3
                  for e in evs),
          "không perm_done cho rid3 từ đường no-Origin")

    print("== live: TTL expired ==")
    st, r = req("POST", "/api/remove-connection", {"id": "app-3"},
                TOKEN, ORIGIN)
    rid3 = r["pending"]   # tái dùng tên biến — card mới
    dead = False
    for _ in range(30):
        time.sleep(0.5)
        if "perm_expired" in poll_types():
            dead = True
            break
    check(dead, "card quá TTL → perm_expired event")
    st, _ = req("POST", "/api/respond",
                {"id": rid3, "optionId": "ok"}, TOKEN, ORIGIN)
    check(st == 404, "card hết hạn → respond 404")
    rows = audit_rows()
    check(any(r.get("who") == "expired" and r.get("result") == "expired"
              for r in rows), f"audit: expired ({rows})")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

# ============ phần 2: static — parity + UI ============

print("== static: parity + UI ==")
cb = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
cbps = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8-sig").read()
ch = open(os.path.join(ROOT, "web", "chat.html"), encoding="utf-8").read()

check("_perm_sweeper" in cb and "_perm_sweeper, daemon=True" in cb,
      ".py: sweeper thread chạy")
check('broadcast({"t": "perm_expired"' in cb, ".py: bắn perm_expired")
check('("perm", "perm_done", "perm_expired")' in cb,
      ".py: perm_expired không ghi history (transient)")
check(cb.count("_audit_consent(") >= 6, ".py: audit mọi đường quyết định")
check("is_local_origin" in cb.split("def _h_prompt")[1][:3500],
      ".py: typed-yes đòi Origin trình duyệt")
check('ev_perm = {"t": "perm"' in cb and '"exp"' in cb, ".py: card kèm exp")

check("Write-ConsentAudit" in cbps, ".ps1: audit helper")
check('t = "perm_expired"' in cbps, ".ps1: sweep bắn perm_expired")
check("ConvertTo-YesFold" in cbps, ".ps1: typed-yes fold")
check("Test-LocalOrigin" in cbps.split('"/api/prompt"')[1][:4000],
      ".ps1: typed-yes đòi Origin trình duyệt")
check("exp = $ts + $PermTtl" in cbps and "exp = $permTs + $PermTtl" in cbps,
      ".ps1: card kèm exp")

check("perm_expired" in ch, "chat.html render perm_expired")
check("dataset.exp" in ch and "perm-ttl" in ch, "chat.html countdown TTL")

# watch-sau-commit trong 4 skill commit (dang-bai/zalo-oa/seo-meta/trang-moi)
for sk in ("dang-bai", "zalo-oa", "seo-meta", "trang-moi"):
    s = open(os.path.join(ROOT, ".devin", "skills", sk, "SKILL.md"),
             encoding="utf-8").read()
    check("Canh sau commit" in s, f"skill {sk}: bước canh sau commit")

print()
if fail:
    print("test-consent-flow: FAIL")
    sys.exit(1)
print("test-consent-flow: PASS")
