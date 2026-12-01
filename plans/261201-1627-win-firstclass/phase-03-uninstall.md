---
phase: 03
title: "Mục Add/Remove Programs + uninstaller tự-dọn"
status: pending
gate: "VM Win11: Settings > Apps hiện 'Trợ Lý AI'; chạy Gỡ → hết process, không sót Run key/shortcut/file trong folder app"
---

# Phase 03 — Uninstall entry + script tự-dọn

## Việc

- **`tools/uninstall.py`** — chạy được `python uninstall.py` hoặc
  từ entry Add/Remove:
  1. Kill mọi process app: đọc pidfile `workspace/.run/*.pid`
     (ph-02) → `TerminateProcess`; fallback quét theo tên
     (`chat-bridge.py`, `ttyd`, `ext-bridge`, `serve`, `tray`,
     `beacon` — pattern y start.bat spawn).
  2. `win_integrate.uninstall()` — xoá Run key + Start Menu .lnk +
     Desktop .lnk + entry Uninstall registry.
  3. Tự-xoá folder app: spawn `cmd.exe /c "ping 127.0.0.1 -n 3 >nul
     & rmdir /s /q "<app>""` detached (pattern portable — process
     python đã thoát nên rmdir được). `workspace/` dữ liệu học viên:
     hỏi giữ hay xoá — trong uninstall script in confirm console,
     default **giữ lại** `.devin/`+`workspace/` (dữ liệu > app).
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
  field → chạy uninstall → kiểm: process sạch, Run key mất, .lnk
  mất, folder app mất (hoặc chỉ còn workspace/.devin nếu giữ),
  entry Uninstall mất.

## Chống hồi quy

- Uninstall **không xoá** `workspace/` + `.devin/` theo default —
  dữ liệu học viên luôn sống hơn app (trừ khi confirm rõ).
- Gỡ xong chạy lại `start.bat` từ folder mới giải nén phải sạch —
  không sót Run key trỏ path cũ (uninstall xoá theo value chứ không
  chỉ key name).
- Kill process trước rmdir — không lock file → rmdir fail nửa
  chừng.
