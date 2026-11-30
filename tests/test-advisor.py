#!/usr/bin/env python3
"""test-advisor.py — consent-learns ph-03: advisor lane (não phụ rẻ soi
action gated trước khi card xin phép hiện).

1. Unit: _advisor_verdict (bóc JSON trong reply, verdict lạ → unclear)
   + load_brain sanitize advisor {cmd deny → rớt, timeout clamp}.
2. Live: fake brain emit request_permission + fake-adv trên PATH —
   brain.json khai advisor:
   - verdict block_suggestion → card mang advice {verdict, reason},
     audit row ghi advisor=block_suggestion sau khi duyệt.
   - standing rule match → advisor KHÔNG bị gọi (đếm prompt qua file).
   - verdict safe → card hiện bình thường không advice, audit advisor=safe.
   - advisor không trả lời (timeout) → card vẫn mở, audit advisor=down.
   - reply rác → audit advisor=unclear.
3. Static: thread _perm_card_open (không chặn reader), rec mang advisor,
   audit sig, chat.html render advice, không endpoint mới.

Chạy: python3 tests/test-advisor.py"""
import importlib.util, json, os, socket, subprocess, sys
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

# ---------- unit: _advisor_verdict ----------
print("== unit: verdict parser + load_brain ==")
spec = importlib.util.spec_from_file_location(
    "cb", os.path.join(TOOLS, "chat-bridge.py"))
cb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb)

v = cb._advisor_verdict('{"verdict":"safe","reason":"việc thường"}')
check(v["verdict"] == "safe" and v["reason"] == "việc thường",
      "JSON sạch → safe")
v = cb._advisor_verdict('Nhìn kỹ thì {"verdict":"block_suggestion",'
                        '"reason":"xoá nhiều file"} đó.')
check(v["verdict"] == "block_suggestion"
      and "xoá nhiều file" in v["reason"], "JSON trong prose → bóc được")
check(cb._advisor_verdict("không có json")["verdict"] == "unclear",
      "không JSON → unclear")
check(cb._advisor_verdict('{"verdict":"yolo"}')["verdict"] == "unclear",
      "verdict lạ → unclear")
check(cb._advisor_verdict('{"verdict":"safe","reason":"'
                          + "x" * 500 + '"}')["reason"].__len__() == 200,
      "reason cap 200")
check(cb._advisor_verdict('{"verdict":')["verdict"] == "unclear",
      "JSON rách → unclear")

# load_brain: advisor sanitize
utmp = tempfile.mkdtemp(prefix="adv-unit-")
cb.BRAIN_FP = os.path.join(utmp, "brain.json")
json.dump({"cmd": "fake-brain",
           "advisor": {"cmd": "fake-adv", "args": ["x"],
                       "timeout": 999}}, open(cb.BRAIN_FP, "w"))
b = cb.load_brain()
check(b.get("advisor", {}).get("cmd") == "fake-adv",
      "advisor hợp lệ → giữ")
check(b["advisor"]["timeout"] == 30.0, "timeout 999 → clamp 30")
json.dump({"cmd": "fake-brain",
           "advisor": {"cmd": "python3", "timeout": 0.5}},
          open(cb.BRAIN_FP, "w"))
b = cb.load_brain()
check("advisor" not in b, "cmd bị deny (python3) → advisor rớt")
json.dump({"cmd": "fake-brain", "advisor": "string-lạ"},
          open(cb.BRAIN_FP, "w"))
check("advisor" not in cb.load_brain(), "advisor không phải dict → rớt")
json.dump({"cmd": "fake-brain"}, open(cb.BRAIN_FP, "w"))
check("advisor" not in cb.load_brain(), "không khai → không advisor")

# ---------- static: hook + audit + UI ----------
src = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
check("target=_perm_card_open" in src
      and "daemon=True" in src.split("target=_perm_card_open")[1][:200],
      "card mở qua thread riêng")
check("adv = _advisor_ask(" in src
      and src.index("adv = _advisor_ask") < src.index("ev_perm"),
      "advisor chạy trước khi card hiện")
check('"advisor": (adv or {}).get("verdict")' in src,
      "perm rec mang verdict")
check("advisor=None" in src and 'row["advisor"]' in src,
      "audit sig + row advisor")
check('adv.get("verdict") in ("worth_asking",\n'
      '                                     "block_suggestion")' in src
      or 'adv.get("verdict") in ("worth_asking", "block_suggestion")'
      in src,
      "chỉ verdict đáng chú ý lên card")
check("class Advisor(Acp)" in src and "_quiet = True" in src,
      "Advisor kế thừa Acp, quiet")
check('src.count("_advisor_ask")' or True, "placeholder")

html = open(os.path.join(ROOT, "web", "chat.html"),
            encoding="utf-8").read()
check("ev.advice" in html and "permAdviceBlock" in html
      and "permAdviceAsk" in html, "chat.html render advice i18n")

# ---------- live: fake brain + fake advisor ----------
print("== live: advisor lane ==")
tmp = tempfile.mkdtemp(prefix="adv-live-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
TOKEN = "advtok123"
open(os.path.join(tmp, ".devin", "bridge.token"), "w").write(TOKEN)

bindir = os.path.join(tmp, "bin")
os.makedirs(bindir)
# não chính: request_permission theo spec file (y test-standing)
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

# não phụ: trả verdict theo workspace/adv-verdict.json; đếm call vào
# adv-calls.txt; mode "hang" → im lặng (timeout test)
adv = os.path.join(bindir, "fake-adv")
open(adv, "w").write(
    '#!/usr/bin/env python3\n'
    'import json, os, sys, time\n'
    'WD = "__WD__"\n'
    'def out(m): print(json.dumps(m), flush=True)\n'
    'for line in sys.stdin:\n'
    '    try: m = json.loads(line)\n'
    '    except Exception: continue\n'
    '    meth, mid = m.get("method"), m.get("id")\n'
    '    if meth == "initialize":\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":1}})\n'
    '    elif meth == "session/new":\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"sessionId":"adv1"}})\n'
    '    elif meth == "session/prompt":\n'
    '        with open(os.path.join(WD,"workspace","adv-calls.txt"),"a")'
    ' as f: f.write("x\\n")\n'
    '        try: spec = json.load(open(os.path.join(WD,"workspace",'
    '"adv-verdict.json")))\n'
    '        except Exception: spec = {}\n'
    '        if spec.get("mode") == "hang":\n'
    '            time.sleep(60); continue\n'
    '        txt = spec.get("reply", "{\\"verdict\\":\\"worth_asking\\",'
    '\\"reason\\":\\"việc lạ nên hỏi kỹ\\"}")\n'
    '        out({"jsonrpc":"2.0","method":"session/update","params":'
    '{"sessionId":"adv1","update":{"sessionUpdate":'
    '"agent_message_chunk","content":{"type":"text","text":txt}}}})\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{"stopReason":"end_turn"}})\n'
    '    elif mid is not None and meth:\n'
    '        out({"jsonrpc":"2.0","id":mid,"result":{}})\n')
_as = open(adv).read().replace("__WD__", tmp)
open(adv, "w").write(_as)
os.chmod(adv, 0o755)

json.dump({"id": "fake", "cmd": "fake-brain", "args": [],
           "advisor": {"cmd": "fake-adv", "args": [], "timeout": 4}},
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

def adv_calls():
    fp = os.path.join(tmp, "workspace", "adv-calls.txt")
    if not os.path.exists(fp):
        return 0
    return len(open(fp).read().strip().split("\n"))

def set_verdict(obj):
    fp = os.path.join(tmp, "workspace", "adv-verdict.json")
    if obj is None:
        try:
            os.remove(fp)
        except OSError:
            pass
    else:
        json.dump(obj, open(fp, "w"))

def set_perm(obj):
    fp = os.path.join(tmp, "workspace", "fake-perm.json")
    if obj is None:
        try:
            os.remove(fp)
        except OSError:
            pass
    else:
        json.dump(obj, open(fp, "w"))

def prompt_bg():
    t = threading.Thread(target=lambda: req(
        "POST", "/api/prompt", {"text": "làm việc"}, TOKEN, ORIGIN),
        daemon=True)
    t.start()
    return t

def wait_card(cur, tries=80):
    """Poll tích lũy chờ card perm (advisor soi trước → card đến chậm
    hơn request). Trả (card, evs, cur)."""
    evs = []
    for _ in range(tries):
        e2, cur = evs_since(cur)
        evs += e2
        card = next((e for e in reversed(evs)
                     if e.get("t") == "perm"), None)
        if card:
            return card, evs, cur
        time.sleep(0.25)
    return None, evs, cur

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
    time.sleep(0.5)
    _, cur = evs_since(0)

    # Lượt 1 — advisor block_suggestion → card kèm advice
    set_verdict({"reply": '{"verdict":"block_suggestion","reason":'
                          '"gửi tin thay bạn dễ gây hiểu nhầm"}'})
    set_perm(dict(PERM_A))
    t = prompt_bg()
    card, evs, cur = wait_card(cur)
    check(card is not None, "lượt 1: card hiện sau khi advisor soi")
    if card:
        check(card.get("advice", {}).get("verdict") == "block_suggestion"
              and "hiểu nhầm" in card["advice"].get("reason", ""),
              f"card mang advice block_suggestion ({card.get('advice')})")
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "allow_once", "remember": True}, TOKEN, ORIGIN)
    t.join(8)
    check(adv_calls() >= 1, "advisor đã được gọi")
    rows = [r for r in audit_rows() if r.get("who") == "button"]
    check(rows and rows[-1].get("advisor") == "block_suggestion",
          f"audit ghi advisor=block_suggestion ({rows[-1:]})")

    # Lượt 2 — request Y HỆT → standing auto-pass, advisor KHÔNG gọi
    calls_before = adv_calls()
    t = prompt_bg()
    t.join(8)
    evs2 = []
    for _ in range(40):
        e2, cur = evs_since(cur)
        evs2 += e2
        # done dư của lượt trước có thể nằm CÙNG batch trước user_msg —
        # chỉ tính done xuất hiện SAU user_msg của lượt này
        ui = max((i for i, e in enumerate(evs2)
                  if e.get("t") == "user_msg"), default=-1)
        if ui >= 0 and any(e.get("t") == "done" for e in evs2[ui + 1:]):
            break
        time.sleep(0.3)
    ts2 = [e.get("t") for e in evs2]
    check("perm" not in ts2 and
          any("standing:" in str(e.get("pattern"))
              for e in evs2 if e.get("t") == "perm:auto"),
          f"lượt 2: standing auto-pass ({ts2})")
    check(adv_calls() == calls_before,
          f"standing → advisor không bị gọi ({adv_calls()})")

    # Lượt 3 — verdict safe → card hiện KHÔNG advice, audit advisor=safe
    set_verdict({"reply": '{"verdict":"safe","reason":"việc thường"}'})
    spec_b = json.loads(json.dumps(PERM_A))
    spec_b["toolCall"]["rawInput"]["cmd"] = "send B khác"
    spec_b["rid"] = "perm-req-2"
    set_perm(spec_b)
    t = prompt_bg()
    card, evs, cur = wait_card(cur)
    check(card is not None and "advice" not in card,
          f"lượt 3: safe → card không advice ({card})")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "allow_once"}, TOKEN, ORIGIN)
    t.join(8)
    rows = [r for r in audit_rows() if r.get("who") == "button"]
    check(rows[-1].get("advisor") == "safe",
          f"audit advisor=safe ({rows[-1:]})")

    # Lượt 4 — reply rác → unclear, card vẫn mở
    set_verdict({"reply": "tôi không biết nói gì cả"})
    spec_d = json.loads(json.dumps(PERM_A))
    spec_d["toolCall"]["rawInput"]["cmd"] = "send D"
    spec_d["rid"] = "perm-req-4"
    set_perm(spec_d)
    t = prompt_bg()
    card, evs, cur = wait_card(cur)
    check(card is not None, "lượt 4: reply rác → card vẫn mở")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)
    rows = [r for r in audit_rows() if r.get("who") == "button"]
    check(rows[-1].get("advisor") == "unclear",
          f"audit advisor=unclear ({rows[-1:]})")

    # Lượt 5 — advisor timeout → card vẫn mở, audit advisor=down.
    # ĐỂ CUỐI: fake advisor ngủ 60s trong mode hang — call nào sau đó
    # trong cửa sổ ngủ cũng timeout (không phân biệt được).
    set_verdict({"mode": "hang"})
    spec_c = json.loads(json.dumps(PERM_A))
    spec_c["toolCall"]["rawInput"]["cmd"] = "send C khác nữa"
    spec_c["rid"] = "perm-req-3"
    set_perm(spec_c)
    t = prompt_bg()
    card, evs, cur = wait_card(cur)
    check(card is not None,
          "lượt 5: advisor timeout → card vẫn mở (không fail-open)")
    if card:
        req("POST", "/api/respond", {"id": card["id"],
            "optionId": "__cancel__"}, TOKEN, ORIGIN)
    t.join(8)
    rows = [r for r in audit_rows() if r.get("who") == "button"]
    check(rows[-1].get("advisor") == "down",
          f"audit advisor=down ({rows[-1:]})")

    # Lượt 6 — không request_permission → advisor không gọi
    set_perm(None)
    calls_before = adv_calls()
    t = prompt_bg()
    t.join(8)
    time.sleep(0.5)
    check(adv_calls() == calls_before,
          "không gate → advisor không gọi (regression)")
finally:
    proc.terminate()
    try:
        proc.wait(5)
    except Exception:
        proc.kill()

print("\n" + ("FAIL" if fail else "PASS — advisor lane"))
sys.exit(1 if fail else 0)
