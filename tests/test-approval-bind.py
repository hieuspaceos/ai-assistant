#!/usr/bin/env python3
"""test-approval-bind.py — consent-learns ph-01: approval bind vào
nội dung card đã show (host + target + value_hash), ghi audit;
ext-bridge re-check field trang sống trước commit act (bind_mismatch).

Chạy: python3 tests/test-approval-bind.py"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)

fails, passed = [], []

def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

def main():
    # ---------- _perm_bind ----------
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "cb", os.path.join(TOOLS, "chat-bridge.py"))
    cb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cb)          # argv parse nằm trong main
    tc = {"kind": "execute",
          "rawInput": {"host": "zalo.vn", "cmd": "gui tin A"}}
    b = cb._perm_bind(tc, "Gửi tin cho A")
    check("bind shape", set(b) == {"host", "target", "value_hash"},
          str(b))
    check("bind host", b["host"] == "zalo.vn")
    check("bind target", b["target"] == "Gửi tin cho A")
    check("value_hash 16 hex", len(b["value_hash"]) == 16)
    b2 = cb._perm_bind({"rawInput": {"cmd": "gui tin B"}},
                       "Gửi tin cho A")
    check("rawInput đổi → hash đổi",
          b2["value_hash"] != b["value_hash"])
    b3 = cb._perm_bind(tc, "Gửi tin cho A")
    check("same input → same hash", b3["value_hash"] == b["value_hash"])
    bu = cb._perm_bind({"rawInput": {"url": "https://zalo.vn/chat/9"}},
                       "x")
    check("url → host rút domain", bu["host"] == "zalo.vn", bu["host"])
    bn = cb._perm_bind({"rawInput": "x" * 99999}, "t")   # raw không phải dict
    check("raw string → không crash", bn["target"] == "t")
    bnone = cb._perm_bind({}, "t")
    check("raw rỗng → host rỗng, hash vẫn có",
          bnone["host"] == "" and len(bnone["value_hash"]) == 16)

    # ---------- static: bind chảy vào pending + audit ----------
    src = open(os.path.join(TOOLS, "chat-bridge.py"),
               encoding="utf-8").read()
    check("perm_pending lưu bind", '"bind": _perm_bind(tc, title)' in src)
    check("local rec lưu bind", '"bind": _perm_bind({}, title)' in src)
    check("audit sig có bind", "bind=None" in src and
          'row["bind"]' in src)
    check("audit perm button truyền bind",
          src.count('rec.get("bind"))') >= 4)

    # ---------- static: ps1 parity ----------
    ps = open(os.path.join(TOOLS, "chat-bridge.ps1"),
              encoding="utf-8").read()
    check("ps1 Get-PermBind", "function Get-PermBind" in ps)
    check("ps1 PermPending bind", "bind = (Get-PermBind $tc $ttl)" in ps)
    check("ps1 LocalPending bind", "bind = (Get-PermBind @{} $title)" in ps)
    check("ps1 audit param bind", "$result, $bind" in ps)
    check("ps1 audit row bind", "$row.bind" in ps)
    check("ps1 call sites bind", ps.count("$rec.bind") +
          ps.count("$lrec.bind") + ps.count("$e[2].bind") >= 5)

    # ---------- ext-bridge _bind_check ----------
    spec2 = importlib.util.spec_from_file_location(
        "eb", os.path.join(TOOLS, "ext-bridge.py"))
    eb = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(eb)

    queue = []
    def fake_ext(action, params, timeout=20):
        return queue.pop(0) if queue else {"ok": True}
    eb.ext_call = fake_ext

    # không bind → pass-through (không gọi query)
    check("không bind → None", eb._bind_check("click", {"ref": "e5"})
          is None)
    check("bind không phải dict → None",
          eb._bind_check("click", {"bind": "x"}) is None)
    check("action không-commit → None",
          eb._bind_check("snapshot", {"bind": {"sel": "a",
                                               "text": "x"}}) is None)

    # bind text khớp → None (cho qua)
    queue.append({"ok": True, "items": ["Gửi", "tin nhắn chào bạn"]})
    r = eb._bind_check("tclick", {"sel": "#editor",
                                  "bind": {"sel": "#editor",
                                           "text": "chào bạn"}})
    check("bind khớp text → pass", r is None, str(r))

    # lệch text → bind_mismatch
    queue.append({"ok": True, "items": ["tin nhắn khác hẳn"]})
    r = eb._bind_check("click", {"bind": {"sel": "#editor",
                                          "text": "chào bạn"}})
    check("lệch text → mismatch", r and r.get("err") == "bind_mismatch",
          str(r))

    # query không đọc được (trang đổi/ref chết) → mismatch
    queue.append({"ok": False, "err": "không thấy e9"})
    r = eb._bind_check("click", {"ref": "e9",
                                 "bind": {"ref": "e9", "text": "x"}})
    check("field chết → mismatch", r and r.get("err") == "bind_mismatch",
          str(r))

    # value_hash đúng → pass
    import hashlib
    cur = "nội dung tin đã duyệt"
    h = hashlib.sha256(cur.encode()).hexdigest()[:16]
    queue.append({"ok": True, "items": ["nội dung tin  đã duyệt"]})
    r = eb._bind_check("tinsert", {"bind": {"sel": "#i",
                                            "value_hash": h}})
    check("value_hash đúng → pass", r is None, str(r))
    queue.append({"ok": True, "items": ["khác"]})
    r = eb._bind_check("tinsert", {"bind": {"sel": "#i",
                                            "value_hash": h}})
    check("value_hash sai → mismatch",
          r and r.get("err") == "bind_mismatch", str(r))

    # handler POST có cắm bind + emit beacon
    src2 = open(os.path.join(TOOLS, "ext-bridge.py"),
                encoding="utf-8").read()
    check("handler gọi _bind_check", "_bind_check(action, d)" in src2)
    check("emit bind_mismatch", 'msg": "bind_mismatch' in src2 or
          "'bind_mismatch" in src2)

    # content.js query hỗ trợ ref (bind re-read theo ref)
    cjs = open(os.path.join(ROOT, "extension", "content.js"),
               encoding="utf-8").read()
    check("content.js actQuery ref", "if (p.ref)" in cjs)

    # mo-web skill hướng dẫn bind
    sk = open(os.path.join(ROOT, ".devin", "skills", "mo-web",
                           "SKILL.md"), encoding="utf-8").read()
    check("skill mô tả bind", "bind_mismatch" in sk and
          '"sel"|"ref"' in sk.replace('`', '"'))

    print(f"\n{len(passed)} PASS / {len(fails)} FAIL")
    if fails:
        for f in fails:
            print("  -", f)
        sys.exit(1)

if __name__ == "__main__":
    main()
