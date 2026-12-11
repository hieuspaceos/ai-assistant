# Phase 4 — Duyệt từ đảo (Windows) + test + docs

Nối nút Đồng ý/Từ chối trong `island.html` vào `/api/respond` — cùng
contract y card chat, không luồng mới. macOS giữ nguyên tắc: nút
Duyệt phải đến từ hộp thoại OS → đảo mac không render nút duyệt.

## Nút duyệt — Windows (Origin-check)

- `island.html` gọi `POST /api/respond {id, choice}` với `id` từ
  `pending[].id` + `choice` map từ rec (`allow` đầu tiên / `cancel`)
  — y hệt chat.html hiện gọi (đọc lại code gọi respond trong
  `web/app.js`/chat và copy contract, không bịa).
- Contract giữ nguyên phía bridge: TTL card, single-card, Origin
  check, `perm_done` broadcast — đảo chỉ là client thứ hai của cùng
  endpoint; duyệt ở đảo → card trong portal chat cũng mờ đi (broadcast
  có sẵn → cả hai client đồng bộ).
- Advisor verdict, standing-rule checkbox, "Cho phép trong tác vụ":
  **không** đưa lên đảo — đảo chỉ có 2 nút cơ bản. Ai cần tuỳ chọn
  nâng → nút "Mở portal" mở tab chat tới đúng card (deep-link
  `/#perm-<id>` nếu chat đã hỗ trợ, else mở tab thường).
- Card hết hạn khi đảo đang hiển: poll thấy `pending` mất → render
  "đã hết hạn" 3s rồi về idle — y hành vi card trong chat.

## macOS — status-only

- `/api/agent-state` trả `native_gate: true` → island render card với
  nút duy nhất **"Mở portal"** (không Đồng ý/Từ chối).
- Hộp thoại native vẫn bật như hiện nay (`_perm_native_confirm`) —
  đảo chỉ giúp "có cái đang chờ" khi hộp thoại bị chìm sau cửa sổ
  khác; nhấn "Mở portal" → `activate` không làm được từ web → mở tab
  portal (học viên tự thấy hộp thoại khi alt-tab; ghi hạn chế này
  trong guide).

## Test

- **Unit** (`tests/`): `_g_agent_state` — pending kind/exp đúng;
  `native_gate` flag theo platform mock; respond từ "client thứ hai"
  → `perm_done` broadcast một lần (idempotent khi client kia bấm sau —
  respond id đã xử trả 409/404 tuỳ contract hiện tại, giữ nguyên).
- **E2E tay trên VM Win11**: bật island → gửi việc cần duyệt
  (`/api/fs-op` ghi file) → card hiện trên đảo <2s → Đồng ý trên đảo
  → việc chạy, card portal mờ → lặp với Từ chối → não nhận cancel.
- **E2E mac**: gửi việc cần duyệt → hộp thoại native bật (như cũ) +
  đảo hiện card chỉ nút "Mở portal" — KHÔNG có Đồng ý (kiểm render).
- **Card đua**: hai client bấm gần đồng thời → một thắng, một nhận
  lỗi thân thiện (không double-apply — `rec["apply"]` one-shot đã
  có trong `gate_local`, verify không gọi 2 lần).
- **Audit**: duyệt từ đảo vẫn ghi `consents.jsonl` hash-chained như
  duyệt trong chat (cùng code path → verify bằng `audit_verify.py`).

## Docs

- `docs/system-architecture.md` — thêm đảo vào sơ đồ mặt hiển thị
  (portal + tray + đảo đều là client của `/api/poll` + `/api/respond`).
- `docs/project-roadmap.md` — tick mục tương ứng nếu được thêm vào
  bảng "Gần"; `workspace/bot.md`/skills không động.
- Guide cho học viên (nếu bật): một đoạn trong SETUP/README — "đảo là
  màn hình nhỏ luôn trên cùng, chỉ để xem trợ lý đang làm gì và bấm
  Đồng ý/Từ chối; mọi tuỳ chọn nâng vẫn trong tab chính".

## Không làm trong phase này

- Reply câu hỏi của não từ đảo (prompt text) — đảo chỉ duyệt card;
  trả lời chữ vẫn trong chat (độ phức tạp input + IME).
- Face ID/vân tay duyệt — đó là đất của relay-mobile.
