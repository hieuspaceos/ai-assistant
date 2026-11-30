# Phase 06 — Groundwork always-on: `task.source`, restart semantics, cron-grant

## Lý do

Ta chưa build scheduling — nhưng ba khái niệm này phải có
trong schema **trước** khi always-on ra đời, vì retrofit sau
đau hơn (thêm field vào file đã-deploy là migration). Từ Jev
Phase-C + OpenClaw:

1. **`task.source`**: enum `user | schedule | watch | suggestion |
   beacon` trên mọi task/audit row. Luật nghiệp vụ ngay từ đầu:
   `source != user` → standing approvals bị skip, approval không
   trả lời sau 60' → cancel (không chờ mãi).
2. **Restart semantics**: `consents.jsonl` + task rows có trạng
   thái `interrupted`/`uncertain` — app restart thì active task
   báo "mình dừng giữa chừng ở việc X, làm lại?" và
   commit-in-flight báo "có thể đã qua, kiểm tra trước khi
   thử lại" — **không bao giờ auto-retry mutation**.
3. **Cron-creator-authority**: schedule chạy bằng *grant của
   người tạo* (scoped, thu hồi được), không phải principal mới
   có quyền riêng — ghi vào schema ngay: `{created_by,
   grant_scope, expires}`.

## Thay đổi (chỉ groundwork, không build scheduler)

- `consents.jsonl` + chat-bridge task struct: thêm `source`
  (mặc định `user`), `grant` (nullable).
- Gate check standing: `source != user` → bỏ qua standing.
- Restart handler: đọc `consents.jsonl` — row `decided=yes,
  result=pending` → card "việc X có thể đã qua — kiểm tra
  trước khi làm lại"; prompt đang chạy → `interrupted` + hỏi
  retry.
- Beacon/collector: heartbeat payload khai `source` cho mọi
  task nó khởi (chuẩn bị cho fleet automation).

## Chống hồi quy (audit 27-11 v4)

- **ps1:** `source` field trên consents/task rows port
  `chat-bridge.ps1` hoặc `PY_ONLY_OK` — groundwork rẻ về code
  nhưng drift parity nếu quên.
- **replay-filter:** event `interrupted`/restart-card mới phải
  lọc trong `replay_history()` — restart-card là transient,
  không được replay thành zombie.

## Test

- Task ghi `source=beacon` + tick-standing → standing bị skip,
  card hỏi thường.
- Kill app giữa commit-in-flight → restart hiện card "có thể
  đã qua".
- `source=user` hành vi y nguyên hiện tại (không regression).
