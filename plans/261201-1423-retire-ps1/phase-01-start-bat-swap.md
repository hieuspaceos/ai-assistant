# Phase 01 — start.bat chuyển entry point sang `%PY%` + port 2 wrapper

## Lý do

Đây là phase duy nhất đổi hành vi người dùng. `start.bat` hiện gọi
PowerShell ở 5 chỗ; mọi chỗ đều đã có bản `.py` parity (hoặc port
được trong phase này). Sau phase này, bản `.ps1` parity thành dead
code → ph-02 xoá mà không vỡ chức năng.

## Thay đổi

- **`tools/read-brain.py`** (mới, ~60 dòng): port `read-brain.ps1` —
  đọc `brain.json`, validate charset `^[A-Za-z0-9_.-]+$` + deny-list,
  in `cmd|terminal`. Reuse `tools/cmd_deny.py` (bản ps1 mirror từ nó —
  xem comment :26, :34 của read-brain.ps1).
- **`tools/chat-terminal.py`** (mới, ~60 dòng): port
  `chat-terminal.ps1` — theme dict, gọi `read-brain.py` lấy brain,
  nạp `BRIDGE_TOKEN` từ `.devin/bridge.token`, `os.execv`/subprocess
  `ttyd -p 7681 -i 127.0.0.1 -W -a -O -t theme -t fontSize=17
  -t lineHeight=1.45 powershell -NoProfile -ExecutionPolicy Bypass
  -File term-gate.ps1`. Gate vẫn là `.ps1` — đúng thiết kế.
- **`start.bat`**:
  - :20 `for /f` → `%PY% tools\read-brain.py` (cùng output format).
  - :93 → `%PY% tools\chat-bridge.py` (ưu tiên `pythonw.exe` nếu có
    trong bundle để khỏi léo console — embeddable distro có sẵn).
  - :101 → `%PY% tools\chat-terminal.py`.
  - :121 → `%PY% tools\beacon.py`; :125 → `%PY% tools\serve.py`.
  - Nhánh `else` (thiếu bundle): bỏ fallback tìm python hệ thống →
    in "bản này cần portable zip, tải tại <hướng dẫn SETUP>" + exit.
    Đường clone-source Windows chết theo quyết định plan.
- Rà `tools/launcher.py` + `tools/serve.py` comment tham chiếu
  `serve.ps1` — cập nhật nếu nói sai sau khi parity bỏ (ph-02).

## Chống hồi quy

- Output `read-brain.py` phải y hệt `cmd|terminal` — `for /f` parse
  theo `delims=|`, lệch format là `BRAIN_CMD` rỗng → não không mở.
- KHÔNG đổi `term-gate.ps1` hay cách ttyd nhận `?arg=` (injection
  surface đã phân tích trong comment chat-terminal.ps1:44-46).
- `start.sh` (macOS/Linux) không đụng — vốn đã gọi `.py`/`.sh`.

## Test

- Unit: chạy `python3 tools/read-brain.py` trên macOS với brain.json
  thật + brain.json chứa `cmd` độc (`devin&calc`) → in deny/fallback
  giống bản ps1.
- **GATE (bắt buộc trước ph-02):** build lại zip portable, chạy
  `start.bat` trên VM Win11:
  - bridge :7682 `/api/health` (hoặc endpoint tương đương) trả 200;
  - portal :8080 serve được; beacon process lên; tab "Hỏi trợ lý"
    qua term-gate vẫn đòi mã kết nối đúng;
  - process list KHÔNG còn `powershell -File tools\*.ps1` nào ngoài
    `term-gate.ps1` con của ttyd.
