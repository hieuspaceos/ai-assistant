---
phase: 01
title: "Shortcut Start Menu/Desktop + autostart HKCU Run"
status: pending
gate: "VM Win11: sau 1 lần chạy start.bat → có .lnk trong Start Menu + Desktop, Run key đúng target; double-click .lnk boot được portal"
---

# Phase 01 — `tools/win_integrate.py`: shortcut + autostart

## Việc

- **`tools/win_integrate.py`** (module mới, stdlib-only, chạy được cả
  import lẫn `python win_integrate.py <cmd>`):
  - `ensure(app_dir)` — idempotent:
    - Start Menu: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\
      Trợ Lý AI.lnk` → target `start.bat` (working dir = app dir).
    - Desktop: `Trợ Lý AI.lnk` tương tự.
    - Icon: trỏ `web\troly.ico` (xem mục "Icon" dưới).
  - `autostart on|off|status` — HKCU
    `\Software\Microsoft\Windows\CurrentVersion\Run`, value `TroLyAI`
    = `wscript.exe <app>\tools\troly-run.vbs` (launcher ẩn — không
    console flash) hoặc `start.bat` nếu ph-01 chọn đường hiện.
  - `uninstall` — xoá cả 3 (dùng lại trong ph-03).
  - Tất cả HKCU + file user-owned → **không admin**.
- **`.lnk` cách tạo**: hai lựa chọn, quyết khi code:
  - A) `powershell -c "(New-Object -COM WScript.Shell).CreateShortcut(...)"`
    — setup-time, chấp nhận được theo quy tắc "ps1 chỉ chỗ bắt buộc"
    (shortcut không tạo được bằng batch).
  - B) Ghi binary `.lnk` format trực tiếp (shell link header +
    linkinfo + stringdata) — zero-ps1, ~150 dòng struct packing.
    Khuyến nghị B nếu effort chấp nhận được: sạch hơn, không spawn
    process.
- **start.bat**: thêm `%PY% tools\win_integrate.py ensure` trước khi
  mở bridge (vài ms, lỗi → warn không chết boot).
- **Autostart toggle trong portal**: Settings ⚙ → checkbox "Mở cùng
  Windows" → endpoint `/api/win-integrate` (gate_local, POST chỉ
  `{"autostart": true|false}` → gọi `win_integrate.autostart`).
  Đọc code endpoint settings sẵn có trong chat-bridge.py để gắn vào
  đúng pattern; default **on** lần ensure đầu (ghi rõ trong onboarding
  text).
- **Icon `.ico`**: kiểm `site/`/`web/` có favicon/logo nào convert
  được không; nếu chưa có, tạo `web/troly.ico` đơn giản (Pillow
  trong bundled python, hoặc file .ico tĩnh 16/32/48px commit sẵn).
- **`troly-run.vbs`** (nếu chọn launcher ẩn): 3 dòng `CreateObject(
  "Wscript.Shell").Run "start.bat", 0, False` — autostart không bật
  console.

## Test

- Unit (chạy được trên macOS): `win_integrate.py` chia layer —
  phần sinh path/nội dung .lnk/args `reg` test được mà không cần
  Windows (dry-run print); phần `winreg`/`subprocess` guard bởi
  `sys.platform == "win32"`.
- `test-distribution.py`: thêm assert `tools/win_integrate.py` có
  trong release payload (check CODE_FILES của launcher/copy list).
- GATE VM (`vmgate3.ps1` hoặc tay): boot `start.bat` → kiểm
  `shell:startup`/Start Menu có `.lnk`, `reg query` Run key, tắt →
  bật lại bằng double-click .lnk → portal lên.

## Chống hồi quy

- `ensure` chạy lại N lần → chỉ 1 .lnk/1 key (ghi đè, không append).
- Xoá .lnk user tự xoá thì ensure tạo lại — đúng ý muốn "sửa" nhưng
  phải tôn trọng nếu user tắt autostart (flag riêng, không suy từ
  file thiếu).
- Path có dấu/space (Trợ Lý, `C:\TroLyAI`) — quote đúng trong .lnk
  và reg.
