---
phase: 03
title: "Mục Add/Remove Programs + uninstaller tự-dọn"
status: in_progress
gate: "VM Win11: Settings > Apps hiện 'Trợ Lý AI'; chạy Gỡ → hết process, không sót Startup lnk/Uninstall key/file trong folder app"
---

# Phase 03 — Uninstall entry + script tự-dọn

## Việc

- **`tools/uninstall.py`** — chạy được `python uninstall.py` hoặc
  từ entry Add/Remove:
  1. Kill mọi process app: quét cmdline chứa app dir (y tray Thoát
     — tái dùng helper chung, đặt trong `win_integrate.py` hoặc
     module riêng) → `TerminateProcess`; bridge trước (Job tự xoá
     não); `ttyd` qua `.devin/ttyd.pid`.
  2. `win_integrate.uninstall()` — xoá Startup .lnk + Start Menu
     .lnk + Desktop .lnk + entry Uninstall registry.
  3. Tự-xoá folder app — **CẨN THẬN hai bẫy**:
     - `python.exe` đang chạy uninstall.py nằm TRONG folder bị xoá
       → spawn `cmd.exe` DETACHED (`creationflags=DETACHED_PROCESS|
       CREATE_NEW_PROCESS_GROUP`, `close_fds=True`) chạy
       `ping -n 3 127.0.0.1 >nul & rmdir ...`, rồi `os._exit(0)`
       NGAY — image lock release trước khi rmdir chạy.
     - KHÔNG `rmdir /s` cả folder khi giữ dữ liệu: keep-data mode
       (default) = xoá TỪNG ITEM con trừ `workspace/` + `.devin/`;
       full mode (user confirm) mới `rmdir /s /q` nguyên folder.
  4. `workspace/`+`.devin/` dữ liệu học viên — default **giữ lại**,
     confirm console hỏi nếu muốn xoá hẳn (dữ liệu > app).
- **HKCU `\Software\Microsoft\Windows\CurrentVersion\Uninstall\
  TroLyAI`** — ghi lúc `win_integrate ensure`:
  `DisplayName`="Trợ Lý AI", `DisplayVersion` (đọc VERSION),
  `Publisher`="TroLy", `DisplayIcon`=`web\troly.ico`,
  `InstallLocation`=app dir, `UninstallString`=
  `python\python.exe tools\uninstall.py`, `NoModify`/`NoRepair`=1,
  `EstimatedSize` tuỳ.
- **Start Menu**: thêm `Gỡ Trợ Lý AI.lnk` trong cùng folder Programs
  → uninstall.py (phổ thông hơn cho học viên là tìm Settings).

## Test

- Unit: `uninstall.py --dry-run` in các bước sẽ làm (kill list,
  key list, file list) — test trên non-Windows.
- GATE VM: cài → verify `reg query HKCU\...\Uninstall\TroLyAI` đủ
  field → chạy uninstall → kiểm: process sạch, Startup lnk + Uninstall key mất, .lnk
  mất, folder app mất (hoặc chỉ còn workspace/.devin nếu giữ),
  entry Uninstall mất.

## Chống hồi quy

- Uninstall **không xoá** `workspace/` + `.devin/` theo default —
  dữ liệu học viên luôn sống hơn app (trừ khi confirm rõ).
- Gỡ xong chạy lại `start.bat` từ folder mới giải nén phải sạch —
  không sót Startup lnk trỏ path cũ (xoá theo file lnk, không
  chỉ theo tên).
- Kill process trước rmdir — không lock file → rmdir fail nửa
  chừng.
