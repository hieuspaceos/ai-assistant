# Phase 07 — `--doctor`: chẩn đoán onboarding một màn hình

## Lý do

Onboarding friction đã biết: học viên cài extension xong không
biết nó sống hay chết, bridge nghe hay không, phiên đúng của họ
không — và cũng không ai biết để gỡ lỗi từ xa. Mọi vendor có
doctor (`openclaw doctor`, `browse doctor`) vì đây là nơi user
bỏ cuộc sớm nhất.

## Thay đổi

- `tools/doctor.py` (mới): in checklist đọc được —
  `[OK]/[X] extension kết nối bridge` (ping endpoint),
  `[OK] bridge /api/status`, `[OK] phiên extension đúng user`,
  `[OK] .venv + deps`, `[OK] permissions.json parse được`,
  `[OK] brain.json + provider reachable` — mỗi `[X]` kèm một
  dòng "làm gì để sửa" bằng chữ thường.
- Portal: nút "Kiểm tra hệ thống" trong Cài đặt gọi
  `GET /api/doctor` → render cùng checklist.
- `start.bat`/`start.command`: sau khi mở portal lần đầu, tự
  chạy doctor và hiện kết quả nếu có `[X]`.

## Test

- Rút extension → doctor báo đúng dòng extension + gợi ý cài/
  bật lại.
- Sai phiên (extension ở profile khác) → doctor phát hiện
  mismatch.
- `permissions.json` hỏng JSON → doctor báo file+dòng, không
  crash.
