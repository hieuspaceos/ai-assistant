# Phase 02 — Standing approvals: "lần sau đừng hỏi chuyện này"

## Lý do

Jev `standing()` + `gate.py`: user nói "đừng hỏi dưới ₹N trên
site này" → rule per-site; commit chỉ auto-pass khi **mọi**
điều kiện khớp: cart đúng cart-đã-duyệt-lần-đầu, mọi money-line
≤ cap, trang không có gì parser bỏ sót (stepper, upsell, phí
lạ) — sót gì thì hỏi lại. Đây là "consent tích luỹ" hữu hình
nhất — và là tài sản user sở hữu.

Điều kiện an toàn tuyệt đối (Jev Phase-C decision 8): standing
approval **không bao giờ** áp cho run do schedule/watch/suggest
khởi động — chỉ task user tự bật. Phase này đi sau binding vì
standing cần bind để biết "cùng một việc".

## Thay đổi

- `workspace/standing.json` (file user sở hữu, lint được):
  `[{site, action, cap, note, created, use_count}]` — ví dụ
  `{"site":"zalo", "action":"send-message", "cap": null,
    "note":"đừng hỏi gửi tin nội bộ"}`.
- Consent card thêm checkbox "lần sau đừng hỏi chuyện này" —
  tick + yes → bridge ghi rule vào standing.json (kèm bind
  pattern của lần đó).
- Gate check trước khi show card: cùng host + action + mọi
  bind-field khớp + ≤ cap → auto-pass (ghi audit `via=standing`);
  khác → hỏi như thường.
- `task.source != user` → bỏ qua standing (phase 06 groundwork
  cung cấp field).
- Portal Cài đặt: mục "Việc trợ lý được tự làm" — xem/xoá rule.

## Chống hồi quy (audit 27-11 v4)

- **Luật công ty thắng standing — tuyệt đối.** Pack org khai
  must-consent (vd IMA `rules.local.md`: "xin phép trước mọi
  ghi CRM") thì hành động đó KHÔNG BAO GIỜ đi qua standing —
  một cú tick "đừng hỏi" của NV không được phá luật công ty.
  Phụ thuộc `trust` field của consent-learns 04 để biết action
  nào là org-must-consent; trước khi 04 có, deny standing trên
  mọi action gắn với pack-org connections.
- **Precedence khi nhiều bypass tồn tại** (ghi 1 lần, dùng chung
  cho trust-harness 04): org-deny → standing (chỉ
  `task.source==user` + bind khớp) → `task_grants` (15', memory)
  → `exec-allowlist` → card consent. Không được để grant nọ
  "đánh bật" grant kia tới card.
- **ps1:** `standing.json` + gate-check port `chat-bridge.ps1`
  hoặc `PY_ONLY_OK`.
- **replay-filter:** event `perm:auto`/`via=standing` mới phải
  thêm filter trong `replay_history()` nếu emit event-type lạ —
  kẻo marker audit thành zombie card sau restart.
- **Card-UI collision:** checkbox "đừng hỏi lần sau" nằm trong
  `.perm` render — chạy sau consent-harden 06 + phase-01.

## Test

- Tick "đừng hỏi" lần 1 → lần 2 cùng việc auto-pass, audit ghi
  `via=standing`.
- Cùng site nhưng giá trị khác (số tiền cao hơn cap) → hỏi lại.
- Trang đổi (money-line lạ, popup upsell) → hỏi lại.
- Xoá rule trong Cài đặt → lần sau hỏi lại bình thường.
