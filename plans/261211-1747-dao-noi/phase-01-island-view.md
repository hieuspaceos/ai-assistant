# Phase 1 — `web/island.html` + `/api/agent-state`: view đảo chạy trong browser

View tĩnh một file, đọc state từ bridge y hệt portal — chạy được ngay
trong tab browser thường trước khi có cửa sổ riêng (phase 3). Đây là
điều kiện để phase 2 (tray) có cái để mở.

## Endpoint mới — `GET /api/agent-state` trong `tools/chat-bridge.py`

`/api/poll` là event-stream (cần cursor, replay); đảo và tray chỉ cần
một snapshot nhỏ → endpoint JSON trả trạng thái tức thời:

```json
{
  "brain": "Hằng",               // tên trợ lý từ workspace/bot.md
  "state": "idle|busy|awaiting", // turn-state + có card chờ
  "pending": [{"id": "...", "title": "...", "kind": "perm|local",
               "exp": 1733920000}],
  "queue": 0,                     // tin nhắn đang xếp (tối đa 1 hiện nay)
  "undo": true,                   // turn gần nhất còn checkpoint ↩
  "native_gate": false            // NATIVE_GATE — mac → cấm nút Duyệt
}
```

- Map vào route table `GET` hiện có (~dòng 2935), auth y mọi `/api/*`
  (`_authed` đã chặt ở `do_GET` trước khi dispatch — không thêm check).
- Đọc trực tiếp `perm_pending` + `local_pending` + turn-state dưới
  `store_lock` — không snapshot ra file.
- `kind` từ rec đang lưu (card ACP `.perm` vs card local `gate_local`)
  để view chọn wording/nút.
- Không event-type mới → quy tắc chạy #2 không áp; nhưng field mới vào
  payload `/api/poll` thì cũng không cần — đảo chỉ dùng endpoint này +
  long-poll event để biết khi nào refresh.

## File mới — `web/island.html` (~250 dòng, tự chứa)

Một trang duy nhất, CSS inline, không build step:

- **Auth**: đọc `?token=` trước, fallback `localStorage` (pattern
  `bridge-token.js` đã có — import luôn file đó).
- **Vòng lặp**: `GET /api/agent-state` mỗi 2s khi tab visible
  (`document.visibilitychange` — ngủ khi ẩn); riêng luồng phát hiện
  "có gì mới" dùng `GET /api/poll?since=<n>&wait=25000` — long-poll
  sẵn có đánh thức ngay khi card/turn đổi, state endpoint để lấy
  snapshot.
- **Ba trạng thái render**:
  - `idle`: chỉ tên trợ lý + chấm xám — "Hằng · đang rảnh"
  - `busy`: tên + "đang làm…" + chấm xanh quay
  - `awaiting`: nở ra hiện card — title, đồng hồ đếm TTL, màu vàng;
    nhiều card → xếp dọc (NATIVE_MAX trần 2)
- **Nút** (phase 4 mới bật duyệt): v1 chỉ "Mở portal" →
  `window.open('/', '_blank')`. Nút Đồng ý/Từ chối render sẵn nhưng
  `disabled` + ghi chú — phase 4 nối `/api/respond`.
- **Thu gọn**: body cố định width ~320px, auto-height theo trạng thái
  (window sẽ kéo theo ở phase 3; trong tab thường chỉ là một panel).

## Style

- Dùng lại biến/tone từ `web/styles.css` (import file chung, không
  clone màu). Nền tối nhẹ + bo tròn lớn cho cảm giác "viên thuốc" —
  nhưng giữ typography portal, không theme mới.
- Font size nhỏ hơn portal (view nhỏ), vẫn đủ đọc cho học viên
  (không dưới 13px cho nút chính).

## Test

- `test-chat-bridge.py`-style: unit test `_g_agent_state` — pending
  đúng số, `exp` đúng TTL, `native_gate` theo `sys.platform` mock.
- Tay trên mac: `open web/island.html` → thấy 3 trạng thái chuyển khi
  gửi prompt + khi card perm mở (gửi việc cần duyệt, VD `/api/fs-op`
  với bước ghi file).
- Kiểm `perm_pending` của poll-reset không lệch với `pending` của
  endpoint (cùng nguồn `perm_pending`/`local_pending`).

## Không làm trong phase này

- Cửa sổ luôn-on-top, vị trí mép màn hình — phase 3.
- Nút duyệt hoạt động — phase 4.
- Tray — phase 2.
