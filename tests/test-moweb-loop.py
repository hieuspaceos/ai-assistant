#!/usr/bin/env python3
"""test-moweb-loop.py — GATE của consent-harden ph-03.

1. Loop-budget: click cùng ref trạng thái đứng >3 → loop_detected
   kind=circle; scroll chạm biên liên tiếp → kind=scroll; A→B→A →
   undos; PATH_ASK hint ở steps>30; navigation/url đổi reset streak;
   SPA fragment đổi reset; content đổi = tiến triển không bị oan.
2. Static: SKILL.md mo-web có luật vận hành (loop_detected, <select>,
   never-replay-uncertain); extension có tab-marker; pack vi đồng bộ.

Chạy: python3 tests/test-moweb-loop.py"""
import importlib.util, json, os, sys, tempfile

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

# import ext-bridge trong cwd tạm — module load_token() ghi .devin/
# bridge.token lúc import (không bind socket, main chỉ chạy dưới __main__)
tmp = tempfile.mkdtemp(prefix="moweb-loop-")
os.chdir(tmp)
spec = importlib.util.spec_from_file_location(
    "ext_bridge", os.path.join(TOOLS, "ext-bridge.py"))
eb = importlib.util.module_from_spec(spec)
sys.argv = ["ext-bridge.py", "0", tmp]
spec.loader.exec_module(eb)

# stub ext_call: kịch bản trả res theo hàng đợi
queue = []
def fake_call(action, params, timeout=20):
    return queue.pop(0) if queue else {"ok": True}
eb.ext_call = fake_call

def call(action, **d):
    body = json.dumps({"action": action, **d}).encode()
    return eb.handle_api("POST", "/api/browser", body)

URL = "https://chat.zalo.me/"

print("== circle: click cùng ref, trang đứng ==")
for _ in range(5):
    queue.append({"ok": True, "url": URL})
    r = call("click", tabId=7, ref="e5")
check(r.get("err") == "loop_detected" and r.get("kind") == "circle",
      "click lần 4 y hệt → loop_detected circle")
check("hint" in r, "loop_detected kèm hint đổi hướng")

print("== scroll chạm biên → chặn ==")
eb._loop.clear(); eb._tab_url.clear(); queue.clear()
queue += [{"ok": True, "url": URL, "atBottom": True}] * 4
for _ in range(3):
    r = call("scroll", tabId=7, dy=600)
check(r.get("ok"), "scroll chưa vượt ngưỡng vẫn qua")
r = call("scroll", tabId=7, dy=600)
check(r.get("err") == "loop_detected" and r.get("kind") == "scroll",
      "scroll chạm đáy lần 3 → loop_detected scroll")

print("== url đổi → reset (navigation thật) ==")
eb._loop.clear(); eb._tab_url.clear(); queue.clear()
queue += [{"ok": True, "url": URL}] * 2
call("click", tabId=8, ref="e1"); call("click", tabId=8, ref="e1")
queue.append({"ok": True, "url": URL + "khac"})     # navigate
call("click", tabId=8, ref="e1")
queue += [{"ok": True, "url": URL + "khac"}] * 3
ok = all(call("click", tabId=8, ref="e1").get("ok") for _ in range(2))
check(ok, "click lại ở trang mới không bị chặn oan")

print("== SPA: fragment đổi = trang mới ==")
eb._loop.clear(); eb._tab_url.clear(); queue.clear()
eb._tab_url["9"] = URL + "#conv1"
queue += [{"ok": True, "url": URL + "#conv1"}] * 3
call("click", tabId=9, ref="e1"); call("click", tabId=9, ref="e1")
call("click", tabId=9, ref="e1")
# fragment đổi trước call kế → counter reset, không bị block
eb._tab_url["9"] = URL + "#conv2"
queue.append({"ok": True, "url": URL + "#conv2"})
r = call("click", tabId=9, ref="e1")
check(r.get("ok"), "fragment đổi → streak reset, không block oan")

print("== undos: A→B→A→B→A ==")
eb._loop.clear(); eb._tab_url.clear(); queue.clear()
queue += [{"ok": True, "url": URL}] * 8
kinds = set()
for _ in range(3):
    kinds.add(call("click", tabId=6, ref="eA").get("kind"))
    kinds.add(call("click", tabId=6, ref="eB").get("kind"))
check("undos" in kinds, "đi vòng cung A↔B → loop_detected undos")

print("== PATH_ASK hint + PATH_HALT ==")
eb._loop.clear(); eb._tab_url.clear(); queue.clear()
queue += [{"ok": True, "url": URL}] * 80
hint_seen = None
for i in range(35):
    r = call("query", tabId=5, sel=f".item-{i}")   # sig khác nhau → không circle
    if r.get("hint"):
        hint_seen = r["hint"]
check(hint_seen is not None and "bước" in hint_seen,
      "steps>30 → hint nhắc đổi hướng (không chặn)")
queue += [{"ok": True, "url": URL}] * 30
for i in range(35, 62):
    r = call("query", tabId=5, sel=f".item-{i}")
check(r.get("err") == "loop_detected" and r.get("kind") == "path_halt",
      "steps>60 → path_halt chặn hẳn")

print("== observation action không đếm ==")
eb._loop.clear(); eb._tab_url.clear()
queue += [{"ok": True}] * 5
for _ in range(5):
    r = call("tabs")
check(r.get("ok") and not eb._loop.get(("front", "")),
      "tabs/wait không bị đếm vòng lặp")

print("== static: skill + extension + pack ==")
sk = open(os.path.join(ROOT, ".devin/skills/mo-web/SKILL.md"),
          encoding="utf-8").read()
check("loop_detected" in sk, "SKILL.md ghi luật loop_detected")
check("<select>" in sk, "SKILL.md ghi luật <select>")
check("replay" in sk or "làm lại mò" in sk, "SKILL.md never-replay-uncertain")
pk = open(os.path.join(ROOT, ".devin/skill-packs/vi/mo-web/SKILL.md"),
          encoding="utf-8").read()
check(pk == sk, "pack vi đồng bộ skills/")
bg = open(os.path.join(ROOT, "extension/background.js"),
          encoding="utf-8").read()
ct = open(os.path.join(ROOT, "extension/content.js"),
          encoding="utf-8").read()
check("markTab" in bg and "tlai-marker" in bg, "background có tab-marker")
check("tlai-marker" in ct and "đang điều khiển" in ct,
      "content.js có marker chấm góc")
check("setBadgeText" in bg and "tabId" in bg, "badge per-tab")

print()
if fail:
    print("== CÓ FAIL — xem ở trên ==")
    sys.exit(1)
print("== TẤT CẢ PASS ==")
