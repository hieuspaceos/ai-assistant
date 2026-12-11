# Phase 02 — Provenance: file não viết/tải → dòng fact trên card

## Lý do

Não viết/tải `x.py` trong lượt này rồi xin phép chạy `python x.py`
— card không nói file từ đâu, học viên không có cơ sở phán. Blind
spot openworker tự ghi trong docs: "commands copied from untrusted
content are invisible to every reviewer" (`decision_reviewer.py`
known-limits). Họ vá bằng `provenance.py`: ghi file agent
**viết/download** trong session; exec card nhận một dòng
`"x.py was created by the agent 2 steps ago"`.

Ta có lợi thế họ không có: checkpoint `↩ Hoàn tác` **đã snapshot**
writable folders trước mỗi turn (`workspace/.trash/checkpoints/`).
Provenance = diff giữa "snapshot lúc bắt đầu turn" và "hiện tại" —
không cần hook mọi write tool.

## Thay đổi

`tools/chat-bridge.py`:

- Mới `_prov_registry`: dict `path-canonical → {kind, step}` trong
  turn hiện tại (step = số tool_call đã phát). `kind ∈
  {created, downloaded}`: file mới xuất hiện sau checkpoint =
  created; file xuất hiện ngay sau tool_call `download`/`ext-bridge
  save` = downloaded (heuristic, fail về "không biết").
- Cập nhật registry lười: khi một `session/request_permission`
  về exec/write tới, diff file-list writable-roots vs snapshot
  checkpoint hiện tại → path nào mới → ghi registry.
- Khi render perm card (cả advisor payload ph-01 lẫn text hiển
  thị): quét path-like tokens trong `title`/`bind.target`; token
  nào khớp registry → thêm dòng cố định
  "`X` do não tạo N bước trước" / "`X` do não tải về N bước trước".
- `run_shell`-shaped exec: tokenize từng sub-command (reuse split
  sẵn có nếu exec-allowlist có), mọi token dạng-path check registry
  — kể cả `./run.sh`, `npm run` (implicit `package.json`),
  `make` (implicit `Makefile`) — bảng implicit của openworker
  `provenance._IMPLICIT_TARGETS` chép được.
- Registry per-turn, xoá khi turn kết; không persist.

Giới hạn biết trước (ghi vào comment): file sinh qua import/include
(`helper.py` được `main.py` kéo) không thấy — miss chỉ làm card
thiếu dòng, không fail-open.

## Test

- Turn: não write `a.py` → exec `python a.py` → card + advisor
  payload có dòng provenance.
- `curl -o dl.sh …` (nếu exec tool cho phép) → file `dl.sh` trong
  registry kind=downloaded.
- Token path không khớp registry → không dòng (không bịa).
- Turn kết → registry xoá; exec file cũ (trước turn) → không dòng.
- Checkpoint skip (folder >5000 file) → registry trống → card
  hành vi cũ.
