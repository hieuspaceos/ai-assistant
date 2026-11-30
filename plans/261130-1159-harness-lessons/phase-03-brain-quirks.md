# Phase 03 — `brain.json` thêm `quirks`: tính khí từng não lưu dạng data

## Lý do

Cursor × OpenAI (4-12-2025): model chạy tốt nhất trong harness
giống môi trường nó được train — Codex train shell-forward
(ít tool, học cách dùng shell search/read/edit), nên bỏ vào
harness không có shell nó yếu hẳn. arXiv 2608.23953 gọi đây là
một trong 5 yếu tố hội tụ của mọi harness: **"model quirks kept
as data"** — ghi khác biệt từng model thành data, không hardcode.

`brain.json` của ta cho đổi não tự do (Devin, Gemini, OpenCode,
Goose, Codex/Claude qua ACP adapter) nhưng chỉ có
`id/label/cmd/args/terminal` — không chỗ ghi "não này hợp kiểu
làm việc nào". User đổi Codex vào **chat-mode** (không terminal)
thấy kém hơn Codex CLI mà không hiểu sao — đó là quirk, không
phải lỗi.

## Thay đổi

- `brain.json` thêm field optional `quirks` — string ngắn 1–2
  câu, ngôn ngữ của học viên (vi). VD:
  - devin: `"não mặc định của app — khớp portal và skill nhất"`
  - codex: `"shell-forward: phát huy nhất ở Terminal mode; trong
    chat-mode (không shell) sẽ yếu hơn"`
  - claude: `"thích đọc file trước khi sửa; mạnh về việc kéo dài
    nhiều phiên"`
  - gemini: `"ACP native, cài 1-nút; cân bằng tốt giữa chat và
    terminal"`
- Onboarding preset + ⚙ Settings: hiển thị dòng `quirks` dưới
  tên não (small note, không bắt đọc). Portal side chỉ render
  text — field vắng → không hiển thị gì.
- `read-brain.ps1`/`read-brain.py`: KHÔNG đọc `quirks` — chỉ
  validate thêm "nếu có quirks thì phải là string" để file hỏng
  không rơi vào nhánh lạ.

## Chống hồi quy

- **`quirks` là text hiển thị — tuyệt đối không feed vào
  `cmd`/`args`/`terminal`** → không qua Clean-Brain/deny-list,
  không bao giờ echo ra shell. Ghi rõ trong comment schema.
- `brain.json` thiếu `quirks` (file cũ, brain lạ do user tự
  nhập) → mọi code path hiện tại chạy y nguyên.
- ps1: chỉ là field JSON mới đọc-thêm — `read-brain.ps1` đọc
  field có sẵn nên không cần port; khai trong phase: "field mới,
  không logic" (quy tắc #1 không áp vì không có endpoint/logic
  bridge).
- Portal render `quirks` phải qua textContent/escape — field do
  user/pack ghi, là dữ liệu không tin cậy như mọi config khác.

## Test

- `brain.json` không có `quirks` → read-brain output y nguyên,
  portal không crash.
- Có `quirks` → Settings hiện dòng note; `read-brain.ps1` output
  không đổi (chỉ `cmd|terminal`).
- `quirks` là object/array → validator báo lỗi đọc được, không
  rơi vào nhánh lạ.
