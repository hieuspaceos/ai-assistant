# Phase 02 — start.bat chuyển entry point sang `%PY%` + port wrapper

## Lý do

Đây là phase đổi hành vi người dùng. Sau ph-01 (sandbox đã có trên
`.py`), `start.bat` chuyển mọi spawn sang Python bundle. Bản `.ps1`
parity thành dead code → ph-03 xoá mà không vỡ chức năng.

**start.bat gọi powershell ở 7 chỗ, không phải 5:**

| Dòng | Gọi | Port |
|---|---|---|
| :20 | `read-brain.ps1` (file) | `read-brain.py` mới |
| :54 | inline `-Command` RNG sinh `bridge.token` | `%PY% -c` (secrets/token_hex) |
| :89 | inline `-Command` `ConvertFrom-Json` đọc `config.json` | `%PY% -c` (json.load) |
| :93 | `chat-bridge.ps1` | `chat-bridge.py` |
| :101 | `chat-terminal.ps1` | `chat-terminal.py` mới |
| :121 | `beacon.ps1` | `beacon.py` |
| :125 | `serve.ps1` | `serve.py` |

## Thay đổi

- **`tools/read-brain.py`** (mới, ~60 dòng): port `read-brain.ps1` —
  đọc `brain.json`, validate charset `^[A-Za-z0-9_.-]+$` + deny-list,
  in `cmd|terminal`. Reuse `tools/cmd_deny.py` (bản ps1 vốn mirror từ
  nó — comment :26, :34 của read-brain.ps1).
- **`tools/chat-terminal.py`** (mới, ~60 dòng): port
  `chat-terminal.ps1` — theme dict, gọi `read-brain.py` lấy brain,
  nạp `BRIDGE_TOKEN` từ `.devin/bridge.token`, spawn `ttyd -p 7681
  -i 127.0.0.1 -W -a -O -t theme -t fontSize=17 -t lineHeight=1.45
  powershell -NoProfile -ExecutionPolicy Bypass -File term-gate.ps1`.
  **Gate vẫn là `.ps1`** — đúng thiết kế (argv an toàn, xem comment
  chat-terminal.ps1:44-46).
- **`start.bat`**:
  - :20 `for /f` → `%PY% tools\read-brain.py` (cùng format `cmd|terminal`).
  - :54 sinh token → `%PY% -c "import secrets,pathlib;
    pathlib.Path('.devin/bridge.token').write_text(secrets.token_hex(24))"`
    (bỏ luôn đoạn workaround .NET 5.1/7 ở :52-54).
  - :89 đọc `terminal` từ config → `%PY% -c` in `true/false`.
  - :93/:121/:125 → `%PY% tools\<name>.py`; :101 →
    `%PY% tools\chat-terminal.py`. Ưu tiên `pythonw.exe` cùng PYDIR
    cho các server nền (embeddable có sẵn, đã ký PSF) — khỏi léo
    console kể cả khi `start /min` chậm.
  - Nhánh `else` thiếu bundle (:71-76): bỏ fallback tìm python hệ
    thống → in "bản này cần portable zip" + hướng dẫn SETUP + exit.
    Đường clone-source Windows chết theo quyết định plan; mọi
    `if defined PY` phía sau (apply-update, ext-bridge, update,
    doctor) gọn thành unconditional.
- Rà comment `serve.py:4`, `serve.py:146` nhắc `serve.ps1` — sửa lời
  sau khi parity bỏ (ph-03).

## Phạm vi — PowerShell KHÔNG biến mất

Mục tiêu là hết **file parity**, không phải zero powershell. Giữ/cho
phép còn: `term-gate.ps1` (ttyd spawn — bắt buộc ps1), `term-gate.cmd`
(forward), `setup-agent-user.ps1`, `deploy/*.ps1`, `powershell -STA`
cho FolderBrowserDialog trong `chat-bridge.py:3138` (folder-picker OS).

## Chống hồi quy

- Output `read-brain.py` y hệt `cmd|terminal` — `for /f` parse theo
  `delims=|`; lệch format → `BRAIN_CMD` rỗng → não không mở.
- Token rotate vẫn xảy ra TRƯỚC khi launch process (race comment
  :49-51 giữ nguyên ý nghĩa).
- KHÔNG đổi `term-gate.ps1` hay cách ttyd nhận `?arg=`.
- `start.sh` (macOS/Linux) không đụng.

## Test

- **GATE PASS 01-12 (VM win11-test):** `vmgate2.ps1` boot
  `start.bat` thật trên bản portable — bridge :7682 OK
  (`chat-bridge.py` qua `pythonw`), portal mở qua CẢ
  `127.0.0.1:8080` lẫn `localhost:8080` (serve.py đã bind thêm
  `::1`), não `fakebrain.exe` chạy dưới `troly-agent` (sandbox
  ctypes ph-01 vẫn giữ), 0 process `powershell -File tools\*.ps1`
  parity. Lưu ý phát hiện: listener `HttpListener` (ps1) hiện
  `OwningProcess=4` — kill theo port không chết được ps1 bridge.
- Unit trên macOS: `python3 tools/read-brain.py` với brain.json thật
  + brain chứa `cmd` độc (`devin&calc`) → output/deny giống bản ps1.
- **GATE (bắt buộc trước ph-03):** build zip portable, `start.bat`
  trên VM Win11:
  - bridge :7682 `/api/health` 200; portal :8080 mở; beacon lên; tab
    "Hỏi trợ lý" qua term-gate vẫn đòi mã kết nối;
  - não vẫn chạy dưới `troly-agent` (ph-01) — process list kiểm cả
    username, không chỉ process tồn tại;
  - **portal mở qua `localhost`**: `serve.py` chỉ bind `127.0.0.1`
    còn `serve.ps1` đăng ký 2 prefix qua http.sys (`localhost` +
    `127.0.0.1` — serve.ps1:51-52). Win11 resolve `localhost`→`::1`
    trước: nếu portal không mở, bind thêm `::1` trong serve.py hoặc
    start.bat mở `http://127.0.0.1:8080/...`;
  - không còn `powershell -File tools\*.ps1` nào ngoài `term-gate.ps1`
    con của ttyd.
