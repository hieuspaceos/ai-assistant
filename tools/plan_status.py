#!/usr/bin/env python3
"""plan_status.py — bản máy của plans/INDEX.md (harness-lessons ph-02).

plans/status.json = một dòng JSON/entry (JSONL):
  {"id":"261130-1159-harness-lessons","status":"in_progress",
   "gate":"ph-04 consent chain","updated":"2026-11-30"}

status ∈ pending | in_progress | done | blocked | waiting_owner.

Lệnh:
  --set <id> <status> [--gate "..."] [--note "..."]   ghi entry + updated
  --rm <id>                                         xoá entry (plan xong)
  --check                                           so INDEX.md, báo lệch
  (không arg)                                       in bảng ngắn

Luật so khớp INDEX: mỗi dòng `- [x]`/`- [~]`/`- [ ]`/`[~O]` gom về
plan qua full-id `NNNNNN-NNNN-xxx` ĐẦU TIÊN trên dòng (note "sau
<id-khác>" không tính) hoặc short-name khớp slug folder plan (dòng
phase-lẻ như `trust-harness` **ph-02**). Plan còn dòng không-x nào
thì chưa done: trộn `[x]` + không-x → `in_progress` (một phần xong);
chỉ toàn `[x]` mới là done; chỉ không-x → trạng thái đó. `blocked`
không biểu diễn được trong INDEX → không tính là lệch.
"""
import json, os, re, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANS = os.path.join(ROOT, "plans")
STATUS_FP = os.path.join(PLANS, "status.json")
INDEX_FP = os.path.join(PLANS, "INDEX.md")

STATUSES = ("pending", "in_progress", "done", "blocked", "waiting_owner")
_ID_RE = re.compile(r"\b(\d{6}-\d{4}-[0-9a-z-]+)")
_BOX_RE = re.compile(r"^\s*-\s*\[(x|~| |~O)\]")
_BOX2STATUS = {"x": "done", "~": "in_progress", " ": "pending",
               "~O": "waiting_owner"}


def load_entries(fp=None):
    """status.json → list dict, giữ thứ tự dòng. fp=None resolve
    STATUS_FP lúc call-time — test redirect module-global phải tính
    (audit-7: default-arg bind lúc def-time lách redirect)."""
    fp = fp or STATUS_FP
    out = []
    if not os.path.exists(fp):
        return out
    with open(fp, encoding="utf-8") as f:
        for i, ln in enumerate(f, 1):
            ln = ln.strip()
            if not ln:
                continue
            try:
                e = json.loads(ln)
            except ValueError:
                raise SystemExit(f"status.json dòng {i}: JSON hỏng — {ln[:60]}")
            if not isinstance(e.get("id"), str) or not e["id"]:
                raise SystemExit(f"status.json dòng {i}: thiếu id")
            if e.get("status") not in STATUSES:
                raise SystemExit(
                    f"status.json dòng {i}: status lạ {e.get('status')!r}")
            out.append(e)
    return out


def save_entries(entries, fp=None):
    fp = fp or STATUS_FP
    tmp = fp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    os.replace(tmp, fp)


def plan_folders():
    return sorted(d for d in os.listdir(PLANS)
                  if os.path.exists(os.path.join(PLANS, d, "plan.md")))


def index_expect():
    """INDEX.md → {id: expected_status}. Dòng không-x thắng [x]:
    plan còn bất kỳ dòng việc mở nào thì chưa done. Mỗi dòng chỉ lấy
    full-id ĐẦU TIÊN (id chủ của dòng — note 'sau <id-khác>' không đếm)
    + short-name nào khớp slug của folder plan (dòng phase-lẻ)."""
    marks = {}
    slugs = {}  # short-name → full id (dòng phase chỉ ghi `ten-ngan`)
    for d in plan_folders():
        slug = re.sub(r"^\d{6}-\d{4}-", "", d)
        slugs[slug] = d
    if not os.path.exists(INDEX_FP):
        return {}
    with open(INDEX_FP, encoding="utf-8") as f:
        for ln in f:
            m = _BOX_RE.match(ln)
            if not m:
                continue
            st = _BOX2STATUS[m.group(1)]
            ids = _ID_RE.findall(ln)[:1] or []
            ids += [slugs[s] for s in slugs
                    if re.search(r"(?<![0-9a-z-])" + re.escape(s)
                                 + r"(?![0-9a-z-])", ln)]
            for pid in ids:
                marks.setdefault(pid, set()).add(st)
    expect = {}
    for pid, sts in marks.items():
        open_sts = sts - {"done"}
        if not open_sts:
            expect[pid] = "done"
        elif "done" in sts:
            expect[pid] = "in_progress"   # trộn x + mở → đang dở
        else:
            expect[pid] = sorted(open_sts)[0]
    return expect


def cmd_set(pid, status, gate=None, note=None):
    if status not in STATUSES:
        raise SystemExit(f"status lạ {status!r} — một trong {STATUSES}")
    entries = load_entries()
    for e in entries:
        if e["id"] == pid:
            break
    else:
        e = {"id": pid}
        entries.append(e)
    e["status"] = status
    e["updated"] = datetime.date.today().isoformat()
    if gate is not None:
        e["gate"] = gate
    if note is not None:
        e["note"] = note
    save_entries(entries)
    print(f"{pid} → {status}" + (f" (gate: {gate})" if gate else ""))


def cmd_rm(pid):
    entries = [e for e in load_entries() if e["id"] != pid]
    save_entries(entries)
    print(f"xoá entry {pid}")


def cmd_check():
    entries = load_entries()
    by_id = {e["id"]: e for e in entries}
    expect = index_expect()
    folders = set(plan_folders())
    bad = []
    for pid, exp in expect.items():
        if pid not in folders:
            continue  # id trong INDEX nhưng folder đã xoá (plan xong)
        e = by_id.get(pid)
        if not e:
            bad.append(f"thiếu entry: {pid} (INDEX={exp})")
        elif e["status"] != exp and not (
                e["status"] == "blocked" and exp != "done"):
            # "blocked" không biểu diễn được trong INDEX (không có
            # checkbox tương đương) → chấp nhận trừ khi INDEX bảo done
            bad.append(f"lệch: {pid} INDEX={exp} status.json={e['status']}")
    for d in sorted(folders):
        if d not in by_id:
            bad.append(f"folder chưa có entry: {d}")
        elif d not in expect and by_id[d]["status"] != "done":
            # done + gỡ khỏi INDEX nhưng giữ folder (chưa-commit) = hợp lệ
            bad.append(f"không thấy trong INDEX: {d}")
    for e in entries:
        if e["id"] not in folders:
            bad.append(f"entry mồ côi (folder không còn): {e['id']}")
    if bad:
        for b in bad:
            print("LỆCH — " + b)
        return 1
    print(f"OK — {len(entries)} entry khớp INDEX ({len(folders)} folder)")
    return 0


def cmd_list():
    for e in load_entries():
        gate = f"  gate: {e['gate']}" if e.get("gate") else ""
        note = f"  · {e['note']}" if e.get("note") else ""
        print(f"{e['status']:<14} {e['id']}{gate}{note}")


def main(argv):
    if argv[:1] == ["--set"]:
        if len(argv) < 3:
            raise SystemExit("dùng: --set <id> <status> [--gate ..] [--note ..]")
        gate = note = None
        rest = argv[3:]
        while rest:
            if rest[0] == "--gate" and len(rest) > 1:
                gate = rest[1]; rest = rest[2:]
            elif rest[0] == "--note" and len(rest) > 1:
                note = rest[1]; rest = rest[2:]
            else:
                raise SystemExit(f"tham số lạ: {rest[0]}")
        cmd_set(argv[1], argv[2], gate, note)
        return 0
    if argv[:1] == ["--rm"]:
        if len(argv) != 2:
            raise SystemExit("dùng: --rm <id>")
        cmd_rm(argv[1])
        return 0
    if argv[:1] == ["--check"]:
        return cmd_check()
    if argv:
        raise SystemExit(__doc__)
    cmd_list()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
