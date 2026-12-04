---
phase: 02
title: "Icon khay hệ thống — tools/tray.py ctypes Shell_NotifyIconW"
status: in_progress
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
    "http://127.0.0.1:8080/web/?t=<token>")` — y hệt URL start.bat
    mở (param `?t=`, path `/web/`, host `127.0.0.1` — KHÔNG
    `localhost` vì Win11 resolve `::1` trước).
  - *Khởi động lại*: Thoát (dọn sạch) → `start.bat` lại.
  - *Thoát* — KHÔNG có `/api/shutdown` (đã verify), phải kill tay:
    - Quét process theo cmdline: `CreateToolhelp32Snapshot` +
      `QueryFullProcessImageNameW`/WMI `Win32_Process` — mọi process
      có path nằm dưới app dir (start.bat spawn bằng absolute
      `%~dp0tools\*.py` → cmdline chứa app dir) → `TerminateProcess`.
      Không cần pidfile mới cho service nào.
    - THỨ TỰ: giết `chat-bridge.py` TRƯỚC — Job `KILL_ON_JOB_CLOSE`
      của nó tự xóa não dưới `troly-agent` (handle đóng → cây chết).
      Sau đó pythonw siblings + `ttyd` (qua `.devin/ttyd.pid` — đã
      có sẵn) + term-gate powershell con.
    - Icon tự `NIM_DELETE` rồi thoát — không icon ma trong khay.
- **Tooltip trạng thái** (nice-to-have, có thể gác): poll nhẹ
  `/api/health` mỗi 30s → đổi tip "đang chạy / bridge mất".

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
