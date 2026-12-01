# Phase 04 — Docs, SETUP portable-only, quyết `deploy/install*.ps1`

## Lý do

Quy tắc "endpoint mới phải port `.ps1`" nằm rải trong docs — bỏ file
mà không bỏ quy tắc thì session sau port lại. Và SETUP/README còn
hướng dẫn đường clone-source đã chết.

## Thay đổi

- **Gỡ quy tắc port parity** — rà `git grep -n "parity\|\.ps1"` trong
  `docs/code-standards.md`, `docs/decision-log.md`,
  `docs/system-architecture.md`, `docs/codebase-summary.md`,
  `docs/api-reference.md`, `AGENTS.md`, `CLAUDE.md`. Quyết định cũ
  trong decision-log thì **ghi entry mới đảo quyết** (portable-only,
  01-12), không sửa lịch sử.
- **AGENTS.md** — mục "Chạy lệnh Python": giữ thứ tự interpreter
  (đã ưu tiên `python\python.exe`), bỏ mọi câu ám chỉ cần ps1 parity
  nếu có.
- **SETUP.md / README.md** — đường Windows viết lại: "tải
  `troly-*-win-portable.zip`, giải nén, chạy `start.bat`". Xoá hướng
  dẫn clone + `install.ps1`/`setup-agent-user.ps1` cho end-user trên
  Windows (vẫn mô tả trong `deploy/` cho B2B nếu giữ).
- **`deploy/install.ps1` + `deploy/install-brain.ps1`**: quyết giữ
  (đường B2B/domain-install vẫn dùng — xem `deploy/DEPLOY.md`) hay
  gắn banner deprecated → portable. Nếu giữ: chú thích rõ là đường
  admin-install, không phải parity.
- `docs/troubleshooting-runbook.md`, `docs/fleet.md`,
  `docs/SECURITY.md`, `docs/project-*.md` — cập nhật đoạn mô tả hai
  bridge song song.

## Chống hồi quy

- `git grep -ln "chat-bridge.ps1\|parity.*ps1" docs/ *.md` sau phase
  chỉ còn lịch sử có chủ đích (decision-log entry cũ, CHANGELOG).
- Không sửa CHANGELOG entries cũ.

## Test

- Đọc lại SETUP.md theo mắt học viên: một người chỉ có zip làm đúng
  được không, có bước nào còn bắt cài Python/PowerShell không.
- `python3 tools/plan_status.py --check` sạch; tick INDEX `[x]`.
