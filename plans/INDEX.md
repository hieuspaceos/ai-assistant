# INDEX — Bảng điều khiển plan

Nguồn sự thật cho **thứ tự làm + tiến độ** của toàn bộ plan đang mở.
Quyết định đã chốt: `docs/decision-log.md`. Giải thích chi tiết từng
plan: file `plan.md` trong từng folder.

Quy ước checkbox: `[ ]` chưa làm · `[~]` đang làm · `[x]` xong ·
`[~O]` chờ owner. Khi tick xong một plan → move folder sang
`plans/_done/` (nếu _done đã xoá thì xoá luôn folder — git giữ lịch sử)
và xoá dòng khỏi file này.

Cập nhật: 01-12. Còn 11 plan (count = số dòng `- [` không-`[x]`).

---

## Đợt 1 — Móng an toàn (làm trước, không song song với nhau)

Vá consent + guard trước khi mọi tính năng khác đặt lên nó.

- [x] **`261127-1830-consent-harden`** — vá 7 lỗ hổng xin-phép:
  injection qua nội dung, card hết hạn ngầm, thiếu nhật ký duyệt,
  `doctor.py` tự-chẩn-đoán. Thứ tự phase: **01 → 07 → 04 → 06 → 02 →
  05** (xong hết; ph-03 sang Đợt 2 — folder plan giữ lại vì vậy).
- [~] **`261201-1103-audit7-fixes`** — vá audit-7: parity pick
  `allow_once` cho `.ps1` (4 chỗ drift + latent typed-yes), test
  tự-cô-lập (test-50 restore + `plan_status` default-arg), checkpoint
  cap per-root chống chụp cả ổ, parity-test hành vi `.py↔.ps1`,
  advisor/watchdog `.ps1`, vệ sinh root. Thứ tự phase: **01 → 02 →
  03 → 04 → 05 → 06 → 07** (02 song song 01 được; 05/06 cần harness 04).

## Đợt 2 — Tính năng trên nền an toàn (thứ tự phụ thuộc)

- [~] **`261127-1200-no-llm-macro`** — việc lặp chạy thẳng không tốn
  não. **ph-01 code xong (fs-op + runSteps + 2 workflow macro) —
  GATE: thử nen-anh-web/gom-downloads trên máy thật. ph-02** để
  Đợt 3.
- [~] **`261127-1830-consent-harden` ph-03** — mo-web đếm vòng lặp +
  rewrite prose. **Code xong (ba369b8) — GATE còn mở: chạy lại
  e2e-personal mục D trên browser thật + extension.**
- [x] **`261127-1130-trust-harness`** — hoàn-tác (checkpoint),
  doc-zalo selftest (ph-03). **ph-01 + ph-03 xong** (checkpoint+undo
  `test-checkpoint`; doc-zalo gate kiểm-người-nhận + kiểm-đã-gửi);
  ph-02 xong ở Đợt 3 (skill-verify endpoint `2b2f25f`); còn ph-04 — giữ folder cho spec.

## Đợt 3 — Song song / độc lập (làm khi rảnh, thứ tự tuỳ ý)

- [x] `no-llm-macro` **ph-02** — chip gợi ý "lưu thành công cụ".
- [x] `trust-harness` **ph-02** — skill-verify endpoint.
- [x] `trust-harness` **ph-04** — quyền 15 phút (task grants).
- [~] **`261127-0026-phong-van-upgrade`** — buổi phỏng vấn theo D1–D8;
  prose, độc lập. Giữ tính trò chuyện khám phá (ràng buộc chủ).
- [~] **`261130-0956-win-portable-python`** — bỏ exe PyInstaller,
  ship Python embeddable đã-ký-PSF → né antivirus. ph-01..04 xong
  phần chính: verify trên VM Win11 sạch pass (3 bridge lên, DEPS OK,
  update áp); test bắt được + vá 4 bug PS 5.1 (.Method đầu dòng
  parse-error, GetBytes static .NET7, `??` PS7, doctor cp1252).
  Còn: VirusTotal scan + SmartScreen N=1 (chưa kết luận cert).
- [~] **`261127-1500-silent-worker`** — spike 00 trước → go/no-go.
- [ ] **`261120-1500-relay-mobile`** — điều khiển từ điện thoại;
  cần VPS + sửa bridge-token/chat.html.
- [~] **`261120-1905-keep-moat` ph-02/03** — skill bank hai chiều +
  registry (sau consent-learns 04 để gán `origin`).

## Chờ owner / chờ điều kiện

- [~O] **`261126-1555-1click-b2b`** — code gần xong; còn:
  **E1 nộp extension lên Web Store ← NÚT CỔ CHAI LỚN NHẤT**,
  E2 verify extension ID, E4 cert Windows (chờ win-portable ph-04),
  E5 quyết não công ty.
- [~O] **`261125-1634-ima-pilot`** — in-repo xong; ops: deploy
  `ima-mcp` + chọn 5 nhân viên + lịch pilot.
- [~] **`261126-1707-e2e-personal`** — suite test persona; run 2 xong
  (A–J pass, D partial). Chạy lại mục D sau consent-harden ph-03 và
  sau mỗi đợt vá lớn. F-020 đã vá cả 2 bridge (verify code-level).

---

## Quy tắc chạy (áp cho MỌI phase)

1. Mọi endpoint/logic mới trong `chat-bridge.py` → quyết ngay "port
   `chat-bridge.ps1` hay khai `PY_ONLY_OK`" — ghi trong phase.
2. Event-type mới đẩy lên UI → quyết ngay có lọc khỏi `replay_history`
   không — kẻo zombie-replay sau restart.
3. Card `.perm` trong `chat.html` chỉ có MỘT render — các phase sửa
   nó phải chạy tuần tự, phase sau rebase trên phase trước.
4. Bypass precedence cố định: org-deny → standing(source=user) →
   task_grants → exec-allowlist → card. Không đường nào nhảy luồng.
5. Luật công ty (pack rules, `permissions.json` deny) KHÔNG BAO GIỜ
   bị standing-approval hay task-grant đè — mọi đường tắt dừng ở đây.

## Đo tiến độ nhanh

```
git status plans/            # file nào đang sửa dở
grep -c "\- \[x\]" plans/*/phase-*.md   # phase đã tick trong plan
```
