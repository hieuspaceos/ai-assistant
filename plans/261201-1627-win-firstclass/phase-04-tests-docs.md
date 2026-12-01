---
phase: 04
title: "Test + CI + docs cho lớp integration Windows"
status: pending
gate: "CI xanh (unit tests) + vmgate3.ps1 chạy trên VM verify cả chuỗi shortcut/autostart/tray/uninstall"
---

# Phase 04 — tests, vmgate3, docs

## Việc

- **`tests/test-win-integrate.py`** — unit test chạy được trên
  non-Windows:
  - `win_integrate` path computation: Start Menu/Desktop path từ
    `%APPDATA%`/`USERPROFILE` giả (inject env), quote path đúng,
    `.lnk` args format, reg add/delete args.
  - `ensure` idempotent trên mock fs (tạo 2 lần → 1 file).
  - `uninstall --dry-run` list đúng 4 nhóm (process/key/lnk/folder).
- **`scripts/vmgate3.ps1`** — gate VM tổng hợp cho plan:
  boot start.bat → kiểm .lnk + Run key + tray icon process sống +
  menu Mở (verify portal trả 200 với token tray dùng) + Thoát giết
  sạch → chạy uninstall → verify không sót. Kéo code qua http
  server host y hệt vmgate/vmgate2.
- **CI**: `test-windows` job thêm `python tests/test-win-integrate.py`
  (unit phần chạy headless được — registry trên runner windows-
  latest thật sự đọc/ghi HKCU được, có thể test ensure/uninstall
  thật nếu không phá runner: chỉ viết vào key riêng `TroLyAI` rồi
  dọn).
- **Docs**:
  - `SETUP.md` — mục Windows: "giải nén → start.bat → app tự tạo
    shortcut + icon khay + mục gỡ trong Settings".
  - `docs/codebase-summary.md` — thêm `win_integrate.py`, `tray.py`,
    `uninstall.py`, `vmgate3.ps1` vào bảng.
  - `docs/decision-log.md` — entry: portable + HKCU integration =
    "app-like" không cần installer/signing; tray ctypes (không
    pystray); autostart default on + toggle Settings.
  - `docs/SECURITY.md` — dòng: autostart/tray HKCU không đổi attack
    surface (không admin, không service); uninstall giữ dữ liệu.
- Tick sổ sách + xoá folder plan khi xong (quy ước).

## Chống hồi quy

- Không file `.ps1` mới trong `tools/` — test-distribution lint ps1
  whitelist hiện chỉ cho phép `setup-agent-user.ps1` + `term-gate.ps1`;
  `vmgate3.ps1` nằm trong `scripts/` (whitelist riêng nếu cần).
- Mọi file mới vào copy list của `deploy/install.ps1` +
  `build-win-portable.sh` payload (kiểm `CODE_FILES`).
