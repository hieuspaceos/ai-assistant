# Phase 05 — Docs, SETUP portable-only, quyết `deploy/*.ps1` + TroLyAI.exe

## Lý do

Quy tắc "endpoint mới phải port `.ps1`" nằm rải trong docs — bỏ file
mà không bỏ quy tắc thì session sau port lại. SETUP/README còn hướng
dẫn đường clone-source đã chết. Và có một quyết định mới phát sinh:
sandbox Windows giờ chạy bằng ctypes trong `.py`, không còn là
lý do giữ ps1.

## Thay đổi

- **Decision-log**: ghi entry mới 01-12 — "retire parity .ps1;
  Windows = portable zip only; sandbox `troly-agent` port sang
  ctypes CreateProcessWithLogonW trong chat-bridge.py (thay khối
  C# nhúng, tham chiếu entry audit-v8 :582)". Entry cũ giữ nguyên
  làm lịch sử.
- **Gỡ quy tắc port parity** — rà `git grep -n "parity\|\.ps1"` trong
  `docs/code-standards.md`, `docs/decision-log.md`,
  `docs/system-architecture.md`, `docs/codebase-summary.md`,
  `docs/api-reference.md`, `AGENTS.md`, `CLAUDE.md`.
- **AGENTS.md** — mục "Chạy lệnh Python": giữ thứ tự interpreter
  (đã ưu tiên `python\python.exe`); bỏ câu ám chỉ cần ps1 parity
  nếu có.
- **SETUP.md / README.md** — đường Windows viết lại: "tải
  `troly-*-win-portable.zip`, giải nén, chạy `start.bat`". Xoá hướng
  dẫn clone + cài Python cho end-user Windows.
- **`deploy/install.ps1` + `deploy/install-brain.ps1`**: quyết giữ
  (đường B2B/admin-install — xem `deploy/DEPLOY.md`) hay gắn banner
  deprecated → portable. Nếu giữ: chú thích rõ là đường admin-install,
  không phải parity.
- **Câu hỏi mở cho owner — `TroLyAI.exe`**: CI job `build` vẫn
  PyInstaller ra `TroLyAI.exe` + attach release (build.yml matrix
  `windows-latest`, release step :147). Plan win-portable từng ghi
  "bỏ exe PyInstaller" nhưng exe vẫn sống. Owner nói single-file
  installer "chưa cần vì tốn tiền license" → nếu xác nhận bỏ: xoá
  matrix entry windows + bớt artifact trong release step (và cân
  nhắc luôn `scripts/build.sh` Windows branch).
- `docs/troubleshooting-runbook.md`, `docs/fleet.md`,
  `docs/SECURITY.md`, `docs/project-*.md` — cập nhật đoạn mô tả hai
  bridge song song / sandbox ps1.

## Chống hồi quy

- `git grep -ln "chat-bridge.ps1\|parity.*ps1" docs/ *.md` sau phase
  chỉ còn lịch sử có chủ đích (decision-log cũ, CHANGELOG).
- Không sửa CHANGELOG entries cũ.

## Test

- Đọc lại SETUP.md theo mắt học viên: chỉ có zip làm đúng được
  không, còn bước nào bắt cài Python/PowerShell không.
- `python3 tools/plan_status.py --check` sạch; tick INDEX `[x]`,
  xoá folder plan + dòng INDEX.
