# Phase 04 — Verify trên Windows thật + VirusTotal

## Lý do

Toàn bộ lý do của plan này là "máy học viên sạch, không Python, có
Defender" — test trên máy dev (có đủ mọi thứ) không chứng minh gì. Cần
một Windows thật hoặc VM sạch.

## Môi trường test

- Windows 10/11 **không có Python** (`where python` → stub Store hoặc
  không có), Windows Defender bật nguyên, có `devin` CLI (hoặc test
  phần bridge không cần não trước).
- Không cài gì thêm ngoài việc giải nén zip — đó là điểm của bài test.

## Test matrix

| # | Việc | Kỳ vọng |
|---|---|---|
| 1 | Tải zip qua Edge/Chrome → giải nén | Defender không quét/xoá file nào trong zip |
| 2 | Double-click `start.bat` lần đầu | Có thể màn xanh SmartScreen ở `.bat` (ghi nhận tần suất — nếu mọi máy đều dính thì tính phương án cert) → "More info → Run anyway" → 4 bridge lên |
| 3 | Portal :8080 mở, chat-bridge :7682 health | `/api/health` ok, token hợp lệ |
| 4 | ext-bridge :7684 bằng bundle python | Extension kết nối được — **không có Python hệ thống** (đây là test quan trọng nhất) |
| 5 | Skill Excel/Word | `python\python.exe -c "import openpyxl, docx"` trong bundle pass; chạy `lam-excel`/`lam-word` end-to-end |
| 6 | Update flow | Stage bản mới qua update.py → apply → code đổi, `python/` nguyên |
| 7 | Chạy start.bat lần 2 (đang chạy sẵn) | Nhánh "đang chạy → mở lại portal" vẫn đúng |
| 8 | VirusTotal | Upload `troly-<ver>-win-portable.zip` → count engines flag. Kỳ vọng 0-1; nếu ≥3 → điều tra file nào trong zip dính |

## Số liệu ghi lại

- Tần suất màn xanh trên N máy/VM test — quyết định có cần mua cert
  Certum không (ngưỡng đề xuất: >30% máy dính → cân nhắc cert).
- Engine nào trên VirusTotal flag nếu có — report FP cho đúng vendor.

## Rollback plan

Phát hành portable song song với exe cũ trong 1-2 release: landing có
cả 2 nút ("bản mới - khuyên dùng" / "bản exe cũ"). Nếu portable có vấn
đề nghiêm trọng → trỏ landing về exe, không ai kẹt.

## Checklist done

- [x] Test 1-7 pass trên ≥1 máy Windows sạch thật — VM `win11-test`
  (Win11 ARM64 QEMU, `where python` chỉ có Store stub): giải nén sạch,
  start.bat → 7682/7684/8080 đều lên (health 200/401/200), `import
  openpyxl,docx` = DEPS OK, stage-update áp → VERSION 1.0.4 + backup,
  run2 vào nhánh "đang chạy sẵn". *Chưa test: lam-excel/lam-word
  end-to-end (VM không cài não `devin`).* Test bắt được 4 bug thật
  (đã vá, xem CHANGELOG "Tương thích PowerShell 5.1").
- [ ] VirusTotal ≤1 engine flag
- [x] Tần suất SmartScreen ghi nhận được + quyết định cert rõ ràng —
  **0/1 lần** trên VM (MOTW giả lập ZoneId=3 lên mọi file + chạy
  start.bat qua ShellExecute: không màn xanh nào xuất hiện). Mẫu N=1
  còn nhỏ — chưa kết luận cert; ghi nhận thêm trên máy thật khi
  phát hành rộng.
- [x] `docs/` hoặc CHANGELOG ghi lại thay đổi packaging — mục
  "Bản portable Windows" + "Tương thích PowerShell 5.1" trong
  CHANGELOG [Unreleased]; `docs/distribution.md` đã ghi portable
  lane từ ph-01.
