# Phase 05 — Guided-replay: walkthrough thành executable, an toàn hơn macro

## Lý do

Jev `habit_from()` + `replay.py`: lưu "verified run" của một
việc — nhưng replay **không phải macro cứng**: Jev vẫn chọn
từng bước trên trang sống, habit chỉ là *preferred choice*;
gate/approval/cap chạy y nguyên, commit không auto-qua; habit
fail-replay 3 lần → tự retire.

Với ta: walkthrough (tao-cong-cu đã sinh `walkthrough.json`)
hiện là hướng dẫn *cho người*. Biến nó thành hướng dẫn *cho
agent* — run thành công → lưu trace op+control-label (KHÔNG
text nội dung, tránh lưu data nhạy); lần sau agent vẫn quan
sát trang thật nhưng ưu tiên bước đã-đúng.

Khác `no-llm-macro` (portal chạy chuỗi cứng không qua não):
macro cho việc 100% deterministic nội bộ; guided-replay cho
việc trên web — nơi layout đổi, cần model hiện diện. Hai cơ
chế bổ sung, không thay thế.

## Thay đổi

- `tao-cong-cu`: walkthrough.json thêm `habit` — mảng bước
  `{op, target_label, host}` trích từ run verified (chỉ ghi
  khi run được confirm thành công; "DONE choice không phải
  bằng chứng" — verify contract của trust-harness 02 quyết).
- `mo-web`/executor: khi skill có `habit`, agent nhận nó như
  gợi ý thứ tự — vẫn phải `query`/`snapshot` quan sát, vẫn qua
  mọi gate; bước habit không khớp trang thật → bỏ habit bước
  đó, quyết tự do (đếm fail).
- `habit.fail_count >= 3` → skill đánh dấu `retired` trong
  manifest, portal hiện "công thức này hỏng do site đổi —
  nên dạy lại".
- Gate y nguyên: commit-step trong habit vẫn qua consent +
  binding — replay không bypass bao giờ.

## Test

- Chạy walkthrough `dang-bai` thành công → habit ghi đủ bước
  op+label, không chứa nội dung bài.
- Site đổi selector: habit bước đó lệch → agent vẫn hoàn
  thành (tự tìm), fail_count +=1.
- 3 lần fail → skill retired, portal báo "dạy lại".
- Commit-step trong habit → consent card vẫn hiện.
