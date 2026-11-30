# Phase 06 — Consent flow: audit-trước-commit + approval TTL + typed-yes + never-retry

## Lý do

Jev Phase-C spec + `gate.py` có nghiệp vụ consent mà ta thiếu:

1. **Audit row TRƯỚC khi act** — Jev ghi "sắp làm gì + ai duyệt"
   trước khi bấm; commit-in-flight mà crash thì vẫn còn dấu. Sau
   act, so sánh kết-quả-thật vs đã-duyệt → mismatch flag.
   Hiện ta log sau-hành-động, mất dấu vụ "đã bấm nhưng chết giữa
   chừng".
2. **Approval TTL** — yes đến >60' sau câu hỏi không dùng (page
   đã đổi); reload hỏi lại.
   **Sửa premise (audit 27-11 v4):** card pending của ta ĐÃ hết
   hạn — `PERM_TTL = 600` (`chat-bridge.py:367`), quá 10' rec bị
   prune và `/api/respond` trả lỗi. Lỗ thật là: card **chết ngầm**
   — UI không nói "hết hạn — hỏi lại", audit không ghi, não không
   biết phải hỏi lại. Phase này giữ mục tiêu nhưng sửa khung:
   biến silent-death thành expired-state tường minh + audit.
3. **Typed-yes rules** — chỉ tính yes khi: đúng một approval mở
   + nó là tin cuối + chữ tường minh ("đồng ý", "gửi đi").
   "ok"/"ừ"/emoji/voice-note không bao giờ tính → bắt bấm nút.
4. **Never-retry commit + watch()** — sau bấm gửi/đăng/thanh-toán:
   observe site xác nhận; unclear → halt báo user, KHÔNG retry
   (retry = nguy cơ làm 2 lần). Đã có trong trust-harness
   phase-03 cho `doc-zalo`; phase này lan luật sang `dang-bai`,
   `zalo-oa`, `seo-meta` — và lên tầng bridge: endpoint act
   loại-commit trả kèm `watch` hint.

## Thay đổi

- `tools/chat-bridge.py`: `pending_approvals` thêm `asked_at`,
  `expires_at`, `audit_id`; khi nhận answer → check TTL + typed-
  rules trước khi resolve; ghi audit-row vào `.logs/consents.jsonl`
  TRƯỚC khi forward quyết định.
- Portal consent card: hiện đếm ngược TTL; hết hạn → card chuyển
  "hết hạn — hỏi lại" (không dead UI). Tái dùng `.perm.stale` đã
  có (`chat.html:142`) cho state expired.
- `.logs/consents.jsonl`: `{audit_id, action, summary, who, at,
  decided, result}` — result cập nhật sau khi act xong, để
  post-commit compare.
- Skills commit (`dang-bai`, `zalo-oa`, `seo-meta`, `trang-moi`):
  thêm bước watch-sau-commit giống doc-zalo phase-03 — xác nhận
  site báo thành công; unclear → halt, không bấm lại.

## Chống hồi quy (audit 27-11 v4)

- **ps1:** mọi surface mới (`consents.jsonl`, TTL/expire state,
  typed-yes) phải port `chat-bridge.ps1` hoặc khai `PY_ONLY_OK`
  trong `tests/test-parity.py` — quyết khi implement, ghi decision
  vào phase notes.
- **replay-filter:** event-type mới sinh ra (expired-marker, audit
  echo) phải thêm vào filter trong `replay_history()`
  (`chat-bridge.py:~320`, hiện chỉ skip `t=="perm"`) — kẻo card
  chết sống lại sau restart.
- **Card-UI collision:** `chat.html` `.perm` render (429-452) bị 4
  plan tranh (phase này + consent-learns 01/02 + trust-harness 04)
  — chạy tuần tự, phase sau rebase trên card đã sửa.
- **PERM_MAX=200:** typed-yes yêu cầu "đúng một approval mở" —
  hiếm đúng khi nhiều card treo. Giới hạn typed-yes cho luồng
  single-card (đa số), hoặc đánh dấu là đường phụ.

## Test

- Giả lập yes đến sau TTL → bị từ chối + hỏi lại.
- Reply "ok" khi approval mở → không tính, nhắc bấm nút.
- Crash giả sau khi approve trước khi act → consents.jsonl có
  row `decided=yes, result=pending` → restart báo "có thể đã
  qua, kiểm tra trước" (restart semantics — hook cho plan sau).
- `dang-bai` publish: nuốt confirm → báo unclear, không repost.
