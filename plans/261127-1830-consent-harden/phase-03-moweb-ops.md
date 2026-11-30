# Phase 03 — `mo-web`: prose vận hành + loop-budget counters + tab-marker

## Lý do

Ba món cùng thuộc "vận hành trình duyệt":

1. **Prose vận hành** — `.devin/skills/mo-web/SKILL.md` là prompt
   text. Browser-use `agent/prompt.py` (~84 dòng, đã battle-test)
   nén sẵn: AX-tree discovery, click qua tâm content, never
   force-click qua overlay, `<select>` native set-value +
   dispatch events (không bao giờ click), downloads-listing,
   no blind-peek, never-replay-uncertain. Chỉ cần adapt sang
   primitive ext-bridge của ta — sửa prose, không đụng code.
2. **Loop-budget counters** — ta không có chống-lặp nào. Jev
   `worker.py` `track_loop()`+`forbidden()`: `circles` (cùng
   step cùng page-state), `repeats` (cùng step page-đứng),
   `presses`, `visits`, `undos` (A→B→A), `path_budget` per
   host+path (hỏi ở PATH_ASK, halt ở PATH_HALT, hỏi không reset
   đếm), `scrolls-in-a-row` N lần không-ra-gì → bắt đổi chiến
   thuật. Agent lặp trên trang không-code là chết mềm khó thấy
   nhất.
3. **Tab-marker** — browser-use đánh dấu tab agent đang lái
   ("horse-marker"). Consent hữu hình = học viên nhìn thấy tab
   nào trợ lý đang điều khiển.

## Thay đổi

- `.devin/skills/mo-web/SKILL.md`: viết lại mục vận hành theo
  prose browser-use — quy trình status→tabs→snapshot→act→
  re-snapshot; luật `<select>`; luật never-replay-uncertain;
  recovery kiểu incident-report.
- `tools/ext-bridge.py`: bộ đếm loop theo phiên-tab — dict
  `{(tab, path): counters}`; action vượt ngưỡng → trả
  `{"error": "loop_detected", "kind": ..., "hint": "..."}`
  (hint kiểu Jev: "đổi hướng: LOOK / OPEN_URL / hỏi học viên").
  Counters reset theo navigation thật (url đổi), không reset
  khi hỏi user.
- **SPA không đổi URL (audit 27-11 v4):** Zalo/Sheets/Outlook là
  SPA — url KHÔNG đổi khi user chuyển hội thoại/sheet → reset
  theo navigation *không bao giờ cháy* trên đúng các app hay dùng
  nhất. Phải thêm reset-signal thứ hai: url-fragment/hash đổi,
  hoặc `query`/snapshot trả state-hash khác (vùng nội dung đổi
  = coi như "trang mới"). Ngưỡng per-action-type: scroll cùng
  path ngưỡng cao (đọc hội thoại dài là legit), click cùng
  element ngưỡng thấp (bấm nút chết).
- **ext-bridge chỉ có .py** — máy chạy ps1-runtime (source-mode
  Windows không Python) không có ext-bridge nào → phase này
  tự động chỉ áp cho runtime có extension; ghi chú trong
  test-parity không cần entry (không endpoint mới).
- **Phụ thuộc (audit 27-11):** nếu `silent-worker` phase-01 (agent
  window) land trước → key counter phải theo `scope` (agent-window
  vs user-window) thay vì chỉ `(tab, path)` — tab trong cửa sổ
  agent không được đếm chung với tab user cùng path.
- `extension/`: inject badge/favicon-dot trên tab đang bị bridge
  điều khiển; gỡ khi tab giải phóng.

## Test

- Kịch bản lặp: mô phỏng query/click cùng phần tử >3 lần →
  bridge trả `loop_detected` kèm hint.
- Scroll liên tiếp >9 không thấy gì mới → bị chặn, gợi ý đổi
  hướng.
- Tab-marker xuất hiện khi bridge act, biến mất khi xong.
- Regression: `doc-zalo` cuộn tìm tin cũ (scroll hợp lệ nhiều
  lần) không bị chặn oan — nếu bị, tăng ngưỡng trước khi merge.
- **GATE (audit 27-11 v4):** prose SKILL.md không có test
  coverage — agent bảo thủ hơn có thể từ chối bước đang chạy
  được. Sau phase này BẮT BUỘC re-run e2e-personal mục D
  (doc-zalo/doc-outlook end-to-end) trước khi coi là xong.

## Kết quả (code xong — commit ba369b8; GATE e2e chưa chạy)

- `ext-bridge.py`: `loop_gate`/`loop_after` — circle/scroll-edge/
  scroll-streak/undos/PATH_ASK(30)/PATH_HALT(60) theo (tab,
  host+path); reset khi url đổi, fragment đổi (SPA), hoặc
  content-hash đổi; counter key-mồi migrate khi biết url thật.
  `loop_detected` trả hint + emit_event.
- `extension/`: tab-marker — badge "AI" cam + chấm "Trợ lý AI đang
  điều khiển" góc trang, re-arm 30s, tự gỡ.
- `mo-web/SKILL.md`: rewrite mục vận hành (<select>, never-replay,
  loop_detected, incident-report). Lint ok, mirror pack vi.
- Test: `tests/test-moweb-loop.py` PASS (17 check).
- **GATE còn mở:** re-run `e2e-personal` mục D (doc-zalo/
  doc-outlook end-to-end trên browser thật + extension) — không chạy
  tự động được, cần máy có extension + phiên Zalo/Outlook đăng nhập.
