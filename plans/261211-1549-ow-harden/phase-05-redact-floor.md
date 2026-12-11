# Phase 05 — Scrub secret trong consents + hard-floor ở enforcement

## Lý do

`_audit_consent` ghi `summary[:200]` + `bind.target[:120]` —
title/bind do não sinh, có thể kéo theo chuỗi token/key (VD não
đặt title "gửi Authorization: Bearer abc…"). `audit.py` của
openworker match `_SECRET_KEYS` (token, secret, password,
api_key, authorization, cookie, credential, private_key, raw…)
**substring ở MỌI level lồng nhau** + result chỉ giữ preview.

Và "những việc LUÔN phải hỏi" (gửi tin/email, đăng bài, thanh
toán, xoá, đổi mật khẩu, chạy file tải về…) hiện chỉ là luật
prompt trong AGENTS.md — standing-rule/task-grant ở enforcement
không có list tương ứng. Openworker có "hard floors — human-only,
không mode nào hạ" ở tầng engine.

## Thay đổi

`tools/chat-bridge.py`:

- Mới `_scrub_secrets(text)`: trước khi ghi `summary`/`bind.*`,
  thay chuỗi match pattern secret-value (Bearer/JWT `eyJ…`,
  `sk-…`, token ≥24 ký tự base64-ish, `key=value` với key∈
  `_SECRET_KEYS`-style list) bằng `[redacted]`. Chỉ scrub khi
  GHI row — card vẫn hiện đủ cho học viên.
- Mới `HARD_FLOOR_KINDS`: frozenset kind/regex action LUÔN hiện
  card — không đường nào (standing, task_grant, exec-allowlist,
  typed-đồng-ý, advisor safe) được auto-pass. Seed theo list
  AGENTS.md: `send_message`, `send_email`, `publish_post`,
  `payment|transfer|chuyen.tien`, `delete`, `credential|password
  |oauth`, `run-downloaded` (exec path có provenance=downloaded
  từ ph-02 — free win). Floor check đứng TRƯỚC mọi bypass trong
  luồng quyết (org-deny → **HARD_FLOOR** → standing → grants →
  allowlist → card — floor không đè org-deny, chỉ đè các đường
  tắt).
- `ext-bridge.py`/`mo-web`: kind gửi-tin (Zalo reply, comment)
  map vào `send_message` nếu chưa — audit trail của card phải
  ghi được kind thống nhất.
- `standing.json`: khi match, recheck kind ∉ HARD_FLOOR trước
  khi auto-pass (defence-in-depth kể cả khi rule cũ đã ghi).

## Test

- Consent row cho title chứa `Bearer abc123…` → summary có
  `[redacted]`, không còn chuỗi gốc.
- Standing rule khớp nhưng kind=`send_message` → card VẪN hiện,
  row ghi `floor: send_message` làm lý do không auto-pass.
- Task-grant đang sống + action `delete` → vẫn card.
- Action kind thường (`write_local`) + standing khớp → auto-pass
  bình thường (không hồi quy).
- `tools/audit_verify.py` vẫn verify chain OK sau khi thêm
  field `floor`.
