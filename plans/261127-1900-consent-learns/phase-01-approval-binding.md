# Phase 01 — Approval binding: duyệt cho cái đã thấy, không duyệt mù

## Lý do

Consent card hiện duyệt "hành động" trừu tượng. Ba đối thủ độc
lập làm cùng một thứ — bind approval vào **content đã hiển thị**:

- Jev `bind()`: approval gắn control + host + số tiền + cart +
  snapshot — đổi gì hết hiệu lực; commit chỉ qua khi cart khớp
  cart-đã-duyệt.
- OpenClaw: lệnh duyệt xong bind exe-path + argv-hash + content-
  hash, re-check trước khi chạy (chống TOCTOU giữa duyệt và act).
- Codex hashline `#TAG`: edit kèm snapshot-hash từ `read` gần
  nhất — file đổi giữa chừng thì reject, buộc re-read.

## Thay đổi

- Consent request mở rộng: ngoài `action`/`summary` hiện có,
  bridge ghi kèm `bind = {host, target_label, value_hash}` —
  `value_hash` = hash của nội dung hiển thị trong card (địa chỉ
  người nhận, số tiền, đường link, tên file…).
- Khi act được phát sau approve: bridge re-check `value_hash` của
  state hiện tại vs đã duyệt → khác → huỷ approval, hỏi lại.
- `consents.jsonl` (consent-harden 06) ghi `bind` vào audit row.
- Web-commit skills truyền bind qua ext-bridge: `bind` cho
  `click`/`tclick` loại-commit = host + control-label + hash
  của form-data đã show.

## Chống hồi quy (audit 27-11 v4)

- **Bind trên field ngữ nghĩa, KHÔNG snapshot DOM** — Zalo/Sheets
  re-render virtualized list liên tục; hash trùm cả DOM sẽ đổi
  giữa show→click → consent bị reject oan, user duyệt lại mãi
  (tệ hơn hôm nay). `value_hash` chỉ hash các field card hiển
  thị: tên người nhận, nội dung tin, số tiền, đường link.
- **ps1:** bind state + re-check phải port `chat-bridge.ps1`
  hoặc `PY_ONLY_OK` — ghi decision khi implement.
- **Card-UI collision:** `.perm` render `chat.html:429-452` bị
  4 plan tranh — chạy sau consent-harden 06, rebase trên card
  đã có TTL/expired.

## Test

- Duyệt "gửi tin nhắn X cho A" → giữa chừng đổi ô nhập sang nội
  dung Y → act bị từ chối, hỏi lại.
- Duyệt "đăng bài tiêu đề T" → trang đổi title → reject.
- Act ngay sau duyệt không đổi gì → pass bình thường (không
  chặn oan luồng đúng).

## Done — <date>

- `chat-bridge.py`: `_perm_bind(tc, title)` → {host (rút từ
  host/domain/url của rawInput), target=title, value_hash=sha256[:16]
  của title+rawInput ngữ nghĩa}. Lưu vào `perm_pending` + `local_pending`
  (gate_local bind trên title); `_audit_consent` thêm `bind` → mọi row
  consents.jsonl ghi đúng nội dung đã duyệt (button/typed-yes/native/
  expired đều truyền).
- `ext-bridge.py`: `_bind_check` trước ext_call cho BIND_ACTIONS
  (click/tclick/tright/type/ttype/tinsert/paste/key) — agent truyền
  `bind: {sel|ref, text|value_hash}`; bridge re-read field qua `query`
  trên trang sống, lệch → `{"err":"bind_mismatch"}` + emit beacon.
  Dùng chính sel/ref của action khi bind thiếu.
- `content.js`: `actQuery` nhận `p.ref` — đọc đúng phần tử của
  snapshot cho bind re-read.
- `chat-bridge.ps1`: `Get-PermBind` + `bind` trong PermPending/
  LocalPending + Write-ConsentAudit `$bind` → parity đầy đủ.
- `mo-web/SKILL.md`: luật `bind` trên act sau-duyệt + query `ref`
  (mirror pack vi, lint <8kB).
- `tests/test-approval-bind.py` — 31 check PASS.
- Quyết định: bind trên FIELD ngữ nghĩa (title+rawInput / sel+text),
  không DOM-snapshot — theo ghi chú chống hồi quy trong phase.
