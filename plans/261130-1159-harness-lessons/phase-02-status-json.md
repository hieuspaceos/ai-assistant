# Phase 02 — `plans/status.json`: trạng thái plan dạng máy đọc

## Lý do

Anthropic nhận ra sau nhiều thử nghiệm: model **ít tự ý sửa file
JSON hơn Markdown** — feature list của họ ép dùng JSON
(`{"passes": false}`) vì bản Markdown bị agent viết lại lung
tung. INDEX.md của ta là Markdown với checkbox `[ ]`/`[~]`/`[x]`
do chính agent tự sửa mỗi khi làm — đúng kiểu file dễ bị tick
bừa hoặc sửa nhầm dòng.

Tách hai vai trò: **status.json = nguồn sự thật cho máy**
(agent + tool đọc/ghi), **INDEX.md = bảng cho người đọc**. Hai
bản có thể lệch → kèm checker bắt lệch.

## Thay đổi

- `plans/status.json` — một entry/plan-folder, một dòng/entry:

  ```json
  {"id":"261127-1900-consent-learns","status":"in_progress",
   "gate":"ph-04 trust-tier","updated":"2026-11-30"}
  ```

  `status` ∈ `pending | in_progress | done | blocked |
  waiting_owner`. Phase-lẻ trong INDEX (vd `no-llm-macro
  ph-02`, `trust-harness ph-04`) gom vào field `gate`/`note`
  của entry plan cha — không tạo entry riêng.

- `tools/plan_status.py` — stdlib, ba lệnh:
  - `--set <id> <status> [--gate "..."]` — ghi entry + `updated`.
  - `--check` — so INDEX.md: mọi `- [x]` mà status≠done (hoặc
    ngược lại) → báo dòng lệch; mọi folder `plans/*/plan.md`
    thiếu entry → báo thiếu.
  - không-arg — in bảng ngắn (tiện ritual ph-01 đọc nhanh).

- AGENTS.md (trong ritual của ph-01): "tick INDEX luôn kèm
  `python3 tools/plan_status.py --set ...` — hai bản không lệch."

- `tests/test-plan-status.py` — stdlib smoke: status.json parse
  được, mọi `id` có folder `plans/<id>/plan.md` tồn tại, enum
  hợp lệ.

## Chống hồi quy

- File mới + tool mới — không đụng chat-bridge → không cần
  quyết ps1 (không có endpoint/logic bridge), không
  replay-filter.
- INDEX.md giữ nguyên format checkbox — người đọc không đổi
  thói quen; checker chỉ BÁO lệch, không tự sửa INDEX.
- status.json nằm trong `plans/` — vùng write sẵn có, không
  mở quyền mới.

## Test

- Tạo status.json từ INDEX hiện tại (13 entry) → `--check`
  pass sạch.
- `--set` một plan sang `in_progress` mà chưa sửa INDEX →
  `--check` báo đúng 1 dòng lệch.
- Xoá một folder plan (đã xong) → `--check` báo entry mồ côi.
