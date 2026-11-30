# Phase 03 — Advisor lane: model rẻ soi model đắt trước khi hỏi người

## Lý do

Bốn cài đặt độc lập trên thị trường — OpenClaw `auto` reviewer,
Claude `--permission-mode auto`, omp `advisor` role, Jev
choice-judge — cùng một mô hình: **model rẻ đọc turn, đánh giá
hành vi trước khi leo thang lên người.** Với audience không đọc
được lệnh, đây là đệm: thay vì hỏi user mọi thứ (mệt-card) hoặc
tự quyết mọi thứ (nguy hiểm), model phụ nói "cái này an toàn /
đáng hỏi / đáng cấm".

## Thay đổi

- `brain.json`: role `advisor` — model rẻ (flash/mini), tool
  read-only, timeout ngắn, fallback chain (advisor chết → chạy
  tiếp, chỉ mất lớp soi — không fail-open hành động).
  **Effort cảnh báo (audit 27-11):** `brain.json` hiện là config
  SINGLE-brain (`{id,label,cmd,args,terminal}`) — không có khái
  niệm role. Advisor đòi hỏi `chat-bridge` spawn + quản lý một
  process não thứ hai (lifecycle riêng, không đụng session chính):
  đây là phần việc nặng nhất của phase, không phải chỉ sửa config.
- Trước khi bridge show consent card cho các action **không
  nằm trong deny-list cứng** và **chưa có standing rule**: gọi
  advisor với `{action, summary, bind, context}` → trả
  `safe | worth_asking | block_suggestion` kèm lý do một câu.
- `safe` → ghi audit `advisor=safe`, vẫn show card (v1 chưa cho
  auto-pass — chỉ gom data để sau này chuẩn hoá standing).
- `block_suggestion` → card hiện "trợ lý phụ nghĩ việc này đáng
  cân nhắc: {lý do}" — quyền quyết vẫn là nút của học viên.
- Tỉ lệ call: chỉ các action gated — không soi mọi tool-call
  (chi phí + latency).

## Test

- Action lạ (xoá nhiều file) → advisor flag `worth_asking` kèm
  lý do hiện trên card.
- Advisor timeout → card vẫn mở bình thường, audit `advisor=down`.
- Action trong standing rule → không gọi advisor (đã auto-pass).
- Regression: action bình thường (đọc file) không đi qua advisor.
