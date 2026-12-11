---
title: "Đảo nổi — mặt trạng thái + duyệt việc luôn thấy: view mini của portal, badge khay khi có card chờ, cửa sổ luôn-on-top opt-in"
description: "Ciiboard chứng minh pattern 'đảo nổi' cho agent AI: thấy việc nào đang chạy/xong/chờ duyệt không cần đổi cửa sổ. Trợ Lý AI khác ciiboard ở chỗ nó CHÍNH LÀ agent (không quan sát agent khác) — điểm đau thật là card xin phép nằm trong tab portal, học viên phải nhớ quay lại đúng lúc. Đảo là mặt HIỂN THỊ thứ hai của state đã có trong bridge, không phải hệ duyệt mới."
status: pending
priority: P2
effort: M
branch: main
tags: [ux, windows, tray, consent, portal]
created: 2026-12-11
depends-on: —
---

# Đảo nổi — trạng thái + duyệt việc luôn thấy

## Bối cảnh

Ciiboard (ciiboard.com) bán một "hòn đảo" mép trên màn hình Windows:
clipboard, gửi file, công cụ office — và giám sát agent AI (Claude Code,
Codex): thấy việc đang chạy/xong/chờ, **duyệt lệnh không đổi cửa sổ**,
điện thoại duyệt từ xa.

Điểm đau tương đương của Trợ Lý AI: não chạy việc dài → card xin phép nằm
trong tab portal → học viên (không biết code, đang làm việc khác) phải
nhớ mở lại tab đúng lúc, kẻo card hết TTL 10 phút. Đảo giải đúng chỗ đó:
liếc mắt biết trợ lý đang làm gì, đang chờ gì.

**Phân biệt với ciiboard**: nó quan sát agent *khác*; mình *là* agent —
đảo của mình hiển thị chính state bridge (turn, perm_pending, queue).
Và nó dành cho dev; mình cho nhân viên văn phòng → đảo phải tối giản,
không dồn tính năng.

**Móng đã có** (plan này chủ yếu là nối dây, ít code mới):

- `/api/poll` đã stream đủ event (`perm`, `perm_done`, `turn`,
  interrupted...) + `perm_pending` ids khi reset — đảo đọc y portal.
- `/api/respond` là đường duyệt duy nhất của card — đảo gọi y, giữ
  nguyên TTL, single-card, Origin check.
- `tools/tray.py` (ctypes) + `win_integrate.py` đã làm cửa sổ/native
  trên Windows; macOS đã có native confirm (`_perm_native_confirm`) —
  tức "bề mặt duyệt ngoài portal" đã là khái niệm quen.
- `silent-worker` (đang in_progress) sẽ làm việc nền + `/api/notify`
  toast xong-việc — càng lý do đảo cần có: làm ngầm thì phải cho
  liếc thấy đang làm.

## Quyết định thiết kế

1. **Đảo KHÔNG phải luồng duyệt mới** — nó đọc `/api/poll` và gọi
   `/api/respond` y hệt chat.html. Bypass precedence (org-deny →
   standing → task-grants → exec-allowlist → card) không đổi. Không
   event-type mới → không động `replay_history` (quy tắc chạy #2).
2. **Phân biệt platform theo NATIVE_GATE**: macOS nút "Đồng ý" phải
   đến từ hộp thoại OS (Origin forge được) → đảo trên mac chỉ là
   status + nút "Mở portal" (hộp thoại native vẫn tự bật như hiện
   nay). Windows (Origin-check) đảo được render nút Đồng ý/Từ chối.
3. **Zero-dep**: view là `web/island.html` tĩnh; cửa sổ là
   `msedge --app=<url>` (Windows portable có sẵn Edge) / Chrome
   `--app` (mac), always-on-top qua ctypes `SetWindowPos` — không
   pywebview, không Electron, không dep mới.
4. **Opt-in, mặc định tắt**: `config.json` `island: true` + toggle
   trong panel Cài đặt. Học viên không biết code — một cửa sổ bật
   sẵn mà không xin là rối.
5. **Thu gọn khi rảnh** (học ciiboard): rảnh → chỉ chấm nhỏ/tên trợ
   lý; đang chạy → hiện việc; có card chờ → nở ra + đổi màu. Auto-ẩn
   khi trình chiếu/toàn màn hình để phase sau nếu cần.
6. **Tray giữ vai trò v0**: không bắt buộc đảo — chỉ cần badge trên
   icon khay khi có card chờ đã đỡ "quên card" rất nhiều.

## Phases

| # | Phase | Nội dung | Link |
|---|-------|----------|------|
| 1 | View đảo | `web/island.html` + `/api/agent-state` endpoint nhỏ — status card, long-poll, chạy trong browser thường | [phase-01](./phase-01-island-view.md) |
| 2 | Badge khay | `tray.py` đổi icon/nhấp nháy khi có card chờ + menu "Mở đảo" | [phase-02](./phase-02-tray-badge.md) |
| 3 | Cửa sổ đảo | `msedge --app` luôn-on-top qua ctypes, opt-in trong Cài đặt, Windows-first | [phase-03](./phase-03-island-window.md) |
| 4 | Duyệt + test | Nút Đồng ý/Từ chối trên đảo (Windows), mac chỉ status+mở portal; unit + e2e trên VM; docs | [phase-04](./phase-04-approve-and-test.md) |

Thứ tự: **01 → 02 → 03 → 04**, tuần tự — mỗi phase chạy độc lập được
(ph-01 xong đã dùng được trong tab browser; ph-02 xong đã hết "quên
card" mà chưa cần cửa sổ). Phase 03/04 có thể gộp nếu thấy nhỏ.

## Rủi ro chính

- **R1**: đảo bypass `NATIVE_GATE` trên macOS → CẤM nút Đồng ý trên
  đảo khi `NATIVE_GATE` (kiểm `/api/agent-state {native_gate: true}`
  → view render "Mở portal" thay nút duyệt). Test bắt buộc trên mac.
- **R2**: cửa sổ luôn-on-top làm phiền → opt-in tắt mặc định; lưu vị
  trí/kích thước; nút thu gọn trong chính view.
- **R3**: `msedge --app` spawn mỗi lần bật → launcher track PID,
  không spawn trùng; tắt cùng app khi Thoát.
- **R4**: `/api/agent-state` lộ tiêu đề card cho ai đọc được → vẫn
  bridge token auth như mọi `/api/*`, loopback-only — không mở rộng
  thông tin so với `/api/poll` vốn đã có.
- **R5**: tray poll gây wake liên tục → poll nhẹ 5–10s, chỉ 1 request
  nhỏ; tắt khi `island`/`tray` không bật.

## Out of scope

- Clipboard history, gửi file mã 6 số, chụp/quay màn hình, theme/skin
  đảo — không thuộc sứ mệnh "agent làm hộ".
- Điện thoại duyệt từ xa — plan `261120-1500-relay-mobile` riêng
  (ciiboard làm y hệt → validate hướng đó, không gộp).
- Notify "xong việc" — `silent-worker` ph-03 `/api/notify` lo.
- Đảo trên Linux, đa màn hình, auto-hide khi present — v2 nếu cần.
