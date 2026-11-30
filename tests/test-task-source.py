#!/usr/bin/env python3
"""test-task-source.py — consent-learns ph-06: always-on groundwork.

1. Live (fake brain emit request_permission):
   - prompt source="beacon" + standing rule khớp → standing BỊ SKIP,
     card hỏi thường; audit row mang source="beacon" + grant.
   - prompt mặc định (user) → standing auto-pass y nguyên
     (không regression), audit source="user".
   - kill giữa commit-in-flight (turn-state running + allow row sau ts)
     → restart hiện card "interrupted — có thể đã qua" + err.
   - turn-state "done" → restart sạch, KHÔNG có interrupted.
2. Static: py TASK_SOURCES/TURN_FP/hist_write lọc interrupted;
   ps1 TaskSources + audit params + turn-state + startup card;
   chat.html render interrupted; ext-bridge beacon khai source.

Chạy: python3 tests/test-task-source.py"""
import json, os, socket, subprocess, sys, tempfile, threading, time
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
fail = False

def check(ok, msg):
    global fail
    print(("  ok — " if ok else "FAIL — ") + msg)
    if not ok:
        fail = True

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]; s.close(); return p

# ---------- live ----------
print("== live: task.source + restart semantics ==")
tmp = tempfile.mkdtemp(prefix="tsrc-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
TOKEN = "tsrctok123"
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
ORIGIN = "http://localhost:8080"

def spawn():
    return subprocess.Popen([sys.executable,
                             os.path.join(TOOLS, "chat-bridge.py"),
                             str(PORT), tmp],
                            cwd=tmp, env=env,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)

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
    except urllib.error.URLError:
        return 0, {}

def evs_since(cursor):
    st, p = req("GET", f"/api/poll?since={cursor}", token=TOKEN)
    return (p.get("events") or []), p.get("next", cursor)

def audit_rows():
    fp = os.path.join(tmp, ".logs", "consents.jsonl")
    if not os.path.exists(fp):
        return []
    return [json.loads(l) for l in open(fp, encoding="utf-8")
            if l.strip()]

def prompt_bg(body):
    t = threading.Thread(target=lambda: req(
        "POST", "/api/prompt", body, TOKEN, ORIGIN), daemon=True)
    t.start()
    return t

def wait_done(cur, need_user=True):
    """Poll tới done của LƯỢT này — done dư của lượt trước có thể nằm
    CÙNG batch trước user_msg: chỉ tính done xuất hiện SAU vị trí
    user_msg của lượt này trong stream tích lũy."""
    evs = []
    for _ in range(60):
        e2, cur = evs_since(cur)
        evs += e2
        ui = (max((i for i, e in enumerate(evs)
                   if e.get("t") == "user_msg"), default=-1)
              if need_user else 0)
        if ui >= 0 and any(e.get("t") == "done" for e in evs[ui + 1:]):
            break
        time.sleep(0.3)
    return evs, cur

PERM_A = {"toolCall": {"kind": "send-message",
                       "title": "Gửi tin Zalo: chào A",
                       "rawInput": {"host": "zalo.vn", "cmd": "send A"}},
          "options": [{"optionId": "allow_once", "kind": "allow_once",
                       "name": "Cho phép"},
                      {"optionId": "deny", "kind": "reject_once",
                       "name": "Từ chối"}]}

proc = spawn()
try:
    for _ in range(40):
        st, _ = req("GET", "/api/health")
        if st == 200:
            break
        time.sleep(0.25)
    time.sleep(0.6)
    _, cur = evs_since(0)
    fp_spec = os.path.join(tmp, "workspace", "fake-perm.json")
    json.dump(dict(PERM_A), open(fp_spec, "w"))

    # Lượt A — user: card + remember → rule standing ghi
    t = prompt_bg({"text": "việc 1"})
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt A: card perm hiện")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "allow_once", "remember": True}, TOKEN, ORIGIN)
    t.join(8)
    _, cur = wait_done(cur)
    sfp = os.path.join(tmp, "workspace", "standing.json")
    check(os.path.exists(sfp) and len(json.load(open(sfp))) == 1,
          "rule standing ghi sau lượt A")

    # Lượt B — source=beacon + grant → standing BỊ SKIP → card lại hiện
    t = prompt_bg({"text": "việc 2", "source": "beacon",
                   "grant": {"created_by": "lich-sang",
                             "grant_scope": "zalo:send",
                             "expires": 9999999}})
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None,
          "lượt B: source=beacon → standing bị skip, card hiện")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "allow_once"}, TOKEN, ORIGIN)
    t.join(8)
    _, cur = wait_done(cur)
    rows = audit_rows()
    rb = next((r for r in reversed(rows)
               if r.get("who") == "button"), None)
    check(rb is not None and rb.get("source") == "beacon",
          f"audit row mang source=beacon ({rb and rb.get('source')})")
    check(rb is not None and isinstance(rb.get("grant"), dict)
          and rb["grant"].get("created_by") == "lich-sang"
          and rb["grant"].get("grant_scope") == "zalo:send",
          f"audit row mang grant ({rb and rb.get('grant')})")

    # Lượt C — user mặc định → standing auto-pass (không regression)
    t = prompt_bg({"text": "việc 3"})
    t.join(8)
    evs, cur = wait_done(cur)
    autos = [e for e in evs if e.get("t") == "perm:auto"]
    check(autos and "standing:" in str(autos[0].get("pattern")),
          f"lượt C: user → standing auto-pass ({[e.get('t') for e in evs]})")
    ru = next((r for r in reversed(audit_rows())
               if r.get("who") == "standing"), None)
    check(ru is not None and ru.get("source") == "user",
          "audit standing source=user")
    # source rác → coi như user (không forward giá trị lạ)
    t = prompt_bg({"text": "việc 4", "source": "teleport"})
    t.join(8)
    evs, cur = wait_done(cur)
    check(any(e.get("t") == "perm:auto" for e in evs),
          "source lạ 'teleport' → về user → auto-pass")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

# ---------- restart: commit-in-flight → interrupted ----------
print("== live: restart semantics ==")
turn_fp = os.path.join(tmp, "workspace", ".turn-state.json")
consent_fp = os.path.join(tmp, ".logs", "consents.jsonl")
rows = audit_rows()
last_allow_ts = max(int(r.get("decided") or 0)
                    for r in rows if str(r.get("result", ""))
                    .startswith("allow:"))
# mô phỏng: lượt mở TRƯỚC quyết định duyệt cuối, bridge chết giữa chừng
json.dump({"state": "running", "run_id": 9, "ts": last_allow_ts - 5},
          open(turn_fp, "w"))
proc = spawn()
try:
    for _ in range(40):
        st, _ = req("GET", "/api/health")
        if st == 200:
            break
        time.sleep(0.25)
    st, p = req("GET", "/api/poll?since=0", token=TOKEN)
    ts_ = [e.get("t") for e in p.get("events", [])]
    check("err" in ts_, f"restart dở dang → err ({ts_})")
    intr = [e for e in p.get("events", [])
            if e.get("t") == "interrupted"]
    check(bool(intr) and "iểm tra" in str(intr[0].get("msg", "")),
          f"commit-in-flight → card interrupted ({intr})")
    check(intr and intr[0].get("source") in
          ("user", "beacon", "schedule", "watch", "suggestion"),
          "interrupted khai source")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

# turn-state done → restart sạch: KHÔNG interrupted (history cũng done)
json.dump({"state": "done", "ts": int(time.time())},
          open(turn_fp, "w"))
proc = spawn()
try:
    for _ in range(40):
        st, _ = req("GET", "/api/health")
        if st == 200:
            break
        time.sleep(0.25)
    st, p = req("GET", "/api/poll?since=0", token=TOKEN)
    ts_ = [e.get("t") for e in p.get("events", [])]
    check("interrupted" not in ts_, f"done → sạch, không interrupted ({ts_})")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

# ---------- static ----------
print("== static: schema + parity ==")
py = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
check('TASK_SOURCES = {"user", "schedule", "watch", "suggestion",'
      ' "beacon"}' in py, "py enum TASK_SOURCES")
check("task_source[0]" in py and "task_grant[0]" in py
      and "TURN_FP" in py, "py task vars + turn-state file")
check('"interrupted")' in py, "py hist_write lọc interrupted")
check('source=beacon' not in py, "py không hardcode beacon")
check('data.get("source")' in py and 'data.get("grant")' in py,
      "py prompt đọc source/grant")
check('"t": "interrupted"' in py, "py emit card interrupted")

ps = open("tools/chat-bridge.ps1", encoding="utf-8").read()
check('TaskSources = @("user", "schedule", "watch", "suggestion",'
      ' "beacon")' in ps, "ps1 enum TaskSources")
check("$script:TaskSource" in ps and "$script:TaskGrant" in ps
      and "$TurnFp" in ps, "ps1 task vars + turn-state")
check("$source, $grant" in ps or "$grant" in ps.split(
    "function Write-ConsentAudit")[1][:80],
      "ps1 Write-ConsentAudit +source/grant")
check('source = $tsrc' in ps and 'grant = $script:TaskGrant' in ps,
      "ps1 perm rec mang source+grant")
check('t = "interrupted"' in ps, "ps1 emit card interrupted")
check('$tsState.state -eq "running"' in ps, "ps1 startup check running")
check('$body.source' in ps and '$body.grant' in ps,
      "ps1 prompt đọc source/grant")

html = open(os.path.join(ROOT, "web", "chat.html"),
            encoding="utf-8").read()
check("ev.t === 'interrupted'" in html, "chat.html render interrupted")

eb = open(os.path.join(TOOLS, "ext-bridge.py"), encoding="utf-8").read()
check('ev.setdefault("source", "beacon")' in eb,
      "ext-bridge beacon khai source")

print("\n" + ("FAIL" if fail else "ALL PASS"))
sys.exit(1 if fail else 0)
