---
title: "Audit-7 fixes — parity allow_once cho bridge Windows, test tự-cô-lập, checkpoint không chụp cả ổ, và hạ tầng test hành vi .py↔.ps1"
description: "Audit-7 (verify tay 01-12) phát hiện: .ps1 thiếu ưu tiên allow_once ở 4 chỗ auto-duyệt → auto-approve có thể leo thành allow_always; test-bridges 50 làm bẩn permissions.json → 54 đỏ deterministic trên máy TMPDIR lớn; plan_status.py ghi file thật do default-arg binding; checkpoint chụp toàn bộ scope read-write đồng bộ trong /api/prompt; parity test chỉ so interface; advisor vắng và watchdog đơn luồng trong .ps1."
status: pending
priority: P0
effort: L
branch: main
tags: [security, parity, windows, tests, checkpoint, cleanup]
created: 2026-12-01
---

# Audit-7 fixes — vá drift parity + test hygiene + checkpoint scope

## Bối cảnh

Audit-7 (01-12) soi lại toàn bộ consent/checkpoint/test trên hai bridge
`tools/chat-bridge.py` (4.903 dòng) và `tools/chat-bridge.ps1` (4.251
dòng). Mọi claim đã verify đối chiếu code — kết quả:

1. **`.ps1` chưa port audit-3 M1 (ưu tiên `allow_once`).** `.py` có
   `_pick_allow` (:967); `.ps1` lấy `allow*` đầu tiên ở **4 chỗ auto-
   duyệt**: standing :1216, task-grant :1245, exec-allowlist :1300,
   `__task_grant__` :3470. Não xếp `allow_always` lên đầu → auto-duyệt
   trên Windows trả `allow_always` → não ngừng hỏi `request_permission`
   → bypass toàn bộ consent pipeline phần còn session. Chỗ typed-yes
   (:2744 ↔ `.py` :3610) **cả hai bên cùng** lấy `allow*` đầu — latent
   bug chung, không phải drift.
2. **Checkpoint chụp toàn bộ scope read-write** — `_ckpt_scope` (.py
   :364, .ps1 `Get-CkptScope`) gồm workspace/ + mọi folder `read-write`
   trong permissions.json. Grant `~/Downloads` RW → copy file cá nhân
   ngoài việc vào `.trash/checkpoints/`; chạy **đồng bộ** trong
   `/api/prompt` (.py :3715, .ps1 :2808) → latency prompt = thời gian
   quét+copy.
3. **Test không tự-cô-lập.** `test-bridges` test 50 (:1078) grant RW
   lên `dirname(wd)` = cả `$TMPDIR`, không restore → test 54 cùng `wd`
   bị `_checkpoint_begin` quét cả TMPDIR → `urlopen(8s)` timeout →
   54b/54d/54e đỏ deterministic trên máy dev, xanh trên CI (TMPDIR
   nhỏ). `plan_status.py` có bug default-arg: `load_entries(fp=STATUS_FP)`,
   `save_entries(fp=STATUS_FP)` bind đường dẫn thật lúc def-time →
   `test-plan-status` redirect `ps.STATUS_FP` vô dụng, `cmd_set` ghi
   `updated` lên `plans/status.json` thật.
4. **Parity test chỉ so interface** (endpoint names, CSP suffixes,
   secrets keys, deny-list) — pick-order/watchdog/grant/advisor không
   có đường nào so `.py ↔ .ps1` → drift kiểu mục 1 tái diễn.
5. **`.ps1` thiếu advisor lane** — chỉ giữ field `advisor` khi rewrite
   brain.json (:3398), không bao giờ spawn (`.py` lane :2020+). Windows
   mất tính năng im lặng.
6. **Watchdog `.ps1` chỉ tick khi có request** (:2469-2482) — portal
   tab đóng/freeze thì lượt kẹt không tự gỡ (comment đã thừa nhận).
7. **Vệ sinh root** — `troly-ext.zip`, `troly.spec` là leftover
   untracked (đã gitignore); `index.html` (tracked) là dead-file:
   `serve.py:116` + `serve.ps1:66` map `/` → `/web/index.html` trực
   tiếp, `troly.spec` datas không bundle, không code nào tham chiếu —
   chỉ còn trong deny-list `gen-sandbox.py:308`. Header INDEX "Còn 13
   plan" lệch thực tế (10 chưa-xong).

## Mục tiêu

- Windows không thể tự leo `allow_once` → `allow_always` ở bất kỳ
  đường auto-duyệt nào (4 chỗ drift + typed-yes hai bên).
- `python3 tests/test-bridges.py` chạy xanh trên máy dev có `$TMPDIR`
  lớn lẫn CI — test nào cũng trả repo/môi trường về y như cũ.
- Checkpoint không bao giờ ngốn hàng trăm MB / chặn prompt chục giây:
  cap per-root + cảnh báo rõ khi scope quá lớn.
- Drift hành vi `.py ↔ .ps1` tương lai bị test bắt, không chờ audit.
- Windows không còn tính năng "mất im lặng": advisor có cảnh báo rõ,
  watchdog tự gỡ lượt kẹt kể cả khi portal không poll.

## Phase

| Phase | Việc | Phụ thuộc |
|---|---|---|
| 01 | `Pick-AllowOption` trong `.ps1` + vá 4 chỗ drift + typed-yes cả hai bên | — |
| 02 | Test 50 restore permissions.json; `plan_status.py` sửa default-arg binding | — (song song 01 được) |
| 03 | Checkpoint: cap per-root + warn khi scope lớn (cả hai bridge) | 02 (test phải xanh đã rồi mới đụng checkpoint) |
| 04 | Parity test hành vi: harness static + pwsh-gated vectors | 01 (helper phải tồn tại để so) |
| 05 | Advisor `.ps1`: warn không-im-lặng (port đầy đủ = quyết trong phase) | 04 |
| 06 | Watchdog `.ps1` tự-tỉnh: `GetContextAsync` + `WaitOne` thay blocking `GetContext` | 04 |
| 07 | Vệ sinh root + sửa count INDEX | — |

Chi tiết: `phase-01-pick-once-ps1.md`, `phase-02-test-isolation.md`,
`phase-03-checkpoint-scope.md`, `phase-04-parity-tests.md`,
`phase-05-advisor-ps1.md`, `phase-06-watchdog-ps1.md`,
`phase-07-repo-hygiene.md`.

## Quyết định thiết kế — ✅ ĐÃ CHỐT 01-12

1. **typed-yes sửa CẢ HAI bên.** Chỗ :2744/.py:3610 không phải drift
   nhưng cùng latent bug M1: gõ "đồng ý" mà option đầu là
   `allow_always` → leo quyền. Thêm tham số `fallback`/`NoFallback`
   thay vì viết pick riêng — một helper duy nhất hai chế độ.
2. **KHÔNG thu hẹp scope checkpoint về workspace/.** Đổi scope = đổi
   semantics "Hoàn tác" (folder được cấp RW phải undo được). Thay vào:
   cap per-root (files+bytes) → root vượt cap bị skip có ghi
   `skipped_root` trong manifest + warn card tường minh; nút Hoàn tác
   vẫn cover phần còn lại. Kèm cảnh báo lúc grant RW folder to.
3. **KHÔNG làm async checkpoint.** Race "não sửa file giữa lúc chụp" là
   lý do nó đồng bộ (comment :3716). Fix latency bằng cap + scan rẻ
   (hardlink phần không đổi đã có), không bằng nới race.
4. **Watchdog `.ps1`: `BeginGetContext` + `WaitOne(1s)`** thay blocking
   `GetContext` — loop tự tỉnh mỗi giây tick watchdog/expire, giữ
   nguyên state đơn luồng (không runspace/Timer phụ có thể đụng
   `$script:*` từ luồng khác).
5. **Advisor `.ps1` v1 = warn-event một lần** khi `brain.json.advisor`
   tồn tại ("advisor chưa hỗ trợ trên Windows — card vẫn hiện bình
   thường"). Port đầy đủ (Acp read-only thứ hai) chỉ làm nếu advisor
   thật sự được dùng — hiện brain.json mặc định không cấu hình.
6. **Behavioral test `.ps1` phải chạy được khi không có pwsh.** Máy
   dev macOS không có pwsh → hai tầng: static parity checks (regex/
   constants — chạy luôn) + harness pwsh-gated (skip-if-absent, CI
   Windows chạy thật).

## Rủi ro chính

| Rủi ro | Giảm |
|---|---|
| Đổi pick-order làm test/flow cũ kỳ vọng `allow*` đầu đỏ | Vector test ph-01/ph-04 phủ 4 lane; audit `allow:<id>` trong consent log không đổi format |
| Cap per-root bỏ chụp folder cần undo | `skipped_root` trong manifest + warn card + `checkpoint` event đánh dấu "partial" — không im lặng |
| `BeginGetContext` đổi lifecycle listener | `WaitOne` giữ semantics blocking; stop vẫn qua `IsListening`; close path giữ nguyên |
| Test redirect `STATUS_FP` sau fix vẫn ghi file thật ở path khác | ph-02 thêm assert byte-content file thật bất biến qua section test |
| Vá typed-yes `.py` phá parity với `.ps1` chưa vá | ph-01 vá hai bên cùng commit — không tách |

## Ra ngoài phạm vi

- **C1 chia module chat-bridge** (~9.150 dòng ×2) — plan riêng sau khi
  ph-04 đủ mạnh; refactor không có behavioral-parity-net là tự sát.
- **D1 nộp extension lên Web Store** — đã là E1 trong
  `261126-1555-1click-b2b` (nút cổ chai, chờ owner) — không nhân bản.
- **D2 OAuth terminal / D3 SmartScreen** — đã document ở SETUP.md +
  runbook; cert sống ở `261130-0956-win-portable-python` ph-04.
- Comment/docs tiếng Việt — giữ nguyên, đúng audience.
