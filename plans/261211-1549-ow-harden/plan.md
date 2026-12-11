---
title: "OW harden — vá 5 lỗ consent/sandbox học từ audit OpenWorker: advisor fixed-vocab facts, provenance file-do-não-viết, inert-write tier, egress allowlist + wall-verify, redact+hard-floor"
description: "Steal-list từ audit sâu andrewyng/openworker (clone /tmp/openworker-read, 2026-12-11). Mỗi phase vá một lỗ CÓ THẬT: advisor đọc untrusted title, exec card mù provenance, .sb mở mọi egress, spawn fail-open khi thiếu sandbox-exec, consents không scrub secret, thiếu hard-floor ở enforcement."
status: pending
priority: P0
effort: M
branch: main
tags: [safety, consent, advisor, sandbox, audit]
created: 2026-12-11
---

# OW harden — vá lỗ có thật, mỗi phase độc lập ship được

## Bối cảnh

Audit repo `andrewyng/openworker` (AI coworker desktop, cùng bài
toán nhưng cho người biết kỹ thuật) phát hiện hệ ta có các lỗ họ
**đã vá và ghi lại lý do** trong code:

1. **Advisor đọc untrusted text** — `_advisor_ask` gửi
   `title[:200]` trần vào não phụ (`chat-bridge.py:2229`). Title
   action có thể mang text từ nội dung ngoài (tên trang/hội thoại/
   file não tự đặt) → người chấm bị inject đúng chỗ cần tỉnh nhất.
   Openworker (`review_facts.py`) chỉ cho reviewer nhận **fact
   vocabulary cố định do code tính** — không chữ nào agent kiểm
   soát đi tới người chấm.
2. **Exec card mù provenance** — não viết/tải `x.py` rồi xin chạy
   `python x.py`: card không nói file đó từ đâu. Openworker
   (`provenance.py`) ghi file agent viết/tải trong session và render
   một dòng `"x.py was created by the agent 2 steps ago"`. Ta có
   lợi thế: checkpoint `↩ Hoàn tác` đã snapshot writable folders —
   diff snapshot là sẵn provenance.
3. **`.sb` mở egress mọi host** — `gen-sandbox.py` phát
   `(allow network-outbound)` không giới hạn. Openworker bắt mọi
   traffic qua local proxy chỉ mở host được tick.
4. **Spawn fail-open** — `_sandbox_wrap` trả `argv` trần khi thiếu
   `sandbox-exec`/gen profile lỗi (comment đã tự nhận "spawn não
   KHÔNG Seatbelt"). Openworker verify wall **từ trong** sandbox
   trước khi cho session chạy; không đạt → refuse.
5. **Audit row + thiếu hard-floor** — `_audit_consent` ghi
   `summary[:200]` không scrub chuỗi dạng-token; và chưa có list
   "không đường tắt nào được auto-pass" ở tầng enforcement (rule
   "LUÔN phải hỏi" hiện chỉ sống trong AGENTS.md = prompt-level).

## Mục tiêu

Vá cả 5. Mỗi phase độc lập, review/commit riêng. Không đụng luồng
bypass precedence đã chốt (org-deny → standing → task_grants →
exec-allowlist → card) — các phase chỉ THÊM fact/tier/trước-card,
không thêm đường nhảy.

## Phase

| Phase | Việc | File chính |
|---|---|---|
| 01 | Advisor payload: fixed-vocab facts + bọc title là data | `tools/chat-bridge.py` (`_advisor_ask`) |
| 02 | Provenance: file não viết/tải → dòng fact trên card | `tools/chat-bridge.py` (checkpoint diff) |
| 03 | Inert-write tier: write "trơ" → advisor nhãn safe / gợi ý auto | `tools/chat-bridge.py` + `workspace_safety`-style helper |
| 04 | Egress allowlist trong `.sb` + verify wall sau spawn | `tools/gen-sandbox.py`, `tools/chat-bridge.py` |
| 05 | Scrub secret trong consents + hard-floor list enforcement | `tools/chat-bridge.py`, `tools/cmd_deny.py` |

Chi tiết: `phase-0*-*.md` cùng folder. Scheduler/attendance-inbox +
memory tools là plan riêng (khác nền), không nằm đây.

## Quyết định thiết kế

1. **Fact do code tính, không phải model** — mọi fact cho advisor/
   card sinh từ code (host-match, git-state, provenance, plan-step)
   bằng vocabulary cố định; model chỉ được đọc, không được phát
   biểu fact. Bài học openworker: model check lookalike-domain sai
   (`github.com.evil.example`), code thì không.
2. **Fail về phía thận trọng** — fact không tính được → không có
   dòng (giữ hành vi cũ), KHÔNG fact "an toàn" mặc định. Miss chỉ
   mất tiện, không mất an toàn.
3. **Phase 03/04/05 chạm card `.perm` → tuần tự**, rebase trên
   nhau (quy tắc chạy INDEX mục 3). Phase 01/02 chỉ thêm dòng fact
   vào card, vẫn kể là chạm render → giữ tuần tự luôn cho chắc.
4. **Không bản PowerShell** — parity đã nghỉ hưu.
5. Bài học chép nguyên từ openworker (đã trả giá): `.html/.svg/
   .xml/.pdf` KHÔNG tính là "file trơ"; JSON/YAML/config-runners
   (requirements.txt, CLAUDE.md, Makefile…) loại khỏi inert-tier;
   secret-key match ở MỌI level lồng nhau khi redact.

## Chống hồi quy

- Mỗi phase có mục Test riêng trong file phase.
- Chạy lại `tests/` liên quan consent/sandbox sau mỗi phase;
  e2e-personal mục D sau khi đợt này đóng (theo note INDEX).
