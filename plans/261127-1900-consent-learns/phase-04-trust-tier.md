# Phase 04 — Trust-tier: pack công ty > skill tự sinh > skill user cài

## Lý do

Claude `mods/sec-default`: instruction có tier — `prepend` (org,
chạy trước, không bị reword) / `append` (org, sau) / `user`
(cá nhân); policy công ty fail-closed khi không đọc được;
flag `managed-only` tắt hẳn instruction cá nhân. OpenClaw gọi
đây là caller-scoped authority. Ta cần cùng mô hình khi fleet
B2B đẩy pack xuống nhiều máy: **luật công ty luôn thắng luật
cá nhân**, và skill nhận từ bên ngoài phải bị giới hạn.

## Thay đổi

- `tools/apply-pack.py`: pack manifest thêm `trust` —
  `{tier: org-prepend|org-append|agent|user, managed_only: bool}`.
  - `org-prepend`: rule/skill của pack render TRƯỚC instruction
    cá nhân trong prompt-context (thắng xung đột).
  - `agent` (skill do `tao-cong-cu` sinh): tier trung — vượt
    `user` cài tay nhưng dưới `org`.
  - `user`: skill cài ngoài/gom-skill nhận được — lint bắt buộc
    (consent-harden 02), deny-by-default trên bề mặt org khi
    `managed_only`.
  - `managed_only: true` trong pack org → tắt skill tier `user`
    trên máy đó (fleet có nhu cầu này; mặc định off).
- Provenance: `.devin/skills/` mỗi skill có `origin` field
  (sinh-bởi/pack-nào/cài-tay) trong manifest — dùng cho lint +
  tier + `gom-skill` export.
- Fail-closed: pack không đọc được/sai schema → giữ trạng thái
  cũ, báo lỗi, không áp dụng nửa vời.

## Có sẵn gì rồi (audit 27-11 v4 — không phải từ zero)

`apply-pack.py` ĐÃ có ownership ngầm: skill/bot chia
`bank-owned` vs `pack/user sở hữu`, "không đè skill user tự
tạo", merge theo `id`. Phase này nâng lên trust TƯỜNG MINH
(field `trust`, prepend-ordering, `managed_only`, `origin`
ghi rõ) — không phải xây khái niệm ownership mới. Đọc kỹ
nhánh sở hữu hiện có (apply-pack.py:~225-236) trước khi đặt
tên field.

**Default cho pack thiếu `trust`:** pack IMA v3 + pack vi/en
chuẩn hiện không có field `trust` → loader phải default
`org-append` (không được fail — missing-field không phải
corrupt). Pack viết rõ `managed_only` mới được bật.

## Test

- Pack org quy tắc "không gửi tin sau 21h" + skill user cố ghi
  đè → org rule thắng.
- `managed_only: true` → skill user-cài bị tắt, portal hiện lý do.
- Pack corrupt → hệ thống vẫn chạy config cũ, log lỗi rõ.
