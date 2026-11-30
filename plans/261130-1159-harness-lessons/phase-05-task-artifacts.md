# Phase 05 — Task artifacts: sổ ghi chú cho việc kéo dài nhiều session

## Lý do

Bài Anthropic: cho dù compaction có, agent vẫn fail việc dài
(build clone claude.ai) vì mỗi session mới phải đoán lại mọi
thứ. Fix = **initializer** viết sẵn `feature_list.json`
(~200 mục `passes:false` — JSON không Markdown), `progress.txt`,
`init.sh`; **coding agent** mỗi session đọc sổ → làm 1 feature
→ test thật end-to-end → commit + ghi chú.

Map sang học viên: việc "clone site 8 trang", "xử lý 60 file
Excel theo tỉnh", "dựng 20 bài WordPress" kéo dài nhiều session
— giờ state nằm trong chat history, compaction làm mất ý, session
sau lại hỏi "mình đang làm đến đâu?". Task folder = sổ ghi chú
của chính việc đó, tách khỏi chat.

## Thay đổi

- Convention `workspace/tasks/<slug>/` (vùng write sẵn có):
  - `task.json` — `[{"step": "...", "done": false}]` — JSON,
    agent chỉ được đổi `done`, không xoá/sửa step (bài học
    JSON > Markdown của Anthropic).
  - `progress.txt` — agent ghi tự do: đã làm gì, kẹt ở đâu,
    cần làm gì tiếp (tương đương `claude-progress.txt`).
  - `run.md` — cách resume: mở file/app nào, kiểm gì trước khi
    làm tiếp (vai trò `init.sh` — viết bằng lời thường vì học
    viên có thể đọc).
- AGENTS.md — thêm mục trong "Luồng làm việc" (sau điểm 6):
  việc >1 session hoặc >5 bước → session đầu (initializer turn)
  tạo task folder; mỗi session sau: đọc `progress.txt` +
  `task.json` → chạy bước kiểm cơ bản theo `run.md` → làm step
  tiếp → **chỉ tick `done` sau khi verify thật** (mở file kết
  quả / ext-bridge `read`/`screenshot` trang — bài "test như
  người dùng thật") → cập nhật `progress.txt`.
- Task xong → move folder sang `workspace/tasks/_done/` (giống
  quy ước `plans/_done` — giữ workspace gọn).
- Cập nhật `plans/261127-1500-silent-worker/plan.md`: thêm đoạn
  "việc dài trong silent-worker giữ state theo convention task
  artifacts" — prose reference, không build gì.

## Chống hồi quy

- Convention mềm + prose — agent tự quyết khi nào task đủ dài;
  KHÔNG auto-tạo folder (tránh rác `workspace/tasks/` cho việc
  một-câu).
- Không endpoint/tool mới → không cần ps1, không replay-filter.
- `task.json` chỉ có `step`+`done` — thêm field nào khác phải
  qua schema doc trong `run.md` mẫu, tránh agent bịa trường.
- Skill hiện có không bắt buộc đổi — convention nằm ở AGENTS.md,
  skill nào có việc dài sẵn (`/clone-trang` nhiều trang) hưởng
  lợi tự nhiên.

## Test

- Kịch bản 2 session — A: "clone site 5 trang" → tạo
  `workspace/tasks/<slug>/`, làm xong step 1, ghi progress.
  Session B (mới, không nhớ chat): chỉ đọc task folder → làm
  step 2 mà không phải đoán lại từ đầu.
- Agent tick `done` cho step chưa verify → quy tắc AGENTS.md
  phải chặn (verify = mở file/ext-bridge check trước khi đổi
  `done`).
