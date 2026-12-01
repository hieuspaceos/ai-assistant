# Phase 03 — Checkpoint: cap per-root + cảnh báo scope lớn (cả hai bridge)

## Lý do

`_ckpt_scope()` (.py :364-379, `.ps1` `Get-CkptScope`) = `workspace/` +
**mọi** folder `read-write` trong permissions.json. Hai vấn đề đã
verify:

- **Privacy/disk**: học viên cấp RW `~/Downloads` → mỗi turn copy
  file cá nhân ngoài phạm vi việc vào `.trash/checkpoints/` (tới
  500MB/lượt, 2GB tổng).
- **Latency**: `_checkpoint_begin`/`Invoke-CkptBegin` đồng bộ trong
  `/api/prompt` (.py :3715, .ps1 :2808) — folder lớn = prompt chờ
  chục giây. Đây cũng là cơ chế làm test 54 đỏ (ph-02).

Quyết đã chốt (plan.md mục Quyết định): KHÔNG thu hẹp scope (undo
phải cover folder được cấp RW), KHÔNG async (race "não sửa giữa chụp"
là lý do nó đồng bộ — comment :3716). Thay vào: **cap per-root +
nhìn thấy được**.

## Thiết kế

Hai lớp:

1. **Cap per-root lúc scan** — root ngoài `workspace/` vượt
   `CKPT_ROOT_FILES` (mặc định 5.000 file) hoặc `CKPT_ROOT_BYTES`
   (mặc định 200MB) → bỏ root đó khỏi snapshot:
   - `manifest.json` thêm `skipped_roots: [{path, why, est_files,
     est_bytes}]` — khác `skipped` (file-lẻ) để UI/undo biết đây là
     root nguyên cụm không cover.
   - `Push-Event`/`broadcast` `warn`: *"folder `<tên>` quá lớn nên
     lượt này không có Hoàn tác cho file trong đó — thu hẹp quyền
     hoặc bỏ qua nếu không cần"*.
   - Event `checkpoint` cuối lượt kèm flag `partial: true` — UI có
     thể hiển thị "Hoàn tác (một phần)".
   - Scan vẫn phải ĐẾM trước khi quyết skip → tách `_ckpt_scan` thành
     2 bước: `walk` gom stat rẻ per-root → quyết theo cap → chỉ
     copy/hardlink root đủ nhỏ. Đếm/stat 5k file ~ <1s; phần nặng là
     copy — cap chặn đúng phần nặng.
2. **Cảnh báo lúc grant** — `POST /api/permissions` (`.py` :4314+,
   `.ps1` route tương đương): cấp `read-write` folder có stat vượt
   cap → response kèm `warn` (không chặn grant) → portal hiện
   *"folder này lớn, Hoàn tác sẽ không cover hết"*. Grant `read`
   không cảnh báo (không vào scope chụp).

`workspace/` (MC_DIR) **không cap** — core scope, nhỏ và là của app.

## Thay đổi

### `tools/chat-bridge.py`

- Constants `CKPT_ROOT_FILES`, `CKPT_ROOT_BYTES` (env override
  `TROLY_CKPT_ROOT_FILES`/`_BYTES` cho test).
- `_ckpt_scan()` → tách `_ckpt_walk(root)` trả per-root stat;
  `_ckpt_scan()` trả `(files, skipped_roots)`. `_ckpt_scan` có HAI
  call-site — `_checkpoint_begin` (:466) lẫn `_checkpoint_end` (:521
  — diff cuối lượt phải bỏ qua đúng các root đã skip, kẻo báo
  `deleted` ma); `.ps1` tương tự (`Get-CkptScan` :1710, :1768).
- `_checkpoint_begin`: ghi `skipped_roots` vào manifest + index
  entry + warn event khi root bị bỏ.
- `_checkpoint_end`: event `checkpoint` kèm `partial` khi turn có
  `skipped_roots`.
- `POST /api/permissions`: probe stat folder trước khi lưu grant
  `read-write` → trả `warn` trong response.
- `web/chat.html`/`app.js`: render `warn` đã có sẵn — chỉ thêm text;
  `checkpoint` event đọc `partial` nếu UI muốn gắn nhãn.

### `tools/chat-bridge.ps1`

- `$script:CkptRootFiles`, `$script:CkptRootBytes` + env override.
- `Get-CkptScan` tách walk-per-root tương tự; `Invoke-CkptBegin` ghi
  `skipped_roots` + `Push-Event` warn; `Invoke-CkptEnd` kèm `partial`.
- Route `/api/permissions`: probe + warn parity.

## Bẫy đã biết

- **Fail-open giữ nguyên** — `_checkpoint_begin`/`Invoke-CkptBegin`
  bọc `try` rỗng; cap là cơ chế bình thường của scan, không được
  phá fail-open.
- `skipped_roots` là field MỚI trong manifest/index → undo code đọc
  manifest cũ phải bỏ qua field lạ (json ignore unknown — verify
  `_ckpt_*`/`Get-Ckpt*` đọc `files`/`skipped` không crash khi thiếu).
- Grant `read` KHÔNG cảnh báo — folder `read` không vào `_ckpt_scope`.
- Turn cap 500MB / file cap 50MB giữ nguyên — cap per-root là NẮP
  THÊM ở granularity root, không thay.
- Đếm per-root trước khi quyết = 1 walk stat; không copy khi skip —
  đừng merge hai bước kẻo copy rồi mới phát hiện vượt.

## Test

- `test-checkpoint.py` mở rộng: wd có folder RW giả >`CKPT_ROOT_FILES`
  (env hạ xuống ~5 file) → snapshot sau prompt chứa `skipped_roots` +
  warn event + undo vẫn trả file workspace bình thường.
- `test-bridges.py`: POST `/api/permissions` grant RW folder lớn giả →
  response có `warn`; grant `read` → không warn.
- Parity constants `.py ↔ .ps1` (số cap bằng nhau) — đưa vào bộ
  static-check của ph-04.
- Hồi quy: suite `test-checkpoint.py` hiện hữu phải xanh (field mới
  không phá undo).
