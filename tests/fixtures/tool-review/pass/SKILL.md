---
name: doi-ten-anh
description: Đổi tên hàng loạt ảnh sang dạng an toàn cho web — ảnh gốc giữ nguyên, kết quả vào folder mới. Dùng khi học viên vừa export ảnh từ Canva.
triggers:
  - user
allowed-tools:
  - read
  - exec
---

Bạn sắp đổi tên ảnh cho người KHÔNG biết kỹ thuật. Quy tắc vàng:
**KHÔNG đụng file gốc** — luôn copy sang folder mới rồi mới làm.

## Các bước

1. Hỏi bằng lời thường: folder chứa ảnh ở đâu? Gợi ý kéo folder thả
   vào chat.
2. Nói trước: "Mình sẽ tạo folder `anh-doi-ten` cạnh folder gốc,
   copy 30 ảnh sang rồi đổi tên — ảnh gốc vẫn nguyên vẹn. Nhé?"
   Chờ học viên đồng ý.
3. Folder chưa có trong `permissions.json` → xin quyền đọc trước.
4. Đổi tên: chữ thường, không dấu, gạch ngang thay khoảng trắng.
5. Báo cáo kiểu người: "xong rồi — 30 ảnh trong `anh-doi-ten`,
   ảnh gốc không đổi gì".
