---
title: "Harness lessons — áp research agent-harness 11-2026 vào repo: ritual đọc-sổ mở session, status.json machine-state, brain quirks, consent ledger hash-chain (external verifiability — điểm trống cả ngành), task artifacts kiểu Anthropic initializer/worker"
description: "Steal-list từ đợt survey harness 30-11. Repo này bản chất là một agent harness (chat-bridge=loop, ext-bridge=tools, skills=extension surface, permissions/connections=state ngoài context) nên các bài của Anthropic 'Effective harnesses for long-running agents', Cursor×OpenAI 'model quirks in harness', Cognition 'multi-agent single-writer', arXiv 2609.00006 (giải phẫu 11 harness) và arXiv 2608.23953 (convergence — gap duy nhất: external verifiability) áp thẳng vào được. 4/5 phase là prose+config rẻ; chỉ ph-04 đụng write-path consents.jsonl."
status: pending
priority: P2
effort: M
branch: main
tags: [harness, plans, consent, brain, docs, audit]
created: 2026-11-30
---

# Harness lessons — steal research harness vào repo

## Bối cảnh

Đợt survey 30-11 (Anthropic, OpenAI/Codex, xAI, Google, Cognition,
2 paper arXiv giải phẫu 11 coding-agent harness) cho thấy repo này
đã đi đúng nhiều bet: SKILL.md thắng MCP (9/11), không framework
không embeddings (11/11), brain đổi qua ACP = harness hosting,
state ngoài context window. Nhưng có 5 bài học cụ thể chưa áp:

1. **Ritual "get up to speed"** (Anthropic): agent session mới
   quên sạch — phải có quy trình cứng đọc sổ trước khi làm. Ta có
   sẵn sổ (`plans/INDEX.md`, `docs/decision-log.md`, phase files,
   git log) nhưng AGENTS.md chỉ nói lỏng "mở INDEX trước".
2. **State máy-ghi nên là JSON** (Anthropic): model ít tự ý sửa
   file JSON hơn Markdown — feature list của họ dùng JSON vì lý do
   đó. INDEX.md checkbox `[x]` do agent tự sửa = rủi ro tick bừa.
3. **Model quirks kept as data** (Cursor×OpenAI + arXiv 2608.23953):
   model chạy tốt nhất trong harness giống môi trường training
   (Codex shell-forward). `brain.json` đổi não tự do nhưng không
   ghi "tính khí" não → user đổi Codex vào chat-mode thấy "dở"
   mà không hiểu sao.
4. **External verifiability = gap toàn ngành** (arXiv 2608.23953):
   không harness nào có record tamper-evident để bên thứ ba kiểm
   chứng "ai duyệt gì lúc nào". Ta đã có `consents.jsonl`
   (consent-harden ph-04) + `ed25519.py` sẵn → xâu hash vào log
   là có thứ Claude Code/Codex chưa làm; điểm bán B2B (kiểm toán).
5. **Initializer/worker + task artifacts** (Anthropic): việc dài
   nhiều session cần feature list + progress file + cách resume —
   chat history/compaction không đủ. Map sang học viên: task
   folder trong `workspace/` cho việc kéo dài >1 session.

## Mục tiêu

- Mọi session dev bắt đầu bằng ritual đọc-sổ cố định — không
  phụ thuộc agent có "nhớ" hay không.
- Trạng thái plan do máy đọc/ghi nằm trong JSON; INDEX.md còn
  vai trò bảng người đọc.
- Mỗi preset não có ghi chú tính khí — đổi não không còn là hộp đen.
- `consents.jsonl` chống sửa-lùi: thêm `seq` + `prev` hash-chain
  + tool verify offline.
- Việc học viên kéo dài nhiều session có task folder chuẩn —
  pattern này cũng ghi sẵn vào silent-worker plan để tái dùng.

## Phase

| Phase | Việc | Phụ thuộc |
|---|---|---|
| 01 | Ritual get-up-to-speed trong AGENTS.md (dev session) | — |
| 02 | `plans/status.json` machine-state + `tools/plan_status.py` checker | — (ritual 01 sẽ nhắc đọc file này nếu có) |
| 03 | `brain.json` thêm `quirks` + ghi chú per-preset | — |
| 04 | Consent ledger hash-chain: `seq`+`prev` trong consents.jsonl + `tools/audit_verify.py` | rebase trên consent-learns nếu write-path đổi; port cả .ps1 (quy tắc #1 — audit là tính năng safety, không PY_ONLY_OK) |
| 05 | Task artifacts convention (`workspace/tasks/<slug>/`) + cập nhật silent-worker plan | 01 |

Chi tiết: `phase-0*-*.md` cùng folder.

## Quyết định thiết kế

1. **INDEX.md không bị thay** — status.json là bản máy, INDEX.md
   là bảng người đọc; rule: tick INDEX luôn kèm
   `plan_status.py --set` để hai bản không lệch.
2. **Hash-chain chỉ verify offline, không fail-closed trong hot
   path** — nếu chain vỡ mà chặn ghi thì một dòng lỗi = brick cả
   app; verify là tool báo cáo (kiểm toán), không phải gate.
3. **`quirks` là text hiển thị, không bao giờ feed vào
   cmd/args/terminal** — khỏi qua Clean-Brain/deny-list.
4. **Task artifacts là convention mềm** — agent tự quyết khi nào
   việc đủ dài (ngưỡng: >1 session hoặc >5 bước), không auto-tạo.

## Rủi ro chính

| Rủi ro | Giảm |
|---|---|
| status.json ↔ INDEX.md lệch nhau (hai nguồn sự thật) | `plan_status.py --check` chạy trong test suite + rule "tick là gọi --set" |
| Hash-chain làm append chậm (đọc tail mỗi ghi) | Giữ last-hash trong memory, rebuild 1 lần lúc boot — O(1)/ghi |
| `quirks` bị coi là lời hứa tính năng | Ghi rõ là "ghi chú kinh nghiệm", hiển thị trong Settings/onboarding dạng note |
| Task folder sinh rác trong workspace | Convention chỉ cho việc dài; task xong có thể move sang `workspace/tasks/_done/` |

## Ra ngoài phạm vi

- Không build silent-worker trong plan này — chỉ ghi pattern vào
  plan `261127-1500-silent-worker` để spike sau áp.
- Không đổi semantics consent (bypass precedence quy tắc #4 giữ
  nguyên) — ph-04 chỉ thêm field vào audit log.
- Không làm collector-side verify của chain trong plan này —
  `audit_verify.py --export` chỉ xuất báo cáo, upload fleet để sau.
