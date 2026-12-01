---
title: "Retire .ps1 — bỏ parity PowerShell, Windows chỉ còn đường portable zip"
description: "win-portable-python done (verify VM Win11 + VT 0/58) nhưng start.bat vẫn gọi .ps1 ở mọi entry point. Owner chốt 01-12: Windows bắt buộc portable zip (Python embeddable đi kèm) — đường clone-source + start.bat không Python được phép chết → ~5.000 dòng parity .ps1 + ~540 dòng test parity + nhánh ps1 trong ~15 file test trở thành dead code kép phải bảo trì."
status: pending
priority: P1
effort: L
branch: main
tags: [windows, parity, cleanup, ci]
created: 2026-12-01
---

# Retire .ps1 — nghỉ hưu bản parity PowerShell

## Bối cảnh

`261130-0956-win-portable-python` đã ship Python embeddable kèm zip
(verify VM Win11 sạch pass, VirusTotal 0/58). Nhưng `start.bat`
vẫn spawn PowerShell ở **5 chỗ**: `read-brain.ps1` (:20),
`chat-bridge.ps1` (:93), `chat-terminal.ps1` (:101), `beacon.ps1`
(:121), `serve.ps1` (:125) — bản `.py` parity đã tồn tại cho cả 4
server nhưng chưa được dùng trên Windows.

Quyết định owner (01-12): **Windows = portable zip only.** Không cần
single-file installer (tốn tiền license). Đường "clone repo +
start.bat trên Windows không Python" chết.

Hệ quả: mọi file `.ps1` parity là dead code kép — mỗi endpoint/consent
mới phải port tay sang PowerShell (nguồn drift đã vá ở audit-3, 5, 7).
Bỏ parity = xoá cả quy tắc port lẫn hạ tầng test parity.

## Phạm vi — xoá / giữ

**Xoá (parity, có bản .py):**

| File `.ps1` | Dòng | Thay bằng |
|---|---|---|
| `tools/chat-bridge.ps1` | 4.405 | `chat-bridge.py` qua `%PY%` |
| `tools/beacon.ps1` | 272 | `beacon.py` |
| `tools/serve.ps1` | 182 | `serve.py` |
| `tools/install-brain.ps1` | 163 | `install-brain.py` |

**Port sang .py rồi xoá .ps1 (wrapper nhỏ, start.bat phụ thuộc):**

- `tools/read-brain.ps1` (60) → `read-brain.py` — in `cmd|terminal`
  đã validate; reuse `tools/cmd_deny.py` (bản ps1 vốn mirror nó).
- `tools/chat-terminal.ps1` (47) → `chat-terminal.py` — build theme,
  đọc brain + token, spawn `ttyd → term-gate.ps1` (gate giữ nguyên).

**Giữ nguyên (tính năng Windows thật, không có bản .py):**

- `tools/term-gate.ps1` — **bắt buộc .ps1**: `?arg=` qua `%1` trong
  batch là re-lex injection; phụ thuộc bởi `chat-bridge.py:3447` +
  `launcher.py:301`. (term-gate.cmd/.sh giữ theo platform.)
- `tools/setup-agent-user.ps1` (254) — tạo user hạn chế + NTFS ACL.
- `deploy/install*.ps1` — đường cài cũ; ph-04 quyết deprecate hay giữ.
- `tests/test-agent-spawn.ps1`, `tests/fixtures/fakebrain-sleep.ps1` —
  test AgentSpawn cross-user là tính năng thật, giữ (ph-03 quyết lại
  nếu CI S4 đổi).

**Test parity xoá / gỡ nhánh:**

- Xoá hẳn: `test-parity.py` (176), `test-deny-parity.py` (141),
  `test-ps1-behavior.py` (221).
- Gỡ nhánh `.ps1` (parametrize/fixture chạy cả hai bridge): rà lại
  `test-bridges`, `test-consent-flow`, `test-consent-chain`,
  `test-content-guard`, `test-fleet`, `test-gates`, `test-org-rules`,
  `test-approval-bind`, `test-habit`, `test-standing`,
  `test-task-grant`, `test-task-source`, `test-trust-tier`,
  `test-permissions-schema`, `test-distribution` — **~15 file**,
  phần lớn chỉ bỏ nhánh ps1 chứ không xoá file.

## Phases

- **ph-01** `start.bat` → `%PY%` + port 2 wrapper (read-brain,
  chat-terminal). GATE: verify trên Windows VM thật.
- **ph-02** xoá 4 file parity + quét tham chiếu còn sót
  (comments `py↔ps1`, `PY_ONLY_OK` trong chat-bridge.py).
- **ph-03** test + CI: xoá 3 file parity, gỡ nhánh ps1 khỏi suite,
  rewrite job S4 trong `build.yml`.
- **ph-04** docs + deploy: gỡ quy tắc "endpoint mới phải port ps1",
  SETUP/README → portable-only, quyết `deploy/install*.ps1`.

Thứ tự bắt buộc: **01 → 02 → 03 → 04** (xoá file trước khi sửa test
làm suite đỏ; GATE VM ở cuối ph-01 là điều kiện vào ph-02).

## Chống hồi quy

- Không xoá `term-gate.ps1` / `setup-agent-user.ps1` — chat-bridge.py
  và launcher.py phụ thuộc trực tiếp.
- `start.bat` phải fail rõ khi thiếu `%PY%` (không bundle) thay vì rơi
  ngầm về `.ps1` — in hướng dẫn tải portable zip.
- BOM `ï»¿` trong `load_brain`/checkpoint compat (chat-bridge.py:301)
  giữ nguyên — file do ps1 tạo vẫn còn trên máy học viên cũ.
- `git grep -n "ps1\|powershell"` sau ph-02 phải chỉ còn: term-gate,
  setup-agent-user, deploy/, term-gate.cmd, comment lịch sử hợp lệ.

## Test

- ph-01 GATE: chạy `start.bat` trên VM Win11 từ zip portable →
  bridge :7682 trả lời, portal :8080 mở, beacon spawn, tab Terminal
  qua term-gate vẫn đòi mã kết nối.
- ph-03: `python tests/run*.py` (hoặc entry hiện hữu) xanh trên macOS
  + CI windows job xanh mà không còn bước parity.
- `python3 tools/plan_status.py --check` không lệch.
