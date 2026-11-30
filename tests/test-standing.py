#!/usr/bin/env python3
"""test-standing.py — GATE của consent-learns ph-02: standing approvals
("lần sau đừng hỏi chuyện này").

1. Live: fake brain emit session/request_permission theo spec trong
   workspace/fake-perm.json (test ghi lại giữa các lượt):
   - respond remember:true → standing.json có rule kèm bind + cap.
   - lượt 2 request Y HỆT → auto-pass: event perm:auto "standing:<site>",
     audit who=standing, KHÔNG có card perm.
   - rawInput đổi (trang/nội dung khác) → hỏi lại (card perm).
   - cap thấp hơn money-line trong title → hỏi lại.
   - toolCall.source != "user" → standing bị skip (hỏi lại).
   - POST /api/standing xoá rule → hỏi lại.
   - GET /api/standing trả list rule cho portal.
2. Unit: _money_lines, _standing_match (site/action/hash/cap).
3. Static: precedence org → standing → allowlist; ps1 parity.

Chạy: python3 tests/test-standing.py"""
import importlib.util, json, os, re, socket, subprocess, sys
import tempfile, threading, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
fail = False

def check(ok, msg):
    global fail
    print(("  ok — " if ok else "FAIL — ") + msg)
    if not ok:
        fail = True

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]; s.close(); return p

# ---------- unit: _money_lines + _standing_match ----------
print("== unit: helpers ==")
spec = importlib.util.spec_from_file_location(
    "cb", os.path.join(TOOLS, "chat-bridge.py"))
cb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb)

check(cb._money_lines("Chuyển 800k cho A") == [800_000.0],
      "money 800k → 800000đ")
check(cb._money_lines("trả 2 triệu tiền hàng") == [2_000_000.0],
      "money 2 triệu → 2000000đ")
check(cb._money_lines("Chuyển 800.000 cho A") == [800_000.0],
      "money 800.000 (dấu chấm ngăn cách nghìn) → 800000đ")
check(cb._money_lines("trả 1,5 triệu") == [1_500_000.0],
      "money 1,5 triệu → 1500000đ")
check(cb._money_lines("gửi tin chào") == [], "không có tiền → []")

utmp = tempfile.mkdtemp(prefix="st-unit-")
cb.STANDING_FP = os.path.join(utmp, "standing.json")
cb.save_json(cb.STANDING_FP, [])
bind = {"host": "zalo.vn", "target": "Gửi tin Zalo: chào A",
        "value_hash": "abc123"}
cb.save_json(cb.STANDING_FP, [
    {"site": "zalo.vn", "action": "send-message", "cap": None,
     "note": "x", "bind": bind, "created": 1, "use_count": 0}])
r, rules = cb._standing_match(bind, "send-message")
check(r is not None, "match đủ site+action+hash")
check(cb._standing_match(bind, "khac")[0] is None, "action khác → miss")
check(cb._standing_match({**bind, "host": "mail.com"},
                         "send-message")[0] is None, "site khác → miss")
check(cb._standing_match({**bind, "value_hash": "zzz"},
                         "send-message")[0] is None, "hash khác → miss")
check(cb._standing_match(None, "send-message")[0] is None,
      "bind None → miss")
# cap: money-line trong target > cap → miss (cap đơn vị ĐỒNG)
cb.save_json(cb.STANDING_FP, [
    {"site": "bank.vn", "action": "pay", "cap": 500_000,
     "note": "x", "bind": {"host": "bank.vn", "target": "x",
                           "value_hash": "h1"},
     "created": 1, "use_count": 0}])
r, _ = cb._standing_match({"host": "bank.vn", "target": "Chuyển 300k",
                           "value_hash": "h1"}, "pay")
check(r is not None, "money 300k ≤ cap 500k → match")
r, _ = cb._standing_match({"host": "bank.vn", "target": "Chuyển 800k",
                           "value_hash": "h1"}, "pay")
check(r is None, "money 800k > cap 500k → miss")
r, _ = cb._standing_match({"host": "bank.vn", "target": "Chuyển 800.000",
                           "value_hash": "h1"}, "pay")
check(r is None, "money 800.000 > cap 500k → miss (format lẫn)")
# có cap mà target không rút được money → miss (không verify được)
r, _ = cb._standing_match({"host": "bank.vn", "target": "chuyển tiền",
                           "value_hash": "h1"}, "pay")
check(r is None, "cap mà không có money-line → miss")
# _standing_add: rule ghi cap derive từ title + bỏ rule không hash
cb.save_json(cb.STANDING_FP, [])
cb._standing_add({"kind": "pay", "title": "Chuyển 800k cho A",
                  "bind": {"host": "bank.vn", "target": "t",
                           "value_hash": "h9"}})
rules = json.load(open(cb.STANDING_FP))
check(len(rules) == 1 and rules[0]["cap"] == 800_000.0
      and rules[0]["site"] == "bank.vn" and rules[0]["action"] == "pay",
      f"standing_add ghi cap=800000 + bind ({rules})")
cb._standing_add({"kind": "x", "title": "y",
                  "bind": {"host": "", "value_hash": ""}})
check(len(json.load(open(cb.STANDING_FP))) == 1,
      "bind không hash → không ghi rule")

# ---------- static: precedence + ps1 parity ----------
src = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
check(src.index("srule, srules = _standing_match") < src.index("else _allow_match"),
      "standing sau org, trước allowlist")
check("not org_hit and tsrc" in src, "org_hit + source gate standing")
check('or "user")' in src and 'tsrc == "user"' in src,
      "source != user → skip standing")
check('"standing"' in src and "perm:auto" in src and "standing:" in src,
      "audit via=standing + event perm:auto")
check('data.get("remember")' in src and "_standing_add(rec)" in src,
      "remember → _standing_add")

ps = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8").read()
for fn in ("Get-StandingRules", "Save-StandingRules", "Get-MoneyLines",
           "Test-StandingMatch", "Add-StandingRule"):
    check(f"function {fn}" in ps, f"ps1 {fn}")
check("Test-StandingMatch $srules $sbind" in ps, "ps1 gate standing")
check("-not $orgHit" in ps and
      ps.index("Test-StandingMatch") < ps.index("$alMatched"),
      "ps1 standing sau org trước allowlist")
check("$body.remember" in ps and "Add-StandingRule $rec" in ps,
      "ps1 remember → add")
check('"/api/standing"' in ps, "ps1 endpoint /api/standing")

html = open(os.path.join(ROOT, "web", "chat.html"),
            encoding="utf-8").read()
check("perm-remember" in html and "permDontAsk" in html
      and "remember:" in html, "UI checkbox remember")

# ---------- live: fake brain emit request_permission ----------
print("== live: full loop ==")
tmp = tempfile.mkdtemp(prefix="st-live-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
TOKEN = "standingtok123"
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

def audit_rows():
    fp = os.path.join(tmp, ".logs", "consents.jsonl")
    if not os.path.exists(fp):
        return []
    return [json.loads(l) for l in open(fp, encoding="utf-8") if l.strip()]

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
    time.sleep(0.5)   # chờ handshake brain (initialize + session/new)
    _, cur = evs_since(0)

    # Lượt 1 — card hiện, tick remember + duyệt → rule ghi
    set_perm(dict(PERM_A))
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 1: card perm hiện")
    if card:
        st, r = req("POST", "/api/respond",
                    {"id": card["id"], "optionId": "allow_once",
                     "remember": True}, TOKEN, ORIGIN)
        check(st == 200, f"lượt 1: respond remember → {st}")
    t.join(8)
    sfp = os.path.join(tmp, "workspace", "standing.json")
    rules = json.load(open(sfp)) if os.path.exists(sfp) else []
    check(len(rules) == 1 and rules[0]["site"] == "zalo.vn"
          and rules[0]["action"] == "send-message"
          and rules[0].get("bind", {}).get("value_hash"),
          f"rule standing đã ghi ({rules})")

    # Lượt 2 — request Y HỆT → auto-pass, audit standing.
    # /api/prompt trả sớm (async) — request_permission của não đến sau,
    # nên poll tích lũy chờ event của cả lượt này.
    t = prompt_bg()
    t.join(8)
    evs = []
    for _ in range(40):
        e2, cur = evs_since(cur)
        evs += e2
        # done dư của lượt trước có thể nằm CÙNG batch trước user_msg —
        # chỉ tính done xuất hiện SAU user_msg của lượt này
        ui = max((i for i, e in enumerate(evs)
                  if e.get("t") == "user_msg"), default=-1)
        if ui >= 0 and any(e.get("t") == "done" for e in evs[ui + 1:]):
            break       # perm:auto luôn được phát trước done của lượt
        time.sleep(0.3)
    ts = [e.get("t") for e in evs]
    check("perm" not in ts, f"lượt 2: KHÔNG card ({ts})")
    autos = [e for e in evs if e.get("t") == "perm:auto"]
    check(autos and "standing:" in str(autos[0].get("pattern")),
          f"lượt 2: perm:auto standing ({autos})")
    rows = [r for r in audit_rows() if r.get("who") == "standing"]
    check(bool(rows) and rows[-1].get("result", "").startswith("allow:"),
          f"lượt 2: audit via=standing ({rows[-1:]})")
    rules = json.load(open(sfp))
    check(rules[0].get("use_count") == 1,
          f"use_count tăng ({rules[0].get('use_count')})")

    # Lượt 3 — rawInput đổi (trang/nội dung khác) → hỏi lại
    spec_b = json.loads(json.dumps(PERM_A))
    spec_b["toolCall"]["rawInput"]["cmd"] = "send B nội dung khác"
    spec_b["rid"] = "perm-req-2"
    set_perm(spec_b)
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 3: nội dung khác → hỏi lại")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)

    # Lượt 4 — cap thấp hơn money-line trong title → hỏi lại
    rules = json.load(open(sfp))
    rules[0]["cap"] = 100   # title không có money → cũng miss, đổi title
    json.dump(rules, open(sfp, "w"))
    spec_c = json.loads(json.dumps(PERM_A))
    spec_c["toolCall"]["title"] = "Chuyển 800k cho A"
    spec_c["toolCall"]["rawInput"] = {"host": "zalo.vn", "cmd": "send A"}
    spec_c["rid"] = "perm-req-3"
    # chỉnh rule cho khớp hash của spec_c: tick lại rồi hạ cap
    set_perm(spec_c)
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 4a: việc mới (800k) → card")
    if card:
        st, _ = req("POST", "/api/respond", {"id": card["id"],
            "optionId": "allow_once", "remember": True}, TOKEN, ORIGIN)
        check(st == 200, f"lượt 4a: respond → {st}")
    t.join(8)
    rules = json.load(open(sfp))
    r800 = [r for r in rules if r.get("cap") == 800_000.0]
    check(bool(r800), f"rule 800k có cap=800000 ({rules})")
    for r in rules:
        if r.get("cap") == 800_000.0:
            r["cap"] = 500_000
    json.dump(rules, open(sfp, "w"))
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 4b: 800k > cap 500 → hỏi lại")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)

    # Lượt 5 — task.source != user → standing bị skip
    spec_d = json.loads(json.dumps(PERM_A))
    spec_d["toolCall"]["source"] = "schedule"
    spec_d["rid"] = "perm-req-4"
    set_perm(spec_d)
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 5: source=schedule → hỏi lại")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)

    # GET /api/standing — portal đọc list
    st, r = req("GET", "/api/standing", token=TOKEN)
    check(st == 200 and len(r.get("rules") or []) == 2,
          f"GET standing → {len(r.get('rules') or [])} rule")

    # Xoá rule (spec A) → prompt lại → hỏi lại
    idx = next(i for i, x in enumerate(r["rules"])
               if x.get("action") == "send-message")
    st, r2 = req("POST", "/api/standing", {"index": idx}, TOKEN, ORIGIN)
    check(st == 200 and r2.get("ok"), f"xoá rule index {idx} → {st}")
    set_perm(dict(PERM_A, rid="perm-req-5"))
    t = prompt_bg()
    card = None
    for _ in range(60):
        evs, cur = evs_since(cur)
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            break
        time.sleep(0.2)
    check(card is not None, "lượt 6: xoá rule → hỏi lại")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)
    st, r3 = req("POST", "/api/standing", {"site": "none", "action": "x"},
                 TOKEN, ORIGIN)
    check(st == 404, f"xoá rule không có → 404 ({st})")
finally:
    proc.terminate()
    try:
        proc.wait(5)
    except Exception:
        proc.kill()

print("\n" + ("FAIL" if fail else "PASS — standing approvals"))
sys.exit(1 if fail else 0)
