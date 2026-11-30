#!/usr/bin/env python3
"""test-org-rules.py — GATE của consent-harden ph-04.

1. Unit: rule_match glob + đuôi-*; load_org_rules validate why bắt
   buộc + self-test match/not_match lúc load; file JSON hỏng → error
   không giết loader.
2. Static: org-check cắm TRƯỚC exec-allowlist trong cả chat-bridge.py
   lẫn .ps1 (precedence quy tắc 4 INDEX); perm:deny + why đi lên UI
   (chat.html render ev.why + nhánh perm:deny); apply-pack lint key
   `rules`.

Chạy: python3 tests/test-org-rules.py"""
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

import cmd_deny as cd

# ============ phần 1: unit — rule_match / load_org_rules ============

print("== unit: rule_match ==")
check(cd.rule_match("rm -rf ~", "rm -rf ~"), "khớp lệnh đúng")
check(cd.rule_match("rm -rf ~", "rm -rf ~/x"), "khớp tiếp nối path")
check(cd.rule_match("rm -rf ~", "rm  -rf   ~"), "khoảng trắng normalize")
check(cd.rule_match("rm -rf ~", "rm -rf ~/x -v"), "khớp tiếp nối cờ")
check(not cd.rule_match("rm -rf ~", "rm file.txt"), "lệnh khác không khớp")
check(cd.rule_match("rm -rf ~*", "rm -rf ~abc"), "glob * khớp")
# đuôi-* ngầm nuốt cả ký tự dính ("~" khớp "~abc") — over-match CỐ Ý
# cho deny rule: chặn dư an toàn hơn sót; org muốn chính xác thì viết
# glob cụ thể hơn ("rm -rf ~" vs "rm -rf ~/")
check(cd.rule_match("rm -rf ~", "rm -rf ~abc"),
      "đuôi-* ngầm: over-match chấp nhận cho deny")
check(not cd.rule_match("", "rm -rf ~"), "glob rỗng không khớp")
check(not cd.rule_match("rm", ""), "lệnh rỗng không khớp")

print("== unit: load_org_rules ==")
tmp = tempfile.mkdtemp(prefix="rules-test-")
rdir = os.path.join(tmp, "rules")
os.makedirs(rdir)

def w(fn, doc):
    json.dump(doc, open(os.path.join(rdir, fn), "w"))

w("good.json", {"rules": [
    {"id": "no-rm-home", "glob": "rm -rf ~", "action": "deny",
     "why": "xoá sạch thư mục nhà",
     "match": ["rm -rf ~", "rm -rf ~/x"],
     "not_match": ["rm file.txt", "rm -rf ./build"]},
    {"id": "ask-upload", "glob": "curl * upload", "action": "ask",
     "why": "đẩy file ra mạng cần bạn xem trước"}]})
w("bad-selftest.json", {"rules": [
    {"id": "broken", "glob": "rm -rf ~", "why": "x",
     "not_match": ["rm -rf ~"]}]})
w("no-why.json", {"rules": [
    {"id": "silent", "glob": "rm *", "action": "deny"}]})
w("notjson.json", None)
open(os.path.join(rdir, "notjson.json"), "w").write("{oops")

rules, errs = cd.load_org_rules(tmp)
ids = [r["id"] for r in rules]
check(ids == ["no-rm-home", "ask-upload"], f"chỉ rule hợp lệ load ({ids})")
check(any("self-test" in e and "broken" in e for e in errs),
      f"self-test gãy báo lỗi ({errs})")
check(any("why" in e for e in errs), "rule thiếu why bị báo + loại")
check(any("notjson" in e for e in errs), "file JSON hỏng báo lỗi")
hit = cd.org_rule_match(rules, ["echo hi", "rm -rf ~"])
check(hit and hit["id"] == "no-rm-home" and hit["action"] == "deny",
      "org_rule_match bắt deny rule")
hit2 = cd.org_rule_match(rules, ["curl x upload"])
check(hit2 and hit2["action"] == "ask", "ask rule khớp")
check(cd.org_rule_match(rules, ["ls -la"]) is None, "lệnh sạch không khớp")
# thiếu dir → rỗng không lỗi
r2, e2 = cd.load_org_rules(os.path.join(tmp, "khong-co"))
check(r2 == [] and e2 == [], "không có rules dir → rỗng êm")

# ============ phần 2: static — dây cắm ============

print("== static: cắm đúng chỗ ==")
def read(fp):
    return open(fp, encoding="utf-8-sig").read()

cb = read(os.path.join(TOOLS, "chat-bridge.py"))
cbps = read(os.path.join(TOOLS, "chat-bridge.ps1"))
ch = read(os.path.join(ROOT, "web", "chat.html"))
ap = read(os.path.join(TOOLS, "apply-pack.py"))

# precedence: org-rule check nằm TRƯỚC exec-allowlist trong cả hai bridge
check(cb.find("_org_rule_match(tc, title)") <
      cb.find("matched = None if org_hit else _allow_match"),
      ".py: org-rule trước exec-allowlist")
check('broadcast({"t": "perm:deny"' in cb, ".py: deny → event perm:deny")
check('ev_perm["why"]' in cb, ".py: rule ask → card kèm why")
check(cbps.find("Find-OrgRule $cands") < cbps.find('exec-allowlist.json'),
      ".ps1: org-rule trước exec-allowlist")
check('t = "perm:deny"' in cbps, ".ps1: deny → event perm:deny")
check("$evPerm.why" in cbps, ".ps1: rule ask → card kèm why")
check("ev.why" in ch, "chat.html hiện why trong card")
check("perm:deny" in ch, "chat.html render perm:deny")
check("_lint_rule" in ap and 'pack.get("rules")' in ap,
      "apply-pack lint + ghi rules")

# emit-event whitelist KHÔNG được nhận perm:deny (agent tự emit deny giả)
wl = re.search(r"if t not in \(([^)]*)\)", cb)
check(wl is not None and "perm:deny" not in wl.group(1),
      "perm:deny không nằm trong emit-event whitelist")

print()
if fail:
    print("test-org-rules: FAIL")
    sys.exit(1)
print("test-org-rules: PASS")
