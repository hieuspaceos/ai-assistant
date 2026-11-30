---
title: "Windows portable zip — bỏ PyInstaller onefile, ship python.exe chính chủ PSF để tránh AV/SmartScreen flag TroLyAI.exe"
description: "TroLyAI.exe build bằng PyInstaller --onefile dễ bị Windows Defender/AV flag (bootloader bị malware lạm dụng + pattern giải nén ra %TEMP%). Đổi sang: troly-<ver>-win.zip chứa Python embeddable chính chủ (pythonw.exe đã ký PSF) + deps vendor sẵn + payload y hệt release zip; entry vẫn launcher.py qua start.bat. Kiến trúc 4 bridge, bootstrap ~/TroLyAI, và chuỗi update ed25519 giữ nguyên — chỉ đổi interpreter + cách đóng gói."
status: pending
priority: P2
effort: L
branch: main
tags: [packaging, windows, distribution, antivirus, smartscreen]
created: 2026-11-30
---

# Windows portable zip — bỏ PyInstaller, ship Python chính chủ

## Bối cảnh

Đường Windows hiện tại: `scripts/build.sh` → PyInstaller `--onefile` →
`TroLyAI.exe`. Hai vấn đề đã xác định:

- **AV/SmartScreen flag ngẫu nhiên**: bootloader PyInstaller bị malware
  lạm dụng nhiều nên bị AV "ghi hình"; `--onefile` giải nén payload ra
  `%TEMP%\_MEI*` rồi spawn process — đúng pattern malware. Với học viên
  không biết code, một màn "Windows protected your PC" = mất user ngay
  funnel cài đặt.
- **Prerequisite thừa**: `start.bat` vẫn phải báo "cài Python qua winget"
  cho `ext-bridge.py` — exe PyInstaller không phủ được chỗ đó.

Mấu chốt: exe PyInstaller thực chất chỉ là "một interpreter Python dán
vào `tools/launcher.py`". Repo đã có sẵn:

- `launcher.py` chạy được từ source (`python tools/launcher.py run`)
- `build-release.sh` đã xuất `troly-<ver>.zip` + manifest ed25519 —
  đúng format artifact cần ship
- `start.bat` đã điều phối in-place các bridge

→ chỉ cần thay interpreter giả bằng **Python embeddable chính chủ
(pythonw.exe đã được Python Software Foundation ký — AV/SmartScreen
tin sẵn)**, vendor deps vào trong zip, xong.

## Mục tiêu

- Release Windows = `troly-<ver>-win-portable.zip`: giải nén →
  double-click `start.bat` → app chạy, **không cần cài Python**,
  không unsigned exe nào của mình trong gói.
- Update chain (manifest ed25519 + zip whitelist) hoạt động y nguyên —
  update chỉ đè code dirs, không đụng `python/`.
- macOS giữ đường PyInstaller + notarize hiện có (`sign-macos.sh`).

## Phase

| Phase | Việc | Phụ thuộc |
|---|---|---|
| 01 | `scripts/build-win-portable.sh`: tải embeddable zip python.org (pin version + sha256) → stage `python/` → sửa `_pth` → vendor deps từ requirements.txt → đóng zip payload | — |
| 02 | Runtime: `start.bat` trỏ vào `python\python.exe` + prepend PATH; `ensure-deps.py` nhánh bundled-python; `AGENTS.md` đổi rule `.venv` | 01 |
| 03 | Update chain + docs: verify `update.py` whitelist không đè `python/`; `SETUP.md` bỏ bước cài Python + mục xử lý SmartScreen; hook vào `build-release.sh` | 01, 02 |
| 04 | Verify: extract→start.bat trên Windows thật/VM (không có Python hệ thống), 4 bridge lên, update apply, VirusTotal scan | 03 |

Chi tiết: `phase-01-build-script.md`, `phase-02-runtime.md`,
`phase-03-update-docs.md`, `phase-04-verify.md`.

## Quyết định thiết kế — ✅ ĐÃ CHỐT 30-11

1. **Embeddable package chính chủ, không dùng python-build-standalone.**
   Embeddable của python.org mang chữ ký PSF — chính là thứ mình đi lấy.
   Giá phải trả: không có pip/venv → vendor deps sẵn lúc build, và
   `.venv` trên bản Windows portable bị thay bằng `Lib/site-packages`
   trong bundle. python-build-standalone đầy đủ venv nhưng **unsigned** —
   mất lý do làm plan này.
2. **Bundle python = môi trường cô lập.** `.venv` vốn chỉ để tách deps
   khỏi Python hệ thống; python đi kèm app bản chất đã là môi trường
   riêng → `ensure-deps` check import trên bundle thay vì tạo venv.
3. **Entry giữ `start.bat` in-place**, không qua `launcher.py run` và
   không viết launcher mới: portable chạy ngay trong folder giải nén —
   `launcher run` sẽ bootstrap copy sang `~/TroLyAI` ~100MB dư (chi tiết
   phase-02). Update-check được móc vào start.bat thay cho móc của
   launcher (phase-03). Không thêm Rust/Go — launcher native chỉ tính
   lại nếu sau này portable vẫn bị flag.
4. **Update zip không chứa `python/`** — runtime nằm ngoài whitelist
   update; nâng version Python = phát bản portable mới (hiếm).

## Audit 30-11 (đối chiếu code thật)

Premise verify đúng toàn bộ. Một lỗ hổng lớn đã bổ sung vào phase-03:
**`launcher.apply_pending()` early-return khi `DATA==SRC`** — portable
chạy in-place nên stage update không bao giờ được áp (ngầm, không lỗi).
Phase-03 giờ bắt buộc file mới `tools/apply-update.py` + móc vào
`start.bat` (apply trước bridge, `--check` nền sau bridge), kèm
`--rollback`. Sửa nhỏ khác: grep `.venv` đúng dir (`.devin/skill-packs`,
không phải `packs/`), landing `site/` là link releases/latest generic,
`brain.json` cố ý không nằm trong payload. **E4 của `1click-b2b`**
(mua cert Windows) phụ thuộc kết quả phase-04: SmartScreen ≤30% máy thì
E4 defer vô hạn — song song exe cũ 1-2 release nên E4 chỉ cần nếu exe
lane sống tiếp.

## Rủi ro chính

| Rủi ro | Giảm |
|---|---|
| `.bat` thỉnh thoảng vẫn dính màn xanh SmartScreen lần đầu | Chỉ là "Run anyway", không quarantine; SETUP.md có mục ảnh hướng dẫn; nếu dai dẳng → mua cert cá nhân (Certum ~€50/năm) ký `.bat`→`.exe` wrapper nhỏ |
| `ensure-deps` trên Windows portable không tạo được venv → skills lỗi | Phase 02 đổi sang check-bundle; tests chạy cả hai nhánh (source+venv và portable+bundle) |
| Windows khoá `python/` đang chạy → update đè chết | Whitelist update không chứa `python/` — code update không đụng file đang lock |
| User giải nén vào chỗ lạ (Downloads, OneDrive sync) | SETUP.md chỉ rõ extract ra `C:\TroLyAI` hoặc Desktop; OneDrive path có thể làm bridge file-watch chậm — note trong docs |
| Zip bị lỗi giữa chừng khi tải | sha256 trong manifest release — update.py đã verify sẵn |

## Ra ngoài phạm vi

- **Không viết lại code sang Rust/Go** — phân tích đã kết: app I/O-bound
  chờ LLM, Python vẫn là dependency cứng của skills.
- **Không mua cert ở phase này** — portable zip xử được phần lớn flag;
  cert cá nhân (Certum) là nâng cấp sau khi có doanh thu/B2B thật.
- Không đổi đường macOS (PyInstaller + notarize đã chạy).
- Không đổi cơ chế ext-bridge/chat-bridge — chỉ đổi ai cung cấp
  interpreter.
