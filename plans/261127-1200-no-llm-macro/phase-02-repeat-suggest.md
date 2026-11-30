# Phase 02 — Phát hiện việc lặp → gợi ý "Lưu thành công cụ"

## Lý do

`tao-cong-cu` đã biến "việc vừa làm" thành skill + walkthrough +
manifest — nhưng chỉ khi học viên *chủ động* nhờ. Người dùng cá nhân
không biết tính năng đó tồn tại; cứ nhờ trợ lý nén ảnh lần thứ 4 bằng
lời mới gõ. Bridge cần tự nói: *"việc này bạn làm 3 lần rồi — lưu
thành công cụ bấm-là-chạy không?"*

## Thiết kế

### Đếm lặp — đơn giản, không ML

**Tiền đề ĐÃ XONG (audit 27-11 đợt 2 sửa):** `chat-bridge.py:2210`
đã `broadcast({"t":"user_msg","text":…})` trong `_h_prompt` — prompt
user nằm sẵn trong `chat-history.jsonl`, và `web/chat.html:698` đã
render `user_msg` thành bubble khi replay. Không còn prerequisite —
phase này chỉ làm phần đếm + surface gợi ý.

Thuật toán (đọc history đã có sẵn):

- Chuẩn hoá prompt: lowercase, trim, collapse khoảng trắng, **bỏ phần
  biến động** (đường dẫn, tên file, số) → `prompt_key`.
- Đếm `prompt_key` trong **30 ngày gần nhất**: ≥3 → candidate.
- Workflow cũng đếm: cùng `workflow_id` chạy ≥3 lần (ghi event khi
  portal chạy workflow → history record).
- Lưu bảng đếm vào `workspace/connections.json`? — KHÔNG, đó là file
  trạng thái kết nối. Để `workspace/.repeat-stats.json` (hoặc trong
  `.logs/` nếu coi là ephemeral — chọn `.logs/` vì stats mất cũng
  không sao, chỉ làm lại đếm chậm).

### Surface gợi ý — thụ động, không popup

- Endpoint `GET /api/repeat-suggest` → `[{key, count, sample_prompt,
  kind: "prompt"|"workflow"}]` (top 3).
- Portal: chip nhỏ trên `welcome`/đầu panel tools: *"💡 'nén ảnh cho
  web' bạn làm 3 lần rồi — **Lưu thành công cụ** | Để sau"*.
- Bấm **Lưu**: gửi prompt mở luồng `tao-cong-cu` (prompt dựng sẵn:
  *"Dùng công thức /tao-cong-cu: gói việc '<sample_prompt>' thành công
  cụ — hỏi mình từng tham số cần thiết"*) → não dẫn từng bước như
  bình thường.
- Bấm **Để sau**: ghi `dismissed[key]=true` → không gợi lại key đó
  nữa (persist trong `workspace/config.json`? — nhẹ hơn: file riêng
  `.logs/repeat-dismissed.json`, cùng chỗ stats).
- Skill tương tự đã tồn tại (manifest có) → không gợi ý nữa — check
  `workspace/manifest.json` trước khi trả list.

## Thay đổi

### `tools/chat-bridge.py`

- `GET /api/repeat-suggest`: parse `chat-history.jsonl` tail →
  normalize `user_msg` → count → lọc dismissed + lọc đã-có-skill →
  top 3 (đếm lazy khi GET — không thêm IO vào đường prompt nóng,
  file 30 ngày đọc vài trăm KB là nhanh).
- `tests/test-gates.py`: GET mới, token.

### `web/app.js`

- `renderSuggest()` gọi khi boot + sau mỗi `done` (throttle 5 phút).
- Chip → hành động như trên; i18n vi/en.

## Bẫy đã biết

- Normalize quá tay → mọi prompt thành cùng một key ("gửi tin" match
  hết). Quy tắc: giữ **động từ + skill-name + loại file**; chỉ cắt
  path/number/quoted string. Test với history thật của máy dev.
- `chat-history.jsonl` đã rotate (tail 256KB) → đếm chỉ đúng trong
  cửa sổ dữ liệu còn lại — chấp nhận (repeat gần mới đáng gợi ý).
- `/api/prompt` từ workflow có nội dung prompt dài — key phải bóc
  `workflow_id` chứ không đếm text dài ấy.
- Không đếm prompt của chính `tao-cong-cu`/skillify-flow → tránh gợi
  ý "lưu công cụ lưu công cụ".
- **ps1 parity (audit 27-11 v4):** `GET /api/repeat-suggest` là
  endpoint mới → port `chat-bridge.ps1` hoặc `PY_ONLY_OK` —
  ghi decision khi implement (endpoint nhẹ, port được).
- **Không cần replay-filter:** chip render portal-side từ GET,
  không emit event — không zombie (verify lại khi implement:
  nếu thiết kế đổi sang broadcast event thì phải thêm filter
  trong `replay_history()`).

## Test

- `tests/test-bridges.py`: ghi 3 prompt giống nhau (khác tên file) → GET
  trả candidate; dismiss → không còn; manifest đã có skill → lọc.
- UI: chip hiện, bấm Lưu → prompt tao-cong-cu đi vào chat; Để sau →
  chip biến mất và không quay lại sau reload.
