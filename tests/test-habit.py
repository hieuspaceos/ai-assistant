#!/usr/bin/env python3
"""test-habit.py — consent-learns ph-05: guided-replay habit entries.

Habit = trace {op, target_label, host} của run đã verify, ghi vào
walkthrough.json — GỢI Ý thứ tự, không phải macro. Test:

1. Live (bridge thật, root tạm):
   - POST /api/habit/save → walkthrough.json có habit.steps
   - sanitize cứng: field lạ (content/secret) bị bỏ, op lạ bị bỏ
   - tool tên xấu / thiếu file → 400
   - POST /api/habit/fail ×3 → fail_count 3 + retired trong
     walkthrough + lesson retired trong manifest
   - fail khi chưa có habit → vẫn tạo {steps:[], fail_count:1}
2. Static: ps1 parity endpoints, portal badge retired, mo-web ghi
   luật habit, template mô tả field, tao-cong-cu có bước save.

Chạy: python3 tests/test-habit.py"""
import json, os, socket, subprocess, sys, tempfile, urllib.error
import urllib.request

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
print("== live: habit save/fail/retire ==")
tmp = tempfile.mkdtemp(prefix="habit-")
os.makedirs(os.path.join(tmp, ".devin"), exist_ok=True)
TOOL = "tool-99-test"
wdir = os.path.join(tmp, "workspace", TOOL)
os.makedirs(wdir)
TOKEN = "habittok123"
open(os.path.join(tmp, ".devin", "bridge.token"), "w").write(TOKEN)
WT = {"title": "Tool test", "steps": [{"kind": "say", "body": "hi"}]}
json.dump(WT, open(os.path.join(wdir, "walkthrough.json"), "w"))
json.dump({"learner_name": "", "intro": "",
           "lessons": [{"folder": TOOL, "title": "Tool test",
                        "has_walkthrough": True}]},
          open(os.path.join(tmp, "workspace", "manifest.json"), "w"))
json.dump({"id": "x", "cmd": "true", "args": []},
          open(os.path.join(tmp, "brain.json"), "w"))

PORT = free_port()
env = dict(os.environ)
env["TROLY_NO_NATIVE_GATE"] = "1"
env["TROLY_NO_SANDBOX"] = "1"
proc = subprocess.Popen([sys.executable,
                         os.path.join(TOOLS, "chat-bridge.py"),
                         str(PORT), tmp],
                        cwd=tmp, env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)

def req(method, path, body=None):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
                               method=method)
    if body is not None:
        r.data = json.dumps(body).encode()
        r.add_header("Content-Type", "application/json")
    r.add_header("X-Bridge-Token", TOKEN)
    r.add_header("Origin", "http://localhost:8080")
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

def wt():
    return json.load(open(os.path.join(wdir, "walkthrough.json"),
                          encoding="utf-8"))

def manifest():
    return json.load(open(os.path.join(tmp, "workspace",
                                       "manifest.json"),
                          encoding="utf-8"))

try:
    for _ in range(40):
        st, _ = req("GET", "/api/health")
        if st == 200:
            break
        import time; time.sleep(0.25)

    # save: steps sạch + steps bẩn
    st, p = req("POST", "/api/habit/save", {
        "tool": TOOL,
        "steps": [
            {"op": "click", "target_label": "Gửi",
             "host": "chat.zalo.me", "content": "bí mật",
             "sel": "#x", "text": "abc"},
            {"op": "evil-op", "target_label": "x", "host": "y"},
            {"op": "type", "target_label": "ô soạn", "host": "z",
             "extra": "bỏ"},
            "không phải dict"]})
    check(st == 200 and p.get("ok"), f"save → ok ({p})")
    h = wt().get("habit") or {}
    steps = h.get("steps") or []
    check(len(steps) == 2, f"op lạ + non-dict bị bỏ → 2 steps ({steps})")
    ok_keys = all(set(s.keys()) == {"op", "target_label", "host"}
                  for s in steps)
    check(ok_keys, "mỗi step chỉ op+target_label+host (không content)")
    check(steps[0]["op"] == "click" and steps[0]["host"] == "chat.zalo.me",
          "step giữ op+label+host")
    check(h.get("fail_count") == 0 and not h.get("retired"),
          "save không phá fail_count/retired")

    # save lại giữ fail_count đang có
    req("POST", "/api/habit/fail", {"tool": TOOL})
    req("POST", "/api/habit/save", {
        "tool": TOOL,
        "steps": [{"op": "query", "target_label": "x", "host": "h"}]})
    h = wt()["habit"]
    check(h["fail_count"] == 1 and len(h["steps"]) == 1,
          "save lại giữ fail_count=1")
    # retired đã bật thì save không tắt
    w = wt(); w["habit"]["retired"] = True
    json.dump(w, open(os.path.join(wdir, "walkthrough.json"), "w"))
    req("POST", "/api/habit/save", {
        "tool": TOOL,
        "steps": [{"op": "query", "target_label": "x", "host": "h"}]})
    check(wt()["habit"]["retired"] is True, "retired không bị save tắt")
    w = wt(); w["habit"]["retired"] = False
    w["habit"]["fail_count"] = 0
    json.dump(w, open(os.path.join(wdir, "walkthrough.json"), "w"))

    # validation
    st, _ = req("POST", "/api/habit/save",
                {"tool": "../evil", "steps": [{"op": "click"}]})
    check(st == 400, "tool ../ → 400")
    st, _ = req("POST", "/api/habit/save",
                {"tool": "tool-khong-co", "steps": [{"op": "click"}]})
    check(st == 400, "tool không có walkthrough → 400")
    st, _ = req("POST", "/api/habit/save",
                {"tool": TOOL, "steps": []})
    check(st == 400, "steps rỗng → 400")
    st, _ = req("POST", "/api/habit/save",
                {"tool": TOOL, "steps": [{"op": "nope"}]})
    check(st == 400, "toàn op lạ → 400")
    st, _ = req("POST", "/api/habit/save",
                {"tool": "TOOL-UPPER", "steps": [{"op": "click"}]})
    check(st == 400, "tên tool hoa/ngoài pattern → 400")

    # fail ×3 → retired cả walkthrough + manifest
    for i in range(3):
        st, p = req("POST", "/api/habit/fail", {"tool": TOOL})
    check(st == 200 and p.get("fail_count") == 3 and p.get("retired"),
          f"fail ×3 → retired ({p})")
    check(wt()["habit"]["retired"] is True, "walkthrough retired=true")
    m = manifest()
    check(m["lessons"][0].get("retired") is True,
          "manifest lesson retired=true")

    # fail trên tool chưa từng có habit → tạo mới
    TOOL2 = "tool-98-moi"
    w2 = os.path.join(tmp, "workspace", TOOL2)
    os.makedirs(w2)
    json.dump(WT, open(os.path.join(w2, "walkthrough.json"), "w"))
    st, p = req("POST", "/api/habit/fail", {"tool": TOOL2})
    h2 = json.load(open(os.path.join(w2, "walkthrough.json")))["habit"]
    check(st == 200 and h2["fail_count"] == 1,
          "fail trên tool chưa có habit → tạo fail_count=1")
    st, _ = req("POST", "/api/habit/fail", {"tool": "nope"})
    check(st == 400, "fail tool xấu → 400")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

# ---------- static ----------
print("== static: parity + portal + skills ==")
py = open(os.path.join(TOOLS, "chat-bridge.py"), encoding="utf-8").read()
ps = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8").read()
for ep in ('"/api/habit/save"', '"/api/habit/fail"'):
    check(ep in py, f"py route {ep}")
for ep in ('"/api/habit/save"', '"/api/habit/fail"'):
    check(ep in ps, f"ps1 route {ep}")
check("HABIT_OPS" in py and "_habit_tool" in py, "py helpers habit")
check("tool-[a-z0-9]" in ps, "ps1 validate tool name")
check("manifest" in ps and "retired" in ps, "ps1 retired → manifest")

app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
check("b.retired" in app and "retiredTag" in app
      and "retiredTitle" in app, "portal badge dạy lại")
css = open(os.path.join(ROOT, "web", "styles.css"),
           encoding="utf-8").read()
check(".lesson .retired" in css, "css badge retired")

mo = open(os.path.join(ROOT, ".devin", "skills", "mo-web",
                       "SKILL.md"), encoding="utf-8").read()
check("habit.steps" in mo and "/api/habit/fail" in mo
      and "không phải macro" in mo, "mo-web luật habit")
mopk = open(os.path.join(ROOT, ".devin", "skill-packs", "vi",
                         "mo-web", "SKILL.md"), encoding="utf-8").read()
check(mo == mopk, "mo-web pack vi mirrored")

tc = open(os.path.join(ROOT, ".devin", "skills", "tao-cong-cu",
                       "SKILL.md"), encoding="utf-8").read()
check("/api/habit/save" in tc and "SAU run verify" in tc,
      "tao-cong-cu bước ghi habit")
tcpk = open(os.path.join(ROOT, ".devin", "skill-packs", "vi",
                         "tao-cong-cu", "SKILL.md"),
            encoding="utf-8").read()
check(tc == tcpk, "tao-cong-cu pack vi mirrored")

tpl = open(os.path.join(ROOT, "templates", "walkthrough.json"),
           encoding="utf-8").read()
check('"_habit"' in tpl and "VERIFY" in tpl, "template mô tả field habit")

print("\n" + ("FAIL" if fail else "ALL PASS"))
sys.exit(1 if fail else 0)
