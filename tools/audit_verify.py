#!/usr/bin/env python3
"""audit_verify.py — verify consents.jsonl hash-chain OFFLINE
(harness-lessons ph-04). Stdlib-only, không đụng bridge đang chạy.

Mỗi dòng chained có seq + prev = sha256(bytes-dòng-trước). Dòng
thiếu seq là legacy (unchained) — dòng sau nó lại là genesis
(seq 0, prev null). consents.jsonl.head {seq,hash} do writer ghi →
phát hiện file bị cắt đuôi (truncated).

  python3 tools/audit_verify.py [file]          báo cáo text
  python3 tools/audit_verify.py --export out.json [file]

Exit 0 = chain OK (kể cả truncated-cảnh-báo vẫn exit 1 — sổ đã bị
đụng); file không tồn tại → exit 0, "0 entries"."""
import hashlib, json, os, sys

DEFAULT_FP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    ".logs", "consents.jsonl")


def verify(fp):
    """Trả dict {entries, chained, legacy, breaks:[], last_seq,
    head_hash, truncated}. breaks != [] hoặc truncated → sổ bị đụng."""
    out = {"entries": 0, "chained": 0, "legacy": 0, "breaks": [],
           "last_seq": None, "head_hash": None, "truncated": False}
    try:
        with open(fp, "rb") as f:
            lines = [l for l in f.read().split(b"\n") if l.strip()]
    except OSError:
        return out
    out["entries"] = len(lines)
    prev_bytes = prev_seq = None
    prev_chained = False
    last_seq = last_hash = None
    for i, lb in enumerate(lines):
        if i == 0 and lb.startswith(b"\xef\xbb\xbf"):
            lb = lb[3:]              # BOM — không tham gia hash
        try:
            row = json.loads(lb)
        except ValueError:
            out["breaks"].append(f"dòng {i+1}: JSON hỏng — chuỗi đứt")
            prev_bytes, prev_seq, prev_chained = lb, None, False
            continue
        seq = row.get("seq")
        if not isinstance(seq, int) or "prev" not in row:
            out["legacy"] += 1       # dòng cũ từ trước hash-chain
            prev_bytes, prev_seq, prev_chained = lb, None, False
            continue
        out["chained"] += 1
        if row["prev"] is None:
            if prev_chained:         # genesis giữa chuỗi = dấu hiệu sửa
                out["breaks"].append(
                    f"seq {seq} (dòng {i+1}): prev=null giữa chuỗi")
        else:
            exp = hashlib.sha256(prev_bytes).hexdigest() \
                if prev_bytes is not None else None
            if row["prev"] != exp:
                out["breaks"].append(
                    f"seq {seq} (dòng {i+1}): prev {row['prev']} "
                    f"!= expected {exp}")
            if prev_seq is not None and seq != prev_seq + 1:
                out["breaks"].append(
                    f"seq {seq} (dòng {i+1}): nhảy seq từ {prev_seq} "
                    f"— có thể đã xoá dòng")
        prev_bytes, prev_seq, prev_chained = lb, seq, True
        last_seq, last_hash = seq, hashlib.sha256(lb).hexdigest()
    out["last_seq"] = last_seq
    out["head_hash"] = last_hash
    # head file = commit của cả sổ do writer ghi mỗi lần append —
    # file kết thúc sớm hơn head nghĩa là đuôi đã bị cắt.
    try:
        with open(fp + ".head", encoding="utf-8-sig") as f:  # sig: chịu
            # được cả file do writer cũ ghi kèm BOM
            head = json.load(f)
        if isinstance(head.get("seq"), int) and (
                last_seq is None or last_seq < head["seq"]
                or (last_seq == head["seq"]
                    and last_hash != head.get("hash"))):
            out["truncated"] = True
    except (OSError, ValueError):
        pass
    return out


def report(fp, r):
    lines = []
    if r["entries"] == 0:
        lines.append("0 entries")
    else:
        if r["legacy"]:
            lines.append(f"{r['legacy']} legacy entries unchained + "
                         f"{r['chained']} chained")
        else:
            lines.append(f"{r['chained']} chained entries")
        if r["breaks"]:
            for b in r["breaks"]:
                lines.append("BREAK — " + b)
        elif r["truncated"]:
            lines.append("chain OK nhưng TRUNCATED — file kết thúc "
                         "sớm hơn head (đuôi đã bị cắt)")
        else:
            lines.append(f"chain OK, {r['chained']} entries"
                         + (f" (head seq {r['last_seq']})"
                            if r["last_seq"] is not None else ""))
    return "\n".join(lines)


def main(argv):
    export = None
    if argv[:1] == ["--export"]:
        if len(argv) < 2:
            raise SystemExit("dùng: --export <file> [consents.jsonl]")
        export = argv[1]
        argv = argv[2:]
    fp = argv[0] if argv else DEFAULT_FP
    r = verify(fp)
    if export:
        with open(export, "w", encoding="utf-8") as f:
            json.dump({"entries": r["entries"], "chained": r["chained"],
                       "legacy": r["legacy"], "ok": not r["breaks"]
                       and not r["truncated"],
                       "first_break": r["breaks"][0] if r["breaks"] else None,
                       "truncated": r["truncated"],
                       "head_hash": r["head_hash"],
                       "last_seq": r["last_seq"]}, f,
                      ensure_ascii=False, indent=1)
    print(report(fp, r))
    return 0 if not r["breaks"] and not r["truncated"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
