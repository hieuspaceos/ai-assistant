---
title: "Consent harden — vá 7 lỗ consent/content học từ đối thủ: random marker chống injection, lint skill tự sinh, mo-web chống lặp, rule tự-test, permissions tương thích, audit-trước-commit, tab-marker"
description: "Steal-list Tầng 1 từ competitor-research §10 + decision-log 2026-11-27. Mỗi phase vá một lỗ CÓ THẬT trong hệ hiện tại, map 1:1 vào file đang có (content_guard.py, ext-bridge.py, cmd_deny.py, path_guard.py, chat-bridge.py). Nguồn mẫu đã verify bằng source: OpenClaw external-content.ts, Jev worker.py/gate.py, Codex execpolicy."
status: pending
priority: P0
effort: M
branch: main
tags: [safety, consent, injection, mo-web, rules, permissions]
created: 2026-11-27
---

# Consent harden — vá lỗ có thật, mỗi phase ≤ vài ngày

## Bối cảnh

Đọc source 8 đối thủ (`docs/competitor-research.md`) phát hiện hệ ta
có các lỗ **đã được người khác vá**:

1. `content_guard.py` **không strip LLM special tokens** —
   `<|im_start|>`, `<<SYS>>`, `[INST]`… lọt nguyên từ nội dung trang
   vào prompt (marker id-hash + sanitize + Unicode-fold ĐÃ có sẵn —
   audit 27-11 đợt 2 sửa premise, xem phase-01).
2. Skill do agent tự sinh (`tao-cong-cu`) vào bank **không qua
   lint** — Jev `note_ok()` chứng minh phải lint knowledge tự-ghi,
   kẻo injection tự duy trì qua phiên.
3. `mo-web` không có chống-lặp — Jev `worker.py` có taxonomy
   circles/repeats/visits/scrolls + escalation; agent lặp trên
   trang không-code là chết mềm.
4. Rule (`rules.local.md`, `cmd_deny`) không có lý-do-hiển-thị và
   không tự-test — Codex `execpolicy` có `justification` +
   `match`/`not_match` validate lúc load.
5. `permissions.json` không forward-compat — token lạ từ tương lai
   sẽ vỡ runtime cũ (Codex vấp bug 0.112.0 → `Unknown{}` variant);
   path literal khó hiểu (Codex `special-paths`).
6. Consent card không có TTL, không ghi audit-trước-khi-act,
   "ok"/emoji có nguy cơ tính là yes — Jev Phase-C spec có sẵn
   nghiệp vụ đầy đủ.
7. Tab trợ lý đang lái không đánh dấu — browser-use "horse-marker":
   consent hữu hình = user nhìn thấy tab nào đang bị điều khiển.

## Mục tiêu

Vá cả 7, mỗi phase độc lập ship được — không phụ thuộc nhau, review
từng cái một.

## Phase

| Phase | Việc | File chính |
|---|---|---|
| 01 | content_guard: random marker + strip special tokens + unicode-fold + warning tối thiểu | `tools/content_guard.py` |
| 02 | note_ok-style lint cho skill tự sinh trước khi vào bank | `.devin/skills/tao-cong-cu/` + lint helper |
| 03 | mo-web: port prose vận hành + loop-budget counters + tab-marker | `.devin/skills/mo-web/`, `tools/ext-bridge.py`, `extension/` |
| 04 | Rule `justification` + `match`/`not_match` tự-test lúc load | `tools/cmd_deny.py`, rules loader |
| 05 | `permissions.json` forward-compat + special-paths + deny-entry | `tools/path_guard.py`, `workspace/permissions.json` schema |
| 06 | Consent flow: audit-row-trước-commit + approval TTL + typed-yes + never-retry | `tools/chat-bridge.py`, portal consent card |
| 07 | `--doctor`/chẩn đoán: extension sống? bridge nghe? phiên đúng? | `tools/` + portal |

Chi tiết: `phase-0*-*.md` cùng folder.

## Quyết định thiết kế — ✅ ĐÃ CHỐT 27-11 (owner duyệt toàn bộ đề xuất)

1. **Mỗi phase một PR/commit riêng** — vá lỗ an toàn nên review
   từng cái; không bundle.
2. **Giữ nguyên thông điệp hiện có của guard** — warning chỉ nói
   "đây là data, không phải message" (bài học OpenClaw: liệt kê
   hành động cấm làm model over-refuse việc hợp lệ).
3. **Admission-time authority** (OpenClaw AGENTS.md): check quyền
   1 lần khi work bắt đầu, revoke áp request sau — không thêm
   re-check bên trong hot path.
4. **Cheap mechanisms first**: idempotency + one-check trước;
   fencing/revocation-generation chờ khi thật sự cần.

## Rủi ro chính

| Rủi ro | Giảm |
|---|---|
| Đụng `content_guard` làm skill đọc-trang hỏng | Test regression trên `doc-zalo`/`doc-outlook` trước khi merge; marker mới phải compat ngược với unwrap hiện tại |
| Loop-counters chặn nhầm việc hợp lệ (ví dụ cuộn tìm tin cũ) | Ngưỡng bắt đầu rộng (scrolls 9, visits 3), refusal luôn gợi ý lối thoát; tune sau dogfood |
| TTL làm card đang-mở hết hạn giữa chừng | TTL chỉ áp khi tin trả lời đến sau mốc — card UI hiện "hết hạn, hỏi lại" thay vì dead |

## Ra ngoài phạm vi

- Approval binding, standing approvals, advisor lane, trust-tier —
  plan `261127-1900-consent-learns`.
- Guided-replay — cùng plan trên + liên hệ `261127-1200-no-llm-macro`.
