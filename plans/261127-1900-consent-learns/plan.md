---
title: "Consent learns — biến mỗi lần duyệt thành tài sản: approval binding chống TOCTOU, standing approvals theo ngưỡng, advisor lane model rẻ soi model đắt, trust-tier cho pack công ty, guided-replay cho walkthrough"
description: "Steal-list Tầng 2 từ competitor-research §10 + decision-log 2026-11-27. Bốn pattern lặp ≥3 lần độc lập trên thị trường (binding, model-rẻ-soi, standing consent, trust-tier) — đây là phần moat compounding, không phải vá lỗ. Điều kiện tiên quyết cho always-on sau này: task.source scopes authority."
status: pending
priority: P1
effort: L
branch: main
tags: [safety, consent, moat, brain, packs, replay]
created: 2026-11-27
---

# Consent learns — consent tích luỹ thành tài sản

## Bối cảnh

Plan `261127-1830-consent-harden` vá lỗ. Plan này xây phần moat:
**mỗi lần học viên duyệt phải làm lần sau dễ hơn**, và công ty
harvest được know-how. Năm pattern đã verify bằng source ở ≥3
đối thủ độc lập — không phải ý hay riêng:

1. **Approval binding** (OpenClaw exe-path/argv-hash, Jev `bind()`,
   Codex hashline `#TAG`): approval gắn vào content đã thấy —
   đổi gì là hết hiệu lực. Consent không bind = consent giả
   (TOCTOU).
2. **Standing approvals** (Jev `standing()`): "đừng hỏi dưới N
   trên site X" — pass chỉ khi cart/total/mọi-money-line khớp và
   ≤ cap, trang sót gì thì hỏi lại. Consent học từ approve, hữu
   hình.
3. **Advisor lane** (OpenClaw `auto`, Claude `permission-mode
   auto`, omp `advisor`): model rẻ đọc mỗi turn, inject
   aside/concern/blocker — đệm trước khi có standing approvals.
4. **Trust-tier** (Claude `sec-default`/`managed-only`, OpenClaw
   caller-scoped): pack công ty > skill agent-sinh > skill
   user-cài; `managed-only` tắt instruction cá nhân.
5. **`task.source` scopes authority** (Jev Phase-C): run do
   schedule/watch khởi động không dùng standing approval —
   điều kiện tiên quyết cho always-on.

## Mục tiêu

- Consent card bind vào nội dung đã thấy — site đổi/đổi số tiền/
  đổi người nhận thì approval hết hiệu lực.
- Học viên nói "lần sau đừng hỏi chuyện này" → rule per-site
  lưu được, và chỉ áp cho run do chính họ bật.
- Brain yếu được advisor rẻ soi trước khi hỏi user.
- Pack công ty luôn thắng instruction cá nhân, fail-closed.

## Phase

| Phase | Việc | Phụ thuộc |
|---|---|---|
| 01 | Approval binding: card bind control + host + content-hash + snapshot | consent-harden 06 (consents.jsonl có sẵn audit-id để bind) |
| 02 | Standing approvals: `standing()` per-site rule + re-check money-lines | 01 |
| 03 | Advisor lane: `brain.json` thêm role advisor + fallback chain | — |
| 04 | Trust-tier: `apply-pack` prepend/append/managed-only + lint khi unpack | consent-harden 02 (skill_lint) |
| 05 | Guided-replay: walkthrough run-log → preferred-choice (không phải macro cứng) | no-llm-macro 01 (macro engine là sibling, replay là model-side) |
| 06 | `task.source` + restart semantics + cron-creator-authority groundwork | 01, 02 — chỉ groundwork schema, không build scheduling |

Chi tiết: `phase-0*-*.md` cùng folder.

## Quyết định thiết kế — ✅ ĐÃ CHỐT 27-11 (owner duyệt toàn bộ đề xuất)

1. **Binding hash = host + control-label + content-hash của
   summary đã duyệt** — không bind vào raw DOM (fragile). Jev
   `bind()` bind vào "control + host + tiền + cart" — map sang
   ta: action-type + host + summary-hash.
2. **Standing approval = rule JSON trong `workspace/`** (user
   sở hữu, export được, lint được — cùng tư tưởng skill bank);
   không lưu trong bridge state.
3. **Advisor chạy song song, không chặn turn** — inject nhận xét
   vào transcript chứ không serial hoá; blocker thì escalate.
   Fallback chain: advisor chết → turn chạy tiếp không advisor
   (không fail-open hành động, chỉ mất lớp soi).
4. **`task.source` chỉ groundwork** (field + enum + deny-standing
   cho source≠user) — không build scheduler trong plan này.

## Rủi ro chính

| Rủi ro | Giảm |
|---|---|
| Binding quá chặt → card hỏi lại liên tục | Bind vào summary-semantic (host+action+đối tượng+giá trị), không bind pixel/DOM — Jev bind "cart+money-lines", không bind layout |
| Standing approval bị lợi dụng (trang giả số tiền nhỏ để pass cap) | Re-check toàn bộ money-lines trên trang; sót dòng nào → hỏi lại (Jev: parser chưa-thấy-gì-lạ mới được auto-pass) |
| Advisor chặn nhầm việc hợp lệ | Advisor chỉ inject aside/concern — quyền dừng cuối vẫn là consent card của user; blocker chỉ là gợi ý "nên hỏi" |
| Trust-tier phá skill tự sinh của cá nhân | Mặc định không bật `managed-only` — chỉ pack công ty gắn flag mới ép |

## Ra ngoài phạm vi

- Scheduler/watch/suggestion engine thật — chỉ groundwork ở
  phase 06.
- Decision layer typed-choice (Jev `jev.py`) — tầng 3, cần tái
  cấu trúc contract với brain.
- Secret-via-one-time-link, bench-infra — tầng 3.
