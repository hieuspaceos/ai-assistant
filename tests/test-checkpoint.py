#!/usr/bin/env python3
"""test-checkpoint.py — checkpoint + hoàn tác (trust-harness ph-01).

Unit-level: import chat-bridge như module, redirect MC_DIR/CKPT_*/
_perm_entries/broadcast sang workspace giả trong tmp — không đụng
workspace thật, không spawn server.

1. begin → manifest có đủ file; end sau modify/create/delete → index
   + event checkpoint đúng 3 nhóm.
2. undo: sửa→bản cũ, tạo-mới→vào .trash/undo-*, xoá→trả lại; file
   >CKPT_FILE_CAP vào skipped, không chụp.
3. undo lần 2 → 409 "đã hoàn tác rồi"; undo turn đã prune → 404.
4. Hardlink: begin lần 2 (file không đổi) → inode trùng ckpt 1.
5. Prune: 25 turn → index giữ đúng CKPT_KEEP=20, dir cũ bị xoá.
6. Perf: snapshot ~1500 file nhỏ < 3s (ngân sách spec 500ms/5000 file
   trên SSD — máy CI chậm hơn, đặt ngưỡng an toàn).

Chạy: python3 tests/test-checkpoint.py"""
import importlib.util, json, os, shutil, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

fails, passed = [], []
def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

# ---------- import chat-bridge như module ----------
spec = importlib.util.spec_from_file_location(
    "cb", os.path.join(ROOT, "tools", "chat-bridge.py"))
cb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb)

# ---------- redirect sang workspace giả ----------
WS = tempfile.mkdtemp(prefix="ckpt-test-")
cb.MC_DIR = WS
cb.CKPT_ROOT = os.path.join(WS, ".trash", "checkpoints")
cb.CKPT_INDEX = os.path.join(cb.CKPT_ROOT, "index.json")
cb._perm_entries = lambda: []            # scope = chỉ workspace giả
events = []
cb.broadcast = lambda ev: events.append(ev)

def wfile(rel, text="x"):
    fp = os.path.join(WS, rel)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, "w") as f:
        f.write(text)
    return fp

try:
    # ---------- 1. begin + end + diff ----------
    a = wfile("a.txt", "old-a")
    b = wfile("sub/b.txt", "old-b")
    c = wfile("gone.txt", "old-c")
    cb._checkpoint_begin(1)
    man = json.load(open(os.path.join(
        cb.CKPT_ROOT, "1", "manifest.json"), encoding="utf-8"))
    check("manifest có đủ 3 file", len(man["files"]) == 3,
          str(list(man["files"])))
    check("index có turn 1", any(t["turn"] == 1
          for t in cb._ckpt_load_index()["turns"]))

    with open(a, "w") as f: f.write("new-a")
    d = wfile("new.txt", "new-d")
    os.remove(c)
    cb._checkpoint_end(1)
    idx = cb._ckpt_load_index()["turns"][0]
    real = os.path.realpath
    check("diff: 1 changed", len(idx["changed"]) == 1
          and idx["changed"][0] == real(a), str(idx["changed"]))
    check("diff: 1 created", len(idx["created"]) == 1
          and idx["created"][0] == real(d), str(idx["created"]))
    check("diff: 1 deleted", len(idx["deleted"]) == 1
          and idx["deleted"][0] == real(c), str(idx["deleted"]))
    ev = [e for e in events if e.get("t") == "checkpoint"]
    check("event checkpoint broadcast", len(ev) == 1
          and ev[0]["n"] == 3 and ev[0]["turn"] == 1, str(ev))

    # ---------- 2. undo ----------
    res, code = cb._checkpoint_undo(1)
    check("undo 200", code == 200, str(res))
    check("undo: file sửa về bản cũ",
          open(a).read() == "old-a")
    check("undo: file xoá trả lại",
          os.path.exists(c) and open(c).read() == "old-c")
    check("undo: file mới vào .trash",
          not os.path.exists(d) and
          any(os.path.exists(os.path.join(dp, "new.txt"))
              for dp, _, _ in os.walk(os.path.join(WS, ".trash"))))
    res2, code2 = cb._checkpoint_undo(1)
    check("undo lần 2 → 409 đã dùng", code2 == 409, str(res2))

    # ---------- file > cap → skipped ----------
    big = wfile("big.bin")
    with open(big, "wb") as f:
        f.write(b"\0" * (cb.CKPT_FILE_CAP + 1))
    cb._checkpoint_begin(2)
    man2 = json.load(open(os.path.join(
        cb.CKPT_ROOT, "2", "manifest.json"), encoding="utf-8"))
    check("file >cap vào skipped",
          any(real(big) == s["path"] for s in man2["skipped"])
          and real(big) not in man2["files"],
          str(man2["skipped"]))
    cb._checkpoint_end(2)

    # ---------- 4. hardlink incremental ----------
    cb._checkpoint_begin(3)
    ck3 = os.path.join(cb.CKPT_ROOT, "3")
    man3 = json.load(open(os.path.join(ck3, "manifest.json"),
                          encoding="utf-8"))
    cb._checkpoint_begin(4)
    ck4 = os.path.join(cb.CKPT_ROOT, "4")
    man4 = json.load(open(os.path.join(ck4, "manifest.json"),
                          encoding="utf-8"))
    # file a.txt không đổi giữa ck3/ck4 → hardlink cùng inode
    e3, e4 = man3["files"][real(a)], man4["files"][real(a)]
    same_ino = (os.stat(os.path.join(ck3, e3["ck"])).st_ino ==
                os.stat(os.path.join(ck4, e4["ck"])).st_ino)
    check("file không đổi → hardlink ckpt trước", same_ino,
          f"{e3['ck']} vs {e4['ck']}")
    cb._checkpoint_end(3); cb._checkpoint_end(4)

    # ---------- 5. prune ----------
    for rid in range(5, 27):            # đã có 1-4 (1 used) → tổng 26
        cb._checkpoint_begin(rid)
    turns = [t["turn"] for t in cb._ckpt_load_index()["turns"]]
    check("prune giữ đúng CKPT_KEEP", len(turns) == cb.CKPT_KEEP,
          f"{len(turns)} turns")
    check("prune: turn cũ nhất bị rớt", 1 not in turns
          and max(turns) == 26, str(turns))
    check("prune: dir vật lý bị xoá",
          not os.path.isdir(os.path.join(cb.CKPT_ROOT, "1")))
    res3, code3 = cb._checkpoint_undo(1)
    check("undo turn đã prune → 404", code3 == 404, str(res3))

    # ---------- 7. cap per-root: folder RW to bị skip nguyên cụm ----------
    # (audit-7 ph-03) — manifest kèm skipped_roots + warn event + diff
    # không báo deleted ma + undo vẫn cover phần còn lại.
    big_root = tempfile.mkdtemp(prefix="ckpt-big-")
    for i in range(8):
        with open(os.path.join(big_root, "b%d.txt" % i), "w") as f:
            f.write("x")
    old_cap = cb.CKPT_ROOT_FILES
    cb.CKPT_ROOT_FILES = 5            # hạ cap — 8 file = "quá lớn"
    cb._perm_entries = lambda: [{"path": big_root,
                                 "access": "read-write"}]
    try:
        events.clear()
        ws_file = wfile("keep.txt", "orig")
        cb._checkpoint_begin(50)
        man50 = json.load(open(os.path.join(
            cb.CKPT_ROOT, "50", "manifest.json"), encoding="utf-8"))
        rp = os.path.realpath(big_root)
        check("root to → skipped_roots",
              any(s["path"] == rp
                  for s in (man50.get("skipped_roots") or [])),
              str(man50.get("skipped_roots")))
        check("file trong root to KHÔNG chụp",
              not any(k.startswith(rp) for k in man50["files"]),
              str(list(man50["files"])[:3]))
        check("warn event folder to",
              any(e.get("t") == "warn" for e in events), str(events))
        with open(ws_file, "w") as f:
            f.write("changed")
        with open(os.path.join(big_root, "b0.txt"), "w") as f:
            f.write("zz")
        cb._checkpoint_end(50)
        ev50 = [e for e in events if e.get("t") == "checkpoint"]
        check("checkpoint event kèm partial",
              bool(ev50) and ev50[0].get("partial") is True, str(ev50))
        idx50 = [t for t in cb._ckpt_load_index()["turns"]
                 if t["turn"] == 50][0]
        alldiff = (idx50["changed"] + idx50["created"]
                   + idx50["deleted"])
        check("diff không đụng root skip (không deleted/created ma)",
              not any(p.startswith(rp) for p in alldiff)
              and not idx50["deleted"], str(alldiff))
        check("diff thấy keep.txt",
              idx50["changed"] == [os.path.realpath(ws_file)],
              str(idx50["changed"]))
        res50, code50 = cb._checkpoint_undo(50)
        check("undo vẫn trả file workspace",
              code50 == 200 and open(ws_file).read() == "orig",
              str(res50))
    finally:
        cb.CKPT_ROOT_FILES = old_cap
        cb._perm_entries = lambda: []
        shutil.rmtree(big_root, ignore_errors=True)

    # ---------- 6. perf ----------
    for i in range(1500):
        wfile(os.path.join("perf", "f%04d.txt" % i), "data")
    t0 = time.monotonic()
    cb._checkpoint_begin(99)
    el = time.monotonic() - t0
    check("snapshot ~2000 file < 3s", el < 3.0, f"{el:.2f}s")
finally:
    shutil.rmtree(WS, ignore_errors=True)

if fails:
    print(f"\n{len(fails)} FAIL: {fails}"); sys.exit(1)
print(f"PASS — {len(passed)} check checkpoint/undo OK")
