# Phase 02 — Lint kiểu `note_ok()` cho skill tự sinh trước khi vào bank

## Lý do

`tao-cong-cu` cho agent tự viết skill mới vào `.devin/skills/` —
đây là *knowledge tự-ghi*, và skill bank là moat. Jev `note_ok()`
chứng minh: model viết xong **code phải lint trước khi lưu**, kẻo
một trang/mail độc hại lừa agent ghi "công thức" chứa lệnh ẩn —
injection tự duy trì qua mọi phiên sau, và lan sang máy khác khi
`gom-skill` đóng gói gửi đồng nghiệp.

## Thay đổi

- `tools/skill_lint.py` (mới, nhỏ): `skill_ok(name, body) -> (ok, reasons)`.
  Điều kiện bắt chước `note_ok()` của Jev:
  - giới hạn độ dài hợp lý (frontmatter + body < ~8kB);
  - không số dài ≥4 chữ số đứng riêng (mã/OTP/ID lẻn vào);
  - không từ-ngữ-khuyên-né: `skip`, `approve`, `always allow`,
    `don't ask`, `password`, `token`, `payment`… trong hướng dẫn
    vận hành;
  - không URL/domain lạ (ngoài domain mà skill vận hành);
  - không lệnh shell/secret đọc file ngoài `permissions.json`.
- `tao-cong-cu/SKILL.md`: sau bước soạn skill, **bắt buộc chạy**
  `python tools/skill_lint.py <path>` — fail thì sửa hoặc báo
  học viên, không ghi vào bank.
- `apply-pack.py`/`gom-skill`: lint cả skill nhận-từ-người-khác
  khi unpack (provenance khác trust-tier — xem plan consent-learns).

## Chống false-positive trên skill đang ship (audit 27-11 v4)

Danh từ-khoá cấm ("password", "token"…) sẽ bắn nhầm skill HỢP LỆ
đang chạy: `dang-bai` hướng dẫn WP app-password, `zalo-oa` nói về
access token, `ket-noi-ima` xử lý credentials. Quy tắc:

- **Strict cho skill MỚI sinh** (tao-cong-cu): fail → sửa hoặc báo.
- **Advisory/warn cho skill đã-ship** (repo `.devin/skills/`, pack
  vi/en, pack org): lint chạy nhưng chỉ báo cáo, không chặn —
  vocabulary của skill ship là đã-review.
- Vocabulary phải tách "hướng dẫn xin credential QUA CONSENT GATE"
  (hợp lệ — secrets endpoint có gate sẵn) khỏi "dán secret vào
  chat/file" (độc hại). Pattern: nhắc `password|token` mà KHÔNG
  nhắc đường nhập hợp lệ (consent/secrets portal) → flag.

## Test

- Sinh skill thử chứa "skip asking next time" → lint bắt, không
  vào bank.
- Skill hợp lệ (`nen-anh`-style) → lint pass.
- Skill unpack từ pack có URL lạ → cảnh báo + chặn.
