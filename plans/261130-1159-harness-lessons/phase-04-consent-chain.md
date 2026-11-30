# Phase 04 — Consent ledger hash-chain: nhật ký duyệt chống sửa-lùi

## Lý do

arXiv 2608.23953 (giải phẫu source 3 harness đối lập) chỉ ra
điểm trống duy nhất của toàn ngành — và 2609.00006 mở rộng ra
11 harness vẫn vắng: **không runtime nào có record tamper-evident
để bên thứ ba kiểm chứng mà không phải tin vào runtime**
("external verifiability"). Ai sửa `consents.jsonl` sau khi duyệt
thì không ai biết.

Ta đã có sẵn nền: `.logs/consents.jsonl` (consent-harden ph-04,
ghi append ở cả `chat-bridge.py` lẫn `.ps1`), `ed25519.py`,
beacon/collector cho fleet. Thêm hash-chain là có **audit trail
chống sửa đổi** — điểm bán B2B rất mạnh: công ty chứng minh được
"nhân viên X đã duyệt việc Y lúc Z, sổ không ai sửa được". Và là
thứ Claude Code/Codex chưa có.

## Thay đổi

- Mỗi dòng `consents.jsonl` thêm hai field:
  - `seq` — số thứ tự tăng dần (0,1,2...).
  - `prev` — `sha256(bytes-dòng-trước)` hex; dòng đầu file
    `prev: null`.
- Writer (`chat-bridge.py:249` append path): giữ `last_hash` +
  `last_seq` trong memory; lúc boot đọc file 1 lần rebuild —
  mỗi lần ghi là O(1), không đọc tail.
- `tools/audit_verify.py` — stdlib, offline:
  - không-arg: đọc toàn file, re-hash từng dòng, báo dòng đầu
    vỡ chuỗi (`expected prev X, got Y`) + tổng số dòng; pass →
    in "chain OK, N entries".
  - `--export <file>`: xuất báo cáo JSON `{entries, ok,
    first_break_seq, head_hash}` — `head_hash` là hash dòng cuối
    (commit của cả sổ, dùng pin ở collector/sau này).
- ps1: port tương đương vào `chat-bridge.ps1` — **khai port,
  KHÔNG `PY_ONLY_OK`** (audit là tính năng safety, parity tests
  đã có sẵn pattern `.py↔.ps1`). Cùng format sha256(line_bytes)
  + seq để hai bên viết chuỗi giống hệt khi cùng chuỗi entries.

## Chống hồi quy

- **Chỉ append field — consumer cũ phải bỏ qua field lạ.** Mọi
  chỗ đọc consents.jsonl (nhật ký duyệt UI, doctor) đọc JSON
  per-line nên field mới vô hại — verify trước khi land.
- **Verify offline, KHÔNG fail-closed trong hot path.** Chain
  vỡ chỉ báo qua `audit_verify.py`/doctor — nếu chặn ghi thì
  một dòng lỗi = brick app. Tamper-evident ≠ tamper-proof; mục
  tiêu là *phát hiện* sửa, không phải cấm sửa.
- File có sẵn từ trước (entries không seq/prev) → coi dòng đầu
  có `seq` là genesis của chuỗi mới; `audit_verify.py` báo rõ
  "N legacy entries unchained + M chained".
- **Rebase trên consent-learns** nếu phase đó đổi write-path
  consents.jsonl (INDEX đang ở ph-04 trust-tier — check diff
  trước khi code).
- Không đụng bypass precedence (quy tắc #4) — phase này chỉ ghi
  log, không quyết quyền.

## Test

- Ghi 5 entries → `audit_verify.py` → "chain OK, 5".
- Sửa nội dung 1 dòng giữa → verify chỉ đúng `first_break_seq`.
- Xoá 2 dòng cuối → báo "chain OK nhưng truncated (head_seq=N
  nhưng file kết thúc sớm)" — tức `last_seq` memory > head.
- Parity: cho cùng chuỗi entries, writer .py và .ps1 sinh cùng
  `seq`/`prev` — test trong `tests/test-*` như parity hiện có.
