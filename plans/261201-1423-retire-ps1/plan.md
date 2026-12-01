---
title: "Retire .ps1 — bỏ parity PowerShell, Windows chỉ còn đường portable zip"
description: "win-portable-python done nhưng start.bat vẫn gọi .ps1 ở mọi entry point (7 chỗ powershell, gồm 2 inline -Command). Owner chốt 01-12: Windows = portable zip only + sandbox phải giữ → port AgentSpawn (C# nhúng trong chat-bridge.ps1) sang ctypes trước, rồi mới bỏ ~5.000 dòng parity .ps1 + test parity."
status: pending
priority: P1
effort: XL
branch: main
tags: [windows, parity, sandbox, cleanup, ci]
created: 2026-12-01
---

# Retire .ps1 — nghỉ hưu bản parity PowerShell

## Bối cảnh

`261130-0956-win-portable-python` đã ship Python embeddable kèm zip
(verify VM Win11 sạch pass, VirusTotal 0/58). Nhưng `start.bat`
vẫn spawn PowerShell ở **7 chỗ**: 5 file `.ps1` (read-brain :20,
chat-bridge :93, chat-terminal :101, beacon :121, serve :125) + 2
inline `-Command` (RNG sinh bridge.token :54, parse config.json :89).

Quyết định owner (01-12): **Windows = portable zip only.** Không cần
single-file installer (tốn tiền license). Đường "clone repo +
start.bat trên Windows không Python" chết. Đi theo hướng đã có:
`chat-bridge.ps1` bị "đóng băng" từ audit-3 (SECURITY.md:431) —
parity thực chất đã ngừng, mỗi lần port lại chỉ là drift.

## Phát hiện khi audit (01-12) — plan bị phình từ L → XL

`chat-bridge.ps1` **không phải parity thuần**: nó chứa class C#
`AgentSpawn` nhúng (:671-862) — `CreateProcessWithLogonW` + anonymous
pipes + Job Object, spawn não dưới user hạn chế `troly-agent` + NTFS
ACL. Đây là sandbox Windows thật (decision-log audit-v8 :582).
`chat-bridge.py` không có đường tương đương (`_sandbox_wrap` chỉ
`sandbox-exec` = macOS) → xoá ps1 ngay = **mất sandbox**, não chạy
full quyền chủ máy.

Hệ quả phụ thuộc chéo:

- `test-agent-spawn.ps1` trích C# từ `chat-bridge.ps1` (:38) + e2e
  spawn nó (:193) → phải rewrite, không "giữ nguyên".
- `status.json` audit7-fixes có gate "CI Windows chạy
  test-ps1-behavior" → plan này xoá test đó; phải xếp SAU audit7
  qua CI, hoặc đổi gate.
- CI job `test` (ubuntu) cũng chạy `test-parity.py` +
  `test-ps1-behavior.py` — sửa 2 job, không chỉ S4.
- `test-distribution.py:337` assert "≥3 file .ps1" → đổi thành
  whitelist file giữ-lại.

Owner chọn hướng **A: port AgentSpawn sang ctypes** — không ship exe
prebuilt (mất lý do portable né AV), không bỏ sandbox.

## Phạm vi — xoá / giữ

**Xoá (parity, có bản .py):**

| File `.ps1` | Dòng | Thay bằng |
|---|---|---|
| `tools/chat-bridge.ps1` | 4.405 | `chat-bridge.py` + ctypes AgentSpawn |
| `tools/beacon.ps1` | 272 | `beacon.py` |
| `tools/serve.ps1` | 182 | `serve.py` |
| `tools/install-brain.ps1` | 163 | `install-brain.py` |

**Port sang .py rồi xoá .ps1 (wrapper nhỏ):**

- `tools/read-brain.ps1` (60) → `read-brain.py` — reuse `cmd_deny.py`.
- `tools/chat-terminal.ps1` (47) → `chat-terminal.py` — spawn
  `ttyd → term-gate.ps1` giữ nguyên.

**Giữ nguyên (tính năng Windows thật, powershell vẫn là dep):**

- `tools/term-gate.ps1` — **bắt buộc .ps1**: `?arg=` qua `%1` là
  re-lex injection; phụ thuộc bởi `chat-bridge.py:3447` +
  `launcher.py:301`. (`term-gate.sh` giữ cho macOS/Linux.)
- `tools/setup-agent-user.ps1` (254) — tạo user hạn chế + ACL;
  giờ còn cần thiết HƠN vì ctypes dùng chính cred nó tạo.
- `deploy/install*.ps1` — đường admin/B2B; ph-05 quyết deprecate.
- `powershell -STA` trong `chat-bridge.py:3138` — folder-picker OS.
- `tools/term-gate.cmd` — **file chết** (term-gate.ps1:1 "THAY
  term-gate.cmd", không caller) → xoá cùng ph-03.

Giới hạn đã-biết KHÔNG regress (ghi nhận, không sửa): não ở chế độ
Terminal (ttyd → term-gate) chạy quyền user trên cả ps1 lẫn py —
chỉ não chế độ Chat đi qua AgentSpawn.

**Test:** xoá `test-parity.py` (176) + `test-deny-parity.py` (141) +
`test-ps1-behavior.py` (221); rewrite `test-agent-spawn.ps1` → `.py`;
gỡ nhánh/source-assert ps1 trong ~15 file test khác.

## Phases

- **ph-01** port AgentSpawn → ctypes trong `chat-bridge.py`
  (cred DPAPI `.devin/agent-user.cred`, env allowlist, pipes +
  JobObject KILL_ON_JOB_CLOSE). GATE: fakebrain `pong:troly-agent`
  trên VM.
- **ph-02** `start.bat` → `%PY%` (cả 7 chỗ powershell) + port
  read-brain/chat-terminal. GATE: full boot trên VM.
- **ph-03** xoá 4 file parity + quét tham chiếu sót.
- **ph-04** test + CI: xoá 3 parity test, rewrite test-agent-spawn,
  gỡ nhánh ps1 khỏi suite, sửa job `test` + `test-windows`.
- **ph-05** docs + deploy: decision-log entry, gỡ quy tắc port ps1,
  SETUP → portable-only, quyết `deploy/*.ps1` + `TroLyAI.exe`.

Thứ tự bắt buộc: **01 → 02 → 03 → 04 → 05** (mỗi phase có GATE/test
riêng; ph-03 không bắt đầu khi chưa qua GATE VM của ph-02). Ph-04
đợi audit7-fixes qua gate CI Windows trước khi xoá
test-ps1-behavior.

## Chống hồi quy

- Không xoá `term-gate.ps1` / `setup-agent-user.ps1` — `.py` phụ
  thuộc trực tiếp (term-gate) hoặc cred do nó tạo (AgentSpawn).
- `start.bat` fail rõ khi thiếu `%PY%` — in hướng dẫn tải portable
  zip, không fallback `.ps1` hay python hệ thống.
- Không cred `.devin/agent-user.cred` → spawn thường + warn event
  "chạy quyền đầy đủ" (mirror ps1 :995), không kẹt chết.
- BOM compat (chat-bridge.py:301) giữ — file do ps1 tạo vẫn còn trên
  máy học viên cũ.
- `git grep -n "ps1" tools/*.py` cuối plan chỉ còn: term-gate
  spawn, folder-picker `-STA`, comment hợp lệ.

## Test

- ph-01 GATE: `fakebrain.exe` → `pong:troly-agent`; deny-R/W theo
  ACL; kill cây không process mồ côi; thiếu cred → degrade + warn.
- ph-02 GATE: `start.bat` từ zip portable trên VM Win11 → bridge
  :7682, portal :8080, beacon, term-gate đòi mã, não dưới
  `troly-agent`.
- ph-04: suite xanh macOS + CI (ubuntu test job + windows S4 mới,
  `test-agent-spawn.py` verify `pong:troly-agent` trên runner).
- `python3 tools/plan_status.py --check` không lệch.
