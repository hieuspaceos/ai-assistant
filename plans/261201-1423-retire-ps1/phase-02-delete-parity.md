# Phase 02 — Xoá 4 file parity `.ps1` + quét tham chiếu sót

## Lý do

Sau ph-01 + GATE VM, 4 file này không còn caller nào. Giữ lại = quy
tắc "endpoint mới phải port ps1" vẫn ngầm sống và drift tiếp tục.

## Thay đổi

- `git rm tools/chat-bridge.ps1 tools/beacon.ps1 tools/serve.ps1
  tools/install-brain.ps1` (~5.000 dòng).
- **Phân biệt `deploy/install-brain.ps1`** — file riêng, thuộc đường
  install cũ; KHÔNG xoá ở đây, quyết ở ph-04.
- Quét sót trước khi xoá: `git grep -n "chat-bridge.ps1\|beacon.ps1\|
  serve.ps1\|install-brain.ps1" -- ':!tools/*.ps1'` — mọi hit trong
  `.py`/`.bat`/`.yml`/`.md` phải được sửa hoặc ghi nhận chủ đích.
- Dọn comment trong `chat-bridge.py` nhắc parity ps1: :282-301
  (compat file do ps1 tạo — **giữ hành vi BOM**, chỉ sửa lời),
  :2102 `PY_ONLY_OK`, :3027, :3447, :4110.
- `tools/gen-sandbox.py:17` nhắc `setup-agent-user.ps1` — file đó
  GIỮ, comment đúng, không đổi.

## Chống hồi quy

- Checklist giữ-lại (phải còn sau khi xoá): `term-gate.ps1`,
  `term-gate.cmd`, `term-gate.sh`, `setup-agent-user.ps1`,
  `deploy/install.ps1`, `deploy/install-brain.ps1`,
  `tests/test-agent-spawn.ps1`, `tests/fixtures/fakebrain-sleep.ps1`.
- `git grep -c "ps1" tools/chat-bridge.py` sau phase chỉ còn
  `term-gate.ps1` (:3447) + comment BOM hợp lệ.

## Test

- `python3 -c "import tools.chat-bridge"` style import-check không
  cần — không code Python nào import ps1. Chỉ cần suite test xanh
  (ph-03 chạy full).
- Verify nhanh trên macOS: `bash start.sh` vẫn boot bình thường
  (không liên quan nhưng xác nhận không sơ ý đụng shared path).
