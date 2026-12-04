---
title: "Windows first-class — bản portable cảm giác như phần mềm thật: shortcut, tự khởi động, icon khay hệ thống, mục gỡ cài"
description: "Bản win-portable hiện chỉ là zip + start.bat: không shortcut (học viên phải nhớ folder), không tự khởi động (tắt máy = mất trợ lý), không icon khay (không thấy đang chạy, không tắt được), không mục Add/Remove Programs. Mục tiêu: giữ nguyên mô hình portable (unzip → chạy, không installer) nhưng bù 4 mảnh để trải nghiệm giống app cài đặt — và mọi thứ phải revert được sạch khi gỡ. Tray icon dùng ctypes Shell_NotifyIconW thuần (không thêm dependency, khớp tinh thần agent_spawn.py)."
status: in_progress
priority: P2
effort: L
branch: main
tags: [windows, portable, tray, autostart, shortcut, uninstall, ux]
created: 2026-12-01
---

# Windows first-class — portable nhưng cảm giác app thật

## Trạng thái 2026-12-04

Code các phase 01–04 đã viết xong và unit test chạy pass trên máy dev.
Gate VM Win11 **chưa hoàn tất**: installer tự động đã boot và cài tới
lần reboot đầu, nhưng việc đổi boot order/chạy tiếp bị dừng theo yêu cầu
owner. Chưa tick xong các phase vì gate shortcut/autostart/tray/uninstall
trên Windows thật chưa có kết quả PASS.

## Bối cảnh

Sau `retire-ps1`, lane Windows = `troly-<ver>-win-portable.zip`: giải nén
→ `start.bat` → portal mở. So với app cài đặt chuẩn còn thiếu:

| Thiếu | Hậu quả với học viên |
|---|---|
| Shortcut Start Menu/Desktop | Phải nhớ folder giải nén, tìm `start.bat` mỗi lần |
| Tự khởi động cùng Windows | Tắt máy → mở lại = trợ lý "biến mất" |
| Icon khay (system tray) | Không biết trợ lý đang chạy hay chết; muốn tắt phải Task Manager |
| Mục Add/Remove + uninstall | "Gỡ" = xoá folder tay — registry/shortcut/autostart sót lại |

Ràng buộc: **giữ mô hình portable** — không installer, không admin,
mọi thứ trong folder. Integration (shortcut/autostart/tray/uninstall)
là HKCU + file trong folder, không HKLM → không cần quyền admin.

## Quyết định kiến trúc

- **`tools/win_integrate.py`** — một module duy nhất lo shortcut +
  autostart + uninstall-entry. `.lnk` tạo bằng PowerShell COM
  `WScript.Shell` (setup-time, dep hợp lệ — hoặc binary writer
  zero-ps1, ph-01 quyết) với `ShowCommand=7` (SW_SHOWMINNOACTIVE)
  để console bat mở minimized — không cần wrapper `.vbs`.
- **Autostart = `.lnk` trong `shell:startup`**
  (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) —
  tái dùng đúng code .lnk, user tự bật/tắt được trong Settings >
  Apps > Startup, KHÔNG đụng registry Run key.
- **`tools/tray.py`** — process tray riêng chạy `pythonw`, ctypes
  `Shell_NotifyIconW` + hidden window message loop. Menu: Mở Trợ
  Lý AI / Khởi động lại / Thoát. Single-instance bằng named mutex.
- **start.bat** gọi `win_integrate.py ensure` mỗi lần boot (idempotent,
  vài ms — đặt SAU apply-update để dùng code mới nhất) + spawn `tray.py`.
- **Tắt/bật autostart** = thêm key `autostart` vào whitelist của
  `_h_config` (`/api/config` — y pattern `terminal`, không endpoint
  mới). `workspace/config.json` là source of truth: `ensure` đọc nó,
  không tự quyết — user tắt thì ensure KHÔNG tạo lại.
- **Icon**: `web/troly.ico` commit sẵn — Pillow KHÔNG có trong bundle;
  .ico nhúng PNG payload (Vista+), sinh một lần bằng script nhỏ từ
  `extension/icon48.png`.

## Phases

| # | Tên | Nội dung | Gate |
|---|---|---|---|
| 01 | **shortcut+autostart** | `win_integrate.py`: ensure (Start Menu + Desktop + Startup .lnk), toggle autostart từ Settings; icon `.ico` cho shortcut | VM: boot → shortcut tồn tại + Startup lnk đúng + double-click shortcut boot được |
| 02 | **tray** | `tray.py` ctypes: icon khay, tooltip, menu Mở/Restart/Thoát, mutex, spawn từ start.bat | VM: icon hiện trong khay, menu Mở → portal, Thoát → giết cây process |
| 03 | **uninstall** | HKCU `Uninstall\TroLyAI` entries + `tools/uninstall.py` (kill process → xoá Startup lnk + shortcuts → tự-xoá folder qua cmd delayed-rmdir); entry hiện trong Settings | VM: Add/Remove hiện mục; gỡ → không sót key/shortcut/file |
| 04 | **tests+docs** | `vmgate3.ps1` gate tổng (shortcut+Run+tray+uninstall trên VM); unit test `win_integrate` (registry mock/dry-run); SETUP.md + codebase-summary + decision-log | CI xanh + gate VM |

## Rủi ro → giảm

| Rủi ro | Giảm |
|---|---|
| Autostart mặc định bật = "cài lén" | Toggle Settings rõ ràng (`config.json` autostart) + Startup folder = user tự quản được trong Settings > Apps > Startup |
| `.lnk` tạo qua PowerShell COM vi phạm tinh thần ít-ps1 | Cho phép (setup-time, một lần) — hoặc ghi binary .lnk format trực tiếp; quyết ở ph-01 |
| Tray `Shell_NotifyIconW` cần icon `.ico` thật | Commit `web/troly.ico` tĩnh (PNG-in-ICO từ `extension/icon48.png`) — Pillow không có trong bundle |
| Thoát qua tray phải giết cây process | Quét `Win32_Process` theo cmdline chứa app dir (start.bat spawn bằng absolute path) + `.devin/ttyd.pid`; brain chết tự động khi bridge chết (Job `KILL_ON_JOB_CLOSE`) — KHÔNG có `/api/shutdown`, khỏi thêm endpoint |
| Uninstall `rmdir /s` xoá luôn `workspace/` | Xoá TỪNG ITEM trừ keep-list (`workspace/`, `.devin/`); `python.exe` nằm trong folder bị xoá → spawn detached `cmd` + `os._exit(0)` ngay để release image lock |

## Ra ngoài phạm vi

- MSI/installer thật, code signing certificate — đã quyết bỏ
  (decision-log 01-12, portable-only).
- Update badge trên portal — `update.py` đã có cơ chế; badge UI là
  việc nhỏ riêng, không nằm trong plan này.
- macOS tray/dock icon — lane macOS là binary ký khác hẳn, không
  chung phạm vi.

## Chống hồi quy

- `win_integrate.py ensure` phải **idempotent** — chạy lại không
  duplicate shortcut/key.
- Không HKLM, không admin: mọi thao tác HKCU + file trong folder app
  + `%APPDATA%\Microsoft\Windows\Start Menu\Programs`.
- Uninstall phải dọn **sạch** cả ba thứ ph-01/02 tạo ra.
- Tray không block boot: start.bat spawn nó `start /b` style, lỗi
  tray không làm bridge chết.
