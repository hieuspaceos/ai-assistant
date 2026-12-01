---
phase: 02
title: "Icon khay hệ thống — tools/tray.py ctypes Shell_NotifyIconW"
status: pending
gate: "VM Win11: icon 'Trợ Lý AI' hiện trong khay sau boot; menu chuột phải: Mở → portal đúng token; Thoát → bridge+ttyd+ext-bridge chết sạch"
---

# Phase 02 — Tray icon (ctypes, zero dependency)

## Việc

- **`tools/tray.py`** (~250-350 dòng, ctypes thuần — khớp tinh thần
  `agent_spawn.py`, KHÔNG pystray/Pillow):
  - Hidden window (`RegisterClassExW` + `CreateWindowExW` HWND_MESSAGE
    hoặc overlapped ẩn) → message loop `GetMessageW`/`DispatchMessageW`.
  - `Shell_NotifyIconW(NIM_ADD)` với `NOTIFYICONDATAW`: `hIcon` =
    `LoadImageW("web\\troly.ico")`, `szTip` = "Trợ Lý AI — đang chạy",
    `uCallbackMessage` = WM_APP+n.
  - Chuột phải → `CreatePopupMenu`: "Mở Trợ Lý AI" / "Khởi động lại" /
    separator / "Thoát" → `TrackPopupMenu` + `SetForegroundWindow`
    (fix known quirk menu không biến).
  - Single instance: `CreateMutexW("TroLyTrayMutex")` →
    `GetLastError()==ERROR_ALREADY_EXISTS` → exit.
  - Spawn từ **start.bat**: `start "" %PYW% tools\tray.py` —
    `pythonw` (không console), lỗi tray không chết boot.
- **Menu actions**:
  - *Mở*: đọc `.devin/bridge.token` → `os.startfile(
    http://localhost:8080/?token=…)` (y đường portal đang dùng).
  - *Khởi động lại*: gọi lại `start.bat` (sau khi Thoát) — hoặc gộp
    "Khởi động lại" = Thoát + relaunch.
  - *Thoát*: giết cây sạch — hai lựa chọn quyết khi code:
    - A) `POST /api/shutdown` nếu bridge có/chế thêm (gate_local) —
      dọn theo đúng thứ tự.
    - B) Kill theo process: tray biết PID của các con (đọc pidfile
      `workspace/.run/*.pid` do start.bat ghi, hoặc tự spawn các
      service → nắm handle) → `TerminateProcess` + Job
      `KILL_ON_JOB_CLOSE` pattern từ `agent_spawn.py`.
    - Khuyến nghị B + pidfile: tray độc lập với bridge (bridge chết
      tray vẫn tắt được phần còn lại). Icon tự `NIM_DELETE` rồi thoát.
- **Tooltip trạng thái** (nice-to-have, có thể gác): poll nhẹ
  `/api/health` mỗi 30s → đổi tip "đang chạy / bridge mất".
- start.bat: ghi pidfile cho từng service (`echo %PID%` qua wmic/
  PowerShell, hoặc mỗi .py tự ghi pidfile lúc boot — chọn phương án
  ít invasive nhất, tránh sửa nhiều file).

## Icon

- Dùng `web/troly.ico` từ ph-01; `LoadImageW(IMAGE_ICON, LR_LOADFROMFILE)`.

## Test

- Unit: parse args/pidfile/menu-enum logic test được trên non-Windows
  (guard `sys.platform`); phần Win32 chỉ smoke compile.
- GATE VM: boot start.bat → tray icon thấy trong khay (chụp màn hình
  QMP verify); menu Mở → browser portal đúng token; Thoát →
  `Get-Process` không còn python/ttyd/chat-bridge; khay sạch icon.

## Chống hồi quy

- Bridge chết bất thường → tray vẫn sống (độc lập), menu Thoát vẫn
  dọn được còn lại.
- Restart trùng tray → mutex chặn instance thứ hai, không icon kép.
- `NIM_DELETE` luôn chạy trước exit — không icon ma trong khay
  (classic bug).
