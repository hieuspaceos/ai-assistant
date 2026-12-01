# Phase 03 — Xoá 4 file parity `.ps1` + quét tham chiếu sót

## Lý do

Sau ph-01 (sandbox trên .py) + ph-02 (start.bat → %PY%) + GATE VM,
4 file này không còn caller. Giữ lại = quy tắc "endpoint mới phải
port ps1" vẫn ngầm sống và drift tiếp tục.

## Thay đổi

- `git rm tools/chat-bridge.ps1 tools/beacon.ps1 tools/serve.ps1
  tools/install-brain.ps1` (~5.000 dòng). Lưu ý `chat-bridge.ps1`
  mang theo khối C# AgentSpawn — code đó giờ sống ở ctypes trong
  `.py` (ph-01); `test-agent-spawn.ps1` đang trích C# từ file này →
  rewrite nằm ở ph-04, chấp nhận test đỏ tạm giữa hai phase hoặc
  gộp ph-03+04 trong một PR.
- **Phân biệt `deploy/install-brain.ps1`** — file riêng, đường
  install cũ; KHÔNG xoá ở đây, quyết ở ph-05.
- Quét sót trước khi xoá: `git grep -n "chat-bridge.ps1\|beacon.ps1\|
  serve.ps1\|install-brain.ps1" -- ':!tools/*.ps1'` — mọi hit trong
  `.py`/`.bat`/`.cmd`/`.yml`/`.md` sửa hoặc ghi nhận chủ đích. Đã
  biết: `tests/test-agent-spawn.ps1` (ph-04), `scripts/
  build-release.sh:56` (exclude `beacon.ps1.bak` — stale, dọn),
  `start.bat` (ph-02 xử lý).
- Dọn comment trong `chat-bridge.py` nhắc parity ps1: :282-301
  (compat file do ps1 tạo — **giữ hành vi BOM**, chỉ sửa lời),
  :2102 `PY_ONLY_OK`, :3027, :3447, :4110.
- `tools/gen-sandbox.py:17` nhắc `setup-agent-user.ps1` — file GIỮ,
  comment đúng, không đổi.

## Chống hồi quy

- **`tools/term-gate.cmd` là file chết** — `term-gate.ps1:1` tự ghi
  "THAY term-gate.cmd"; không caller nào invoke nó (chỉ được nhắc
  trong comment read-brain.ps1:5, chat-bridge.ps1:182). `git rm`
  luôn — forward-only 9 dòng không đáng giữ.
- Checklist giữ-lại (phải còn sau khi xoá): `term-gate.ps1`,
  `term-gate.sh`, `setup-agent-user.ps1`,
  `deploy/install.ps1`, `deploy/install-brain.ps1`,
  `tests/fixtures/fakebrain-sleep.ps1`, `tests/test-agent-spawn.*`
  (bản rewrite ở ph-04).
- `git grep -n "ps1\|powershell" tools/*.py` sau phase chỉ còn:
  `term-gate.ps1` spawn (:3447 + launcher.py:301), folder-picker
  `powershell -STA` (:3138), comment BOM hợp lệ.

## Test

- Suite test xanh (ph-04 chạy full; riêng parity-tests đã xoá không
  chạy được nữa — expected).
- `bash start.sh` trên macOS vẫn boot bình thường.
