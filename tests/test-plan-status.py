#!/usr/bin/env python3
"""test-plan-status.py — harness-lessons ph-02.

Smoke cho plans/status.json + tools/plan_status.py:
1. status.json parse được, mọi id có folder plans/<id>/plan.md, enum hợp lệ.
2. --check pass sạch trên INDEX hiện tại.
3. --set trên bản copy: đổi status → --check (trên copy) báo đúng lệch;
   entry id lạ bị từ chối khi status sai enum.

Chạy: python3 tests/test-plan-status.py"""
import json, os, shutil, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
fail = False

def check(ok, msg):
    global fail
    if ok:
        print(f"  ok — {msg}")
    else:
        print(f"FAIL — {msg}")
        fail = True

import plan_status as ps

print("== smoke: status.json thật ==")
entries = ps.load_entries()
check(len(entries) >= 10, f"{len(entries)} entry")
for e in entries:
    check(e["status"] in ps.STATUSES, f"{e['id']}: status {e['status']} hợp lệ")
    check(os.path.exists(os.path.join(ps.PLANS, e["id"], "plan.md")),
          f"{e['id']}: folder plan.md tồn tại")

print("== --check trên repo thật ==")
check(ps.cmd_check() == 0, "--check pass sạch")

print("== --check bắt lệch trên bản copy ==")
# audit-7 ph-02: snapshot file thật TRƯỚC redirect — mọi đường ghi lách
# qua global (default-arg bind lúc def-time…) phải bị bắt ở assert cuối.
real_fp = ps.STATUS_FP
real_bytes = open(real_fp, "rb").read()
tmp = tempfile.mkdtemp(prefix="planstatus-")
shutil.copytree(ps.PLANS, os.path.join(tmp, "plans"))
ps.PLANS = os.path.join(tmp, "plans")
ps.STATUS_FP = os.path.join(ps.PLANS, "status.json")
ps.INDEX_FP = os.path.join(ps.PLANS, "INDEX.md")
try:
    ps.cmd_set("261120-1500-relay-mobile", "in_progress")
    rc = ps.cmd_check()
    check(rc == 1, "--check báo lệch sau --set (INDEX chưa đổi)")
    ps.cmd_set("261120-1500-relay-mobile", "pending")
    check(ps.cmd_check() == 0, "--check lại sạch sau khi trả status")

    # blocked không biểu diễn được trong INDEX → không tính lệch
    ps.cmd_set("261120-1500-relay-mobile", "blocked")
    check(ps.cmd_check() == 0, "--check chấp nhận blocked")
    ps.cmd_set("261120-1500-relay-mobile", "pending")

    # entry mồ côi: folder xoá nhưng entry còn
    shutil.rmtree(os.path.join(ps.PLANS, "261120-1500-relay-mobile"))
    check(ps.cmd_check() == 1, "--check báo entry mồ côi")

    # status lạ bị từ chối
    try:
        ps.cmd_set("x", "weird")
        check(False, "status lạ phải bị từ chối")
    except SystemExit:
        check(True, "status lạ bị từ chối")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
    check(open(real_fp, "rb").read() == real_bytes,
          "status.json thật bất biến sau section copy")

print("FAIL" if fail else "ALL PASS")
sys.exit(1 if fail else 0)
