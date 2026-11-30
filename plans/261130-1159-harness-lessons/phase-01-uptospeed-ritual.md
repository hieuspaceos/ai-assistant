# Phase 01 — Ritual get-up-to-speed: mở session dev phải đọc sổ

## Lý do

Bài Anthropic "Effective harnesses for long-running agents"
(26-11-2025): mỗi session agent mới như nhân viên ca mới không
nhớ gì ca trước. Fix của họ = prompt cứng buộc đọc sổ trước khi
làm: `pwd` → đọc progress file → đọc feature list → `git log`
→ chạy script khởi động → sanity check → mới code.

Ta đã có sẵn "sổ": `plans/INDEX.md` (bảng điều khiển), phase
files, `docs/decision-log.md`, git log. Nhưng AGENTS.md mục 6
chỉ nói "mở `plans/INDEX.md` trước" — lỏng, thiếu thứ tự, thiếu
git log và decision-log. Session nào quên đọc là làm lệch trạng
thái thật (làm phase đã xong, đá mất note "sau X", tick sai).

## Thay đổi

AGENTS.md — trong mục "Luồng làm việc trong folder này", thay
điểm 6 bằng quy trình hai bước:

1. **Đọc sổ trước (bắt buộc mọi session làm dev):**
   - `git status` + `git log --oneline -10` — xem đang sửa dở
     cái gì, commit gần nhất là gì.
   - Đọc `plans/INDEX.md` — tìm mục `[~]` và mục `[ ]` đầu tiên
     của đợt đang tới; nếu `plans/status.json` tồn tại (ph-02)
     thì đọc nó — đó là bản máy, INDEX.md là bản người.
   - Đọc `plan.md` + phase file của mục đó — xem "Lý do",
     "Chống hồi quy", "Test".
   - Đọc `docs/decision-log.md` khi plan đụng quyết định đã
     chốt (consent, bypass precedence, trust-tier).
2. Làm mục `[ ]` đầu tiên của đợt đang tới, đổi `[~]`/`[x]`
   như cũ (kèm `plan_status.py --set` từ ph-02).

Giữ nguyên note "sau X" và 5 quy tắc chạy cuối INDEX.md — không
đụng. Prose ngắn, mệnh lệnh, đúng giọng file hiện tại.

## Chống hồi quy

- Prose-only trong AGENTS.md — không code, không endpoint →
  không cần ps1 port, không replay-filter.
- Cẩn thận KHÔNG sửa các mục 1–5 và phần an toàn — chỉ rewrite
  điểm 6.
- Ritual áp cho "làm dev" (sửa code, làm plan) — KHÔNG áp cho
  phiên phục vụ học viên (học viên không cần đọc plans/).

## Test

- Session mới, hỏi "làm tiếp plan X" → agent phải đọc INDEX.md
  (+ status.json nếu có) + plan.md/phase trước khi sửa file nào.
- Hỏi việc học viên thường ("nén mấy ảnh này") → agent KHÔNG
  đọc plans/ (ritual chỉ cho dev work).
