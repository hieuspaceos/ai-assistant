---
phase: 01
title: "Shortcut Start Menu/Desktop + autostart Startup-folder"
status: in_progress
gate: "VM Win11: sau 1 lần chạy start.bat → có .lnk trong Start Menu + Desktop, Startup .lnk đúng target; double-click .lnk boot được portal"
---

# Phase 01 — `tools/win_integrate.py`: shortcut + autostart

## Việc

- **`tools/win_integrate.py`** (module mới, stdlib-only, chạy được cả
  import lẫn `python win_integrate.py <cmd>`):
  - `ensure(app_dir)` — idempotent:
    - Start Menu: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\
      Trợ Lý AI\Trợ Lý AI.lnk` → target `start.bat` (working dir =
      app dir), `ShowCommand=7` (SW_SHOWMINNOACTIVE — console bat mở
      minimized, không flash giữa màn hình).
    - Desktop: `Trợ Lý AI.lnk` tương tự.
    - Autostart: `Trợ Lý AI.lnk` trong
      `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` —
      **chỉ tạo khi `workspace/config.json` không có
      `autostart:false`** (config là source of truth; ensure không
      đè quyết định user).
    - Icon: trỏ `web\troly.ico` (xem mục "Icon" dưới).
  - `autostart on|off|status` — tạo/xoá Startup .lnk + ghi
    `config.json` (gọi từ `_h_config`).
  - `uninstall` — xoá cả 3 .lnk + entry Uninstall registry (ph-03).
  - Tất cả HKCU + file user-owned → **không admin**.
- **`.lnk` cách tạo**: hai lựa chọn, quyết khi code:
  - A) `powershell -c "(New-Object -COM WScript.Shell).CreateShortcut(...)"`
    — setup-time, chấp nhận được theo quy tắc "ps1 chỉ chỗ bắt buộc"
    (shortcut không tạo được bằng batch). ShowCommand set qua cùng
    COM object.
  - B) Ghi binary `.lnk` format trực tiếp (shell link header +
    linkinfo + stringdata) — zero-ps1, ~150 dòng struct packing.
    Khuyến nghị B nếu effort chấp nhận được: sạch hơn, không spawn
    process.
- **start.bat**: thêm `%PY% tools\win_integrate.py ensure` SAU
  `apply-update.py` (code mới nhất), trước khi mở bridge (vài ms,
  lỗi → warn không chết boot). Nhánh "đang chạy sẵn" thoát sớm —
  không cần ensure lại.
- **Autostart toggle trong portal**: KHÔNG endpoint mới — thêm key
  `autostart` vào whitelist của `_h_config` (`/api/config`, y hệt
  `terminal`): `patch["autostart"]=bool(...)` → `save_json` +
  `win_integrate.autostart("on"|"off")`. Settings ⚙ thêm checkbox
  "Mở cùng Windows" gọi `/api/config` sẵn có.
- **Icon `.ico`**: Pillow KHÔNG có trong bundle → commit sẵn
  `web/troly.ico`. Sinh bằng script nhỏ: `.ico` header + nhúng PNG
  payload (Vista+ hiểu PNG-in-ICO) từ `extension/icon48.png` —
  ~20 dòng struct, chạy một lần trên máy dev, commit binary.

## Test

- Unit (chạy được trên macOS): `win_integrate.py` chia layer —
  phần sinh path/nội dung .lnk/args `reg` test được mà không cần
  Windows (dry-run print); phần `winreg`/`subprocess` guard bởi
  `sys.platform == "win32"`. Test `config.json autostart:false` →
  ensure KHÔNG tạo Startup lnk.
- Ship check: `tools/`+`web/` đã nằm trong `ALLOW_DIRS` của
  `update.py` + `CODE_DIRS` của launcher → `win_integrate.py` +
  `troly.ico` tự được ship — không cần sửa copy list.
- GATE VM (`vmgate3.ps1` hoặc tay): boot `start.bat` → kiểm
  `shell:startup`/Start Menu/Desktop có `.lnk`, tắt → bật lại bằng
  double-click .lnk → portal lên; toggle autostart off trong
  Settings → Startup lnk biến mất + boot lại không tái tạo.

## Chống hồi quy

- `ensure` chạy lại N lần → chỉ 1 .lnk/1 key (ghi đè, không append).
- Xoá .lnk user tự xoá thì ensure tạo lại — đúng ý muốn "sửa" nhưng
  phải tôn trọng nếu user tắt autostart (flag riêng, không suy từ
  file thiếu).
- Path có dấu/space (Trợ Lý, `C:\TroLyAI`) — quote đúng trong .lnk
  và reg.
