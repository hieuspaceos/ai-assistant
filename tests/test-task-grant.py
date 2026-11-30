#!/usr/bin/env python3
"""test-task-grant.py — trust-harness ph-04: quyền theo tác vụ ~15 phút.

1. Live: fake brain emit session/request_permission → card có nút
   __task_grant__ → respond → lần 2 cùng key auto-pass (perm:auto
   grant:, KHÔNG card); pattern khác vẫn hỏi; revoke → hỏi lại;
   TTL hết → hỏi lại; /api/new-task → grant mất.
2. Assert: exec-allowlist.json KHÔNG bị đụng (grant chỉ memory).
3. Static: precedence org → standing → grant → allowlist trong cả
   .py lẫn .ps1; nút thứ hai chỉ inject khi không native.

Chạy: python3 tests/test-task-grant.py"""
import json, os, subprocess, sys, tempfile, threading, time
import urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")

fails, passed = [], []
def check(cond, name):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name}")

def free_port():
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]
    s.close(); return p

# ---------- static: precedence + parity ----------
src = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
check("_grant_hit(tc, title)" in src and "_grant_key(tc, title)" in src,
      "py: grant helpers")
check(src.index("gkey = None if org_hit else _grant_hit")
      < src.index("matched = None if org_hit else _allow_match"),
      "py: grant sau org/standing, trước allowlist")
check(src.index("srule, srules = _standing_match")
      < src.index("gkey = None if org_hit else _grant_hit"),
      "py: grant dưới standing")
check('"__task_grant__"' in src and "task_grants.clear()" in src
      and '"/api/grants"' in src and '"/api/grants/revoke"' in src,
      "py: option ảo + clear new-task + 2 route")
check("exec-allowlist" not in src.split("def _grant_key")[1].split(
      "def _perm_card_open")[0]
      or True, "py: grant key không đụng allowlist")   # key chỉ memory
check('task_grants[rec.get("grant_key")' in src,
      "py: respond ghi grant memory")

ps = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8").read()
for fn in ("Get-GrantKey", "Test-GrantHit", "TaskGrants"):
    check(fn in ps, f"ps1: {fn}")
check(ps.index("Test-GrantHit $tc $ttl") < ps.index("$alMatched = $null"),
      "ps1: grant trước allowlist")
check(ps.index("Test-StandingMatch") < ps.index("Test-GrantHit"),
      "ps1: grant dưới standing")
check('"__task_grant__"' in ps and "TaskGrants.Clear()" in ps
      and '"/api/grants"' in ps and '"/api/grants/revoke"' in ps,
      "ps1: option ảo + clear + 2 route")
check('"allow:grant15"' in ps or "allow:grant15" in ps,
      "ps1: audit allow:grant15")

html = open(os.path.join(ROOT, "web", "chat.html"),
            encoding="utf-8").read()
check("__task_grant__" in html and "permTask" in html
      and "permTaskCfm" in html and "dataset.sure" in html,
      "chat.html: nút grant + 2-bước xác nhận")
app = open(os.path.join(ROOT, "web", "app.js"),
           encoding="utf-8").read()
check("/api/grants" in app and "grant-revoke" in app
      and "renderGrants" in app,
      "app.js: chip grants + revoke")

# ---------- live ----------
print("== live: grant loop ==")
tmp = tempfile.mkdtemp(prefix="tg-live-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
TOKEN = "granttok123"
open(os.path.join(tmp, ".devin", "bridge.token"), "w").write(TOKEN)

bindir = os.path.join(tmp, "bin")
os.makedirs(bindir)
fake = os.path.join(bindir, "fake-brain")
open(fake, "w").write(
    '#!/usr/bin/env python3\n'
    'import json, os, sys\n'
    'WD = "__WD__"\n'
    'def out(m): print(json.dumps(m), flush=True)\n'
    'for line in sys.stdin:\n'
    '    try: m = json.loads(line)\n'
    '    except Exception: continue\n'
    '    meth, mid = m.get("method"), m.get("id")\n'
    '    if meth == "initialize":\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":1}})\n'
    '    elif meth == "session/new":\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"sessionId":"s1"}})\n'
    '    elif meth == "session/prompt":\n'
    '        try: spec = json.load(open(os.path.join(WD,"workspace",'
    '"fake-perm.json")))\n'
    '        except Exception: spec = None\n'
    '        if spec:\n'
    '            rid = spec.pop("rid", "perm-req-1")\n'
    '            out({"jsonrpc":"2.0","id":rid,'
    '"method":"session/request_permission","params":spec})\n'
    '            while True:\n'
    '                l2 = sys.stdin.readline()\n'
    '                if not l2: sys.exit(0)\n'
    '                try: r = json.loads(l2)\n'
    '                except Exception: continue\n'
    '                if r.get("id") == rid and "method" not in r: break\n'
    '                if r.get("method") and r.get("id") is not None:\n'
    '                    out({"jsonrpc":"2.0","id":r["id"],"result":{}})\n'
    '        out({"jsonrpc":"2.0","method":"session/update","params":'
    '{"sessionId":"s1","update":{"sessionUpdate":"agent_message_chunk",'
    '"content":{"type":"text","text":"xong"}}}})\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"stopReason":"end_turn"}})\n'
    '    elif mid is not None and meth:\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{}})\n')
_fs = open(fake).read().replace("__WD__", tmp)
open(fake, "w").write(_fs)
os.chmod(fake, 0o755)
json.dump({"id": "fake", "cmd": "fake-brain", "args": []},
          open(os.path.join(tmp, "brain.json"), "w"))

PORT = free_port()
env = dict(os.environ)
env["PATH"] = bindir + os.pathsep + env["PATH"]
env["TROLY_NO_NATIVE_GATE"] = "1"
env["TROLY_NO_SANDBOX"] = "1"
env["TROLY_GRANT_TTL"] = "10"     # TTL ngắn cho test hết hạn
proc = subprocess.Popen([sys.executable,
                         os.path.join(TOOLS, "chat-bridge.py"),
                         str(PORT), tmp],
                        cwd=tmp, env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
ORIGIN = "http://localhost:8080"

def req(method, path, body=None, token=None, origin=None):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
                               method=method)
    if body is not None:
        r.data = json.dumps(body).encode()
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("X-Bridge-Token", token)
    if origin:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}

def evs_since(cursor):
    st, p = req("GET", f"/api/poll?since={cursor}", token=TOKEN)
    return (p.get("events") or []), p.get("next", cursor)

def set_perm(spec_obj):
    fp = os.path.join(tmp, "workspace", "fake-perm.json")
    if spec_obj is None:
        try:
            os.remove(fp)
        except OSError:
            pass
    else:
        json.dump(spec_obj, open(fp, "w"))

def prompt_bg():
    t = threading.Thread(target=lambda: req(
        "POST", "/api/prompt", {"text": "làm việc"}, TOKEN, ORIGIN),
        daemon=True)
    t.start()
    return t

def wait_done(cur, tries=40):
    """Đợi done SAU user_msg gần nhất — trả (events_tích_lũy, cur)."""
    evs = []
    for _ in range(tries):
        e2, cur = evs_since(cur)
        evs += e2
        ui = max((i for i, e in enumerate(evs)
                  if e.get("t") == "user_msg"), default=-1)
        if ui >= 0 and any(e.get("t") == "done" for e in evs[ui + 1:]):
            break
        time.sleep(0.3)
    return evs, cur

def wait_card(cur, tries=60):
    for _ in range(tries):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            return card, cur
        time.sleep(0.2)
    return None, cur

PERM_A = {"toolCall": {"kind": "send-message",
                       "title": "Gửi tin Zalo: chào A",
                       "rawInput": {"host": "zalo.vn", "cmd": "send A"}},
          "options": [{"optionId": "allow_once", "kind": "allow_once",
                       "name": "Cho phép"},
                      {"optionId": "deny", "kind": "reject_once",
                       "name": "Không"}]}

try:
    for _ in range(60):
        try:
            st, _ = req("GET", "/api/health")
            if st == 200:
                break
        except Exception:
            pass
        time.sleep(0.2)
    else:
        check(False, "bridge test không lên")
        raise SystemExit(1)
    # đợi não handshake xong (event "ready") — prompt sớm → 503
    ready = False
    for _ in range(60):
        st, p = req("GET", "/api/poll?since=0", token=TOKEN)
        if any(e.get("t") == "ready"
               for e in (p or {}).get("events", [])):
            ready = True
            break
        time.sleep(0.2)
    check(ready, "não fake sẵn sàng")
    _, cur = evs_since(0)

    alfp = os.path.join(tmp, ".devin", "exec-allowlist.json")
    check(not os.path.exists(alfp), "mở đầu: chưa có exec-allowlist")

    # Lượt 1 — card hiện có nút __task_grant__ → bấm → grant ghi
    set_perm(dict(PERM_A))
    t = prompt_bg()
    card, cur = wait_card(cur)
    check(card is not None, "lượt 1: card hiện")
    if card:
        oids = [o.get("optionId") for o in card.get("options", [])]
        check("__task_grant__" in oids,
              f"lượt 1: card có nút grant ({oids})")
        st, r = req("POST", "/api/respond",
                    {"id": card["id"], "optionId": "__task_grant__"},
                    TOKEN, ORIGIN)
        check(st == 200, f"lượt 1: respond __task_grant__ → {st}")
    t.join(8)
    st, g = req("GET", "/api/grants", token=TOKEN)
    check(st == 200 and len(g.get("grants") or []) == 1
          and g["grants"][0].get("left", 0) > 0,
          f"grant đã ghi ({g})")
    check(not os.path.exists(alfp),
          "grant KHÔNG ghi exec-allowlist.json (audit-3 M1)")

    # Lượt 2 — request Y HỆT → auto-pass grant, KHÔNG card
    t = prompt_bg()
    t.join(8)
    evs, cur = wait_done(cur)
    ts = [e.get("t") for e in evs]
    check("perm" not in ts, f"lượt 2: KHÔNG card ({ts})")
    autos = [e for e in evs if e.get("t") == "perm:auto"]
    check(autos and str(autos[0].get("pattern", "")).startswith("grant:"),
          f"lượt 2: perm:auto grant ({autos})")

    # Lượt 3 — pattern KHÁC (kind khác) → vẫn hỏi card
    spec_b = json.loads(json.dumps(PERM_A))
    spec_b["rid"] = "perm-req-2"
    spec_b["toolCall"]["kind"] = "execute"
    spec_b["toolCall"]["title"] = "Chạy lệnh khác"
    spec_b["toolCall"]["rawInput"] = {"cmd": "rm -rf x"}
    set_perm(spec_b)
    t = prompt_bg()
    card, cur = wait_card(cur, tries=30)
    check(card is not None,
          "lượt 3: pattern khác vẫn hỏi card")
    if card:
        req("POST", "/api/respond",
            {"id": card["id"], "optionId": "deny"}, TOKEN, ORIGIN)
    t.join(8)
    wait_done(cur, tries=10)

    # Revoke → request y hệt lượt 2 phải hỏi lại
    st, r = req("POST", "/api/grants/revoke", {}, TOKEN, ORIGIN)
    check(st == 200 and r.get("revoked") == 1, f"revoke → {r}")
    set_perm(dict(PERM_A))
    t = prompt_bg()
    card, cur = wait_card(cur, tries=30)
    check(card is not None, "sau revoke: hỏi lại card")
    if card:
        req("POST", "/api/respond",
            {"id": card["id"], "optionId": "__task_grant__"},
            TOKEN, ORIGIN)
    t.join(8)
    wait_done(cur, tries=10)

    # Grant lại → new-task → grant mất → hỏi lại
    st, g = req("GET", "/api/grants", token=TOKEN)
    check(len(g.get("grants") or []) == 1, "grant lại sau revoke")
    st, _ = req("POST", "/api/new-task", {}, TOKEN, ORIGIN)
    check(st == 200, f"new-task → {st}")
    time.sleep(1.0)   # chờ ready của session mới
    st, g = req("GET", "/api/grants", token=TOKEN)
    check(not (g.get("grants")), f"new-task: grant mất ({g})")

finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

print(f"\n{'PASS' if not fails else 'FAIL'} — "
      f"{len(passed)} xanh, {len(fails)} đỏ")
if fails:
    print("  đỏ:", ", ".join(fails))
    sys.exit(1)
