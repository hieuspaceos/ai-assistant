# ai-assistant — System Architecture

**Bản chất:** lõi là không có backend tập trung — 4 process local do
`start.sh`/`start.bat` (hoặc `launcher.py` trong bản đóng gói) dựng
lên + một MV3 extension trong trình duyệt thật của học viên + một
agent CLI nói chuẩn ACP làm não (mặc định Devin, đổi được qua
`brain.json`). Máy thuộc fleet cty chạy thêm một tiến trình **beacon**
push-only ra collector bên ngoài (mục 7).

## Architecture Overview

```
+---------------------------------------------------------------+
|                    Máy học viên (local only)                   |
|                                                               |
|   Trình duyệt thật (Chrome/Brave/Edge)                        |
|   +-- Portal tab  http://localhost:8080/web/                  |
|   |     |                                                     |
|   |     +--> Chat mode   POST :7682/api/prompt  (chat-bridge) |
|   |     +--> Term mode   ws    :7681            (ttyd+não)    |
|   |     +--> Static      GET   :8080/...        (serve.py)    |
|   |                                                           |
|   +-- Tab web thường (Zalo, Outlook, site bất kỳ)             |
|         ^                                                     |
|         |  MV3 extension "Trợ Lý AI"                          |
|         |  ws://localhost:7684/ws/ext                         |
|         v                                                     |
|   ext-bridge :7684  <--- POST /api/browser {"action":...} ---+|
|   (tools/ext-bridge.py)                                      ||
|                                                              ||
|   chat-bridge :7682  --->  não ACP  (Agent Client Protocol)  ||
|   (tools/chat-bridge.py)        |                            ||
|                                 v                            ||
|                            Agent CLI  <======================++
|                            (đọc .devin/skills, gọi API
|                             /api/browser để lái trình duyệt) |
|                                                               |
|   Đĩa: workspace/ (công cụ, config, permissions, clone)       |
+---------------------------------------------------------------+
          |  (chỉ máy fleet) beacon push-only HTTPS 15'
          v
   collector (tools/collector.py self-host | worker/ Cloudflare)
   → dashboard cty-admin + releases ký + packs — xem docs/fleet.md
```

Vai trò: **agent CLI = não** (đổi được — xem mục 6) · portal = mặt hiển
thị · chat-bridge = cổng chat · ttyd = cổng terminal · ext-bridge +
extension = cánh tay trên trình duyệt · serve.py = file tĩnh.

## Các thành phần

### 1. Portal tĩnh — `tools/serve.py` / `serve.ps1` :8080
- **Mục đích:** phục vụ `web/` (portal), `workspace/` (công cụ, file clone),
  `intro/`, `templates/` — mọi thứ hiển thị được trong browser.
- **Chặn dotfiles**: không phục vụ đường dẫn chứa `.devin`/`.git` (trong
  `.devin/` có secrets của học viên).
- **Host check** chống DNS rebinding: chỉ `localhost`/`127.0.0.1`/`[::1]`.
- **CSP `connect-src 'none'`** trên `.html` dưới `/workspace/`+`/intro/` —
  nội dung clone/công cụ không exfil được ra net. Slide trong portal nhúng
  qua iframe `sandbox="allow-scripts"` (opaque origin).
- HTTP/1.1 keep-alive + `Range` (video minh hoạ tua được); `/web/vendor/*`
  cache 1h.
- Không build step — HTML/CSS/JS thuần.

### 2. chat-bridge — `tools/chat-bridge.py` / `.ps1` :7682
- **Mục đích:** chế độ Chat của portal — spawn "não" (agent CLI nói ACP,
  JSON-RPC qua stdin/stdout) rồi biến nó thành API tin nhắn cho
  `web/chat.html`.
- Não nào chạy đọc từ `brain.json` ở gốc project; `GET /api/brain`
  liệt kê preset + cờ đã cài, `POST /api/brain` đổi não (ghi file +
  khởi động lại agent nóng, không cần chạy lại start) — MỌI đổi não
  đều qua card xác nhận, kể cả preset (audit-3 M5: agent tự gọi được
  endpoint này qua BRIDGE_TOKEN nên preset đổi thẳng = tự kill
  session/ghi brain.json qua cửa vòng).
- Dispatch bằng route table: `GET_ROUTES`/`POST_ROUTES` dict literal
  trong `Handler` → `do_GET`/`do_POST` chỉ còn preamble (auth, body
  cap, parse JSON) + `getattr` — thêm endpoint = thêm key + một method
  `_g_*`/`_h_*`, và `test-gates.py` enumerate dict thay regex-parse.
- Agent chết/chưa cài: bridge không chết theo — báo lỗi về UI và tự
  thử bật lại ở prompt kế tiếp. `prompt_lock` có đường thoát riêng:
  `POST /api/cancel` → notification ACP `session/cancel` (nút "■ Dừng",
  idempotent — não phớt lờ thì lượt vẫn chạy tới done).
- Bridge respawn (supervisor/`--restart`): `replay_history()` phát lại
  event từ `chat-history.jsonl`; nếu event cuối là text/tool/warn/perm
  (lượt chết giữa chừng, chưa `done`) → chêm `err` để client mở khoá
  nút Gửi — F-029: trước vá, không `reset` không `done` nên chat kẹt
  "đang làm việc" mãi; `web/chat.html` thêm watchdog 20s mất kết nối.
- Gửi prompt vào session ACP (`prompt_lock` — một lượt tại một thời
  điểm, tranh chấp → 409), long-poll output, quản lý permissions/
  connections/config/secrets, lưu trang clone (`/api/save-page`).
- `/api/respond` chỉ nhận `id` còn pending trong map (TTL 600s,
  one-shot) — không trả lời được câu hỏi của session cũ. Card nội bộ
  (`local-*`, consent gate) trên macOS duyệt qua **hộp thoại native**
  (`osascript display dialog`) do bridge spawn — nút "Đồng ý" HTTP bị
  chặn vì agent giả được Origin nhưng không exec/bấm được GUI ngoài
  sandbox; quyết định phát event `perm_done` đóng card trong chat.
- **Consent pipeline** — mọi `session/request_permission` của não đi
  qua một thứ tự cố định trước khi hiện card (card là chốt cuối, không
  phải cửa duy nhất):
  1. **Org rules** `.devin/rules/*.json` — glob so trên lệnh thật
     (`rawInput.cmd`/`command` — title chỉ fallback): `deny` → trả lỗi
     não + event `perm:deny`; `ask` → ép card kèm `why`. Luật cty thắng
     tuyệt đối — exec allowlist/standing không nhảy qua được.
  2. **Standing rules** `workspace/standing.json` — "lần sau đừng hỏi"
     tick khi duyệt card → auto-pass khi khớp đủ site+action+
     `value_hash` (bind của card: host + label + hash field ngữ nghĩa)
     + cap tiền (đồng); chỉ task `source=="user"` — việc beacon/
     schedule/watch không hưởng phê duyệt đứng của người.
  3. **Task grants** — hai cơ chế: (a) `grant` đi kèm `/api/prompt`
     (groundwork cho task do bên thứ ba tạo), truyền vào audit; (b)
     `task_grants` memory-only (ph-04) — option "Cho phép trong tác
     vụ" trên card ghi key `kind|exe|folder` TTL ~15 phút; action
     khớp sau đó auto-pass `who=grant`. CHỈ trong RAM bridge —
     không ghi `exec-allowlist.json` (đó là quyết định bền của chủ
     máy); restart bridge / "Việc mới" / nút Thu hồi → xoá sạch.
  4. **Exec allowlist** `.devin/exec-allowlist.json` — glob auto-duyệt
     `perm:auto` (lọc metachar, match field lệnh thật).
  5. **Card** — advisor lane (não phụ, xem mục 6) soi action trước khi
     hiện card; `remember` → ghi standing rule; nút `__task_grant__`
     (confirm 2 nhấn trong UI) → ghi task grant ở bước 3b.
  Card hết TTL → `perm_expired` cho UI + lỗi JSON-RPC `-32800` cho não +
  audit `expired` (không còn card treo/ não chờ vô hạn). Mọi quyết định
  (button/typed-yes/standing/auto/expired) ghi một dòng vào
  `.logs/consents.jsonl` kèm `who`/`bind`/`source`/`grant`/`decided` —
  **hash-chained** (`seq`+`prev`=sha256 dòng trước, `.head` bắt cắt-đuôi;
  verify offline `tools/audit_verify.py` + check `consent_chain` trong
  `/api/doctor`).
- **Typed-yes + turn-state**: "đồng ý"/"gửi đi" gõ trong chat tính như
  bấm nút khi đúng MỘT card còn hạn + Origin loopback ("ok"/"ừ" không
  bao giờ tính → nudge bấm nút). `workspace/.turn-state.json` ghi
  `running`/`done` mỗi lượt — bridge chết giữa lượt thì boot sau phát
  event `err` + card `interrupted` khi quyết định duyệt cuối rơi vào
  lượt chết (việc có thể đã chạy một phần — KHÔNG auto-retry).
- Sandbox ghi file: chỉ `.html` dưới `workspace/`; tự tạo `.bak` trước
  khi ghi đè; "xoá bài" là move vào `workspace/.trash/` chứ không xoá
  hẳn. Chi tiết endpoint: `api-reference.md`.
- **Checkpoint + Hoàn tác** (trust-harness ph-01): đầu mỗi lượt não,
  bridge chụp snapshot vùng-ghi vào `workspace/.trash/checkpoints/
  <run_id>/` — hardlink file không đổi nên incremental rẻ; file >50MB
  và phần vượt 500MB/lượt bỏ khỏi snapshot (ghi `skipped`); giữ 20
  checkpoint gần nhất + tổng ≤2GB. Folder RW NGOÀI `workspace/` vượt
  cap per-root (5000 file / 200MB, `TROLY_CKPT_ROOT_*`) bị bỏ nguyên
  cụm — manifest ghi `skipped_roots`, warn-event báo UI, chip Hoàn
  tác hiện "(một phần)", grant RW folder to thì `/api/permissions`
  cảnh báo trước trong response `warn`; diff cuối lượt đi theo
  `skipped_roots` của manifest (không áp cap hiện tại — tránh
  deleted/created ma). Nút "↩ Hoàn tác" trên chip →
  `/api/undo?turn=N`: file sửa/xoá trả bản cũ, file tạo-mới move vào
  `.trash/undo-<ts>/`; một turn chỉ undo một lần.
- **Repeat-suggest** (no-llm-macro ph-02): `GET /api/repeat-suggest`
  đếm lazy prompt lặp ≥3 lần/30 ngày (`.py` tail `chat-history.jsonl`,
  `.ps1` EventStore RAM) → portal hiện chip "Lưu thành công cụ" dẫn
  vào `/tao-cong-cu`; `/api/skills-sync` merge skill pack
  `community/` vào `.devin/skills/` chỉ-thêm-không-đè sau update.

### 3. ttyd — :7681 (tuỳ chọn)
- **Mục đích:** chế độ Terminal — `ttyd -p 7681 -W -a <gate>` nhúng CLI
  thật vào portal; `<não>` = trường `terminal` trong `brain.json`.
  Windows dùng `tools/chat-terminal.ps1` (theme sáng, font lớn cho
  người mới).
- **term-gate** (`term-gate.sh`/`.ps1` — `.cmd` chỉ là forwarder vì
  batch không đọc argv an toàn) đứng giữa ttyd và não ở mọi
  đường spawn (start.sh, chat-terminal.ps1, launcher.py — bản đóng
  gói): ttyd `-a` truyền `?arg=<mã kết nối>` từ URL iframe, gate đòi
  đúng mã trong shell (sai 3 lần/timeout 90s → thoát) rồi mới `exec
  <não>` — ai mở được WS ttyd cũng chỉ gặp prompt mã, không chạm shell.
- Thiếu ttyd thì portal vẫn chạy chế độ Chat bình thường.

### 4. ext-bridge — `tools/ext-bridge.py` :7684
- **Mục đích:** cầu nối hai chiều giữa agent và extension.
  - Agent → `POST /api/browser {"action":"...", ...}` → bridge forward
    qua WebSocket tới extension → extension thực thi trong browser →
    trả kết quả ngược lại.
  - Extension kết nối `ws://localhost:7684/ws/ext`, giữ 1 WS duy nhất.
- ~25 action: tab management, snapshot/click/type/scroll, `dom`,
  `styles` (computed style), `assets`, `css`, `screenshot`, nhóm `t*`
  (input THẬT qua CDP cho app chặn event giả — Zalo, Google Sheets).
- Danh sách đầy đủ: `api-reference.md` + docstring đầu `ext-bridge.py`.

### 5. Extension — `extension/` (MV3, "Trợ Lý AI")
- **background.js**: giữ WS tới bridge, nhận action, điều khiển tab
  (chrome.tabs/debugger), trả kết quả.
- **content.js**: chạy trong trang — snapshot cây phần tử, click/type/
  scroll, trích DOM/styles/assets/css.
- Chạy trong trình duyệt THẬT → thừa hưởng mọi phiên đăng nhập của học
  viên; đây là lý do đọc được Zalo/Outlook không cần mật khẩu.

### 6. Não — agent CLI qua ACP (đổi được)
- Não là **bất kỳ agent CLI nào nói chuẩn ACP** — không gắn chết Devin.
  Cấu hình trong `brain.json` ở gốc: `{"id","label","cmd","args","terminal"}`
  — `cmd`+`args` là lệnh mở chế độ ACP, `terminal` là lệnh cho chế độ
  Terminal (ttyd).
- Preset có sẵn trong bridge (`GET /api/brain`): Devin `devin acp`,
  Gemini `gemini --acp`, OpenCode `opencode acp`, Goose `goose acp`
  (ACP native); Codex và Claude Code qua adapter `npx -y
  @agentclientprotocol/codex-acp` / `claude-agent-acp` (vẫn cần CLI
  gốc để đăng nhập). Onboarding có bước chọn não — chỉ preset "đã cài"
  mới chọn được, còn có ô nhập lệnh tự do cho não khác.
- Học viên dùng Devin: `devin` (terminal) và `devin acp` (chat) — cùng
  một agent.
- Agent đọc `AGENTS.md` (persona + an toàn) và `.devin/skills/` (công
  thức) — skill nằm trong file nên não nào đọc AGENTS.md cũng dùng được.
- **macOS: não chạy trong Seatbelt** — `tools/gen-sandbox.py` sinh
  `.devin/agent.sb` từ `permissions.json` rồi chat-bridge spawn qua
  `sandbox-exec -f`. Đọc = allow `/` trừ sibling bị deny-enumerate
  (quirk compiler Darwin: `process*` chỉ compile khi `file-read*` phủ
  `/`); ghi = whitelist CWD + folder `read-write`. Mỗi grant trong
  `permissions.json` được `_grant_ok` re-validate TẠI profile build —
  `path_sensitive` trên realpath + divergence rule (realpath ≠
  normpath ngoài canonicalization `/private` → bỏ grant), chặn TOCTOU
  symlink swap sau approve; policy sống trong `tools/path_guard.py`
  dùng chung với chat-bridge. `bridge.token`
  đọc-được-không-ghi; `secrets*.json` deny-read. **Windows: não chạy
  dưới user hạn chế `troly-agent`** — `tools/setup-agent-user.ps1`
  (admin, một lần) tạo user + đặt NTFS ACL tương đương Seatbelt (RX
  toàn project, ghi chỉ `workspace/`+`.devin/skills/`+`.logs/`, deny
  tools/brain.json/secrets) + lưu credential DPAPI vào
  `.devin/agent-user.cred`; `chat-bridge.ps1` spawn não qua
  `CreateProcessWithLogonW` (`TroLy.AgentSpawn`, C# Add-Type) với
  stdio qua anonymous pipes + Job Object `KILL_ON_JOB_CLOSE`. Thiếu
  cred → spawn thường, degrade về policy-only kèm event cảnh báo.
- **Advisor lane** (tuỳ chọn, chỉ `chat-bridge.py`): `brain.json` field
  `advisor {cmd, args, timeout}` → não phụ rẻ chạy session ACP riêng,
  bridge hỏi nó trước mỗi card gated (`_advisor_ask`, trong thread riêng
  — não chính không chờ). Verdict `safe`/`worth_asking`/
  `block_suggestion` + lý do một câu hiện ngay trên card (học viên biết
  mình duyệt gì); advisor chết/unclear → card hiện bình thường, không
  bao giờ chặn. Config sanitize ở `load_brain` (cmd qua cùng denylist
  với não chính); đổi não chính giữ nguyên field advisor + respawn.
  `.ps1` không có — degrade an toàn: brain.json có `advisor` thì bridge
  warn một lần/boot ("chưa hỗ trợ trên Windows") + audit row ghi
  `advisor:"unsupported"` (audit-7 ph-05), không im lặng.
- Agent gọi `POST :7684/api/browser` khi skill cần lái trình duyệt; gọi
  `POST :7682/api/save-page` khi viewer lưu trang clone.

### 7. Beacon — `tools/beacon.py` / `.ps1` (chỉ máy fleet)

- Chỉ spawn khi `.devin/fleet.json` tồn tại (`{"collector","org",
  "beacon_secret"}` — bộ cài `deploy/` đặt sẵn). Máy cá nhân không có
  file này → không chạy.
- **Push-only, không mở port**: 15 phút/lần POST snapshot đã lọc
  (trạng thái process, version, app connections, số đếm usage — không
  nội dung chat/file) tới collector qua HTTPS.
- Vòng đời: `POST /api/pair` bằng `beacon_secret` → chờ admin duyệt →
  key được ghi vào `pending_key` lúc approve → máy nhận `machine_key`
  ở lần pair sau → beacon bằng key đó. Re-pair máy đã approved KHÔNG
  trả key (chỉ biết `beacon_secret` không đủ lấy key máy người khác)
  — set cờ `repair`, về pending, admin duyệt lại → key mới phát, key
  cũ chết (rotate miễn phí). Bị revoke thì pair trả `revoked` —
  un-revoke = approve lại qua API.
- Inbox ngược chỉ mang hint: `{"update": manifest}` → `update.py` kéo
  release ký; `{"pack": version}` → `apply-pack.py`. Không có kênh
  lệnh tuỳ ý xuống máy — kiến trúc cố ý.

### 8. Collector + dashboard (ngoài máy học viên)

- `tools/collector.py` (self-host 3 tier) hoặc `worker/` (Cloudflare
  Workers + D1 + R2 — hosted, dashboard `collector-web/index.html`).
- Nhận pair/beacon, quản machine_key, verify license HMAC, mirror +
  phát releases ký ed25519, phát packs per-org, audit.
- Mô hình khoá 3 tầng: `beacon_secret`/`admin_key` per-org (IT cty),
  `telemetry.key` outbound-only (chỉ `POST /api/org-ping` — nằm trong
  config khách nên giả định lộ), `vendor_read_key` read-rollup-only +
  `release_key` cho upload release — hai key vendor không ship trong
  config khách.
- Hosted tier có tài khoản admin 2 tầng (master / cty-admin).
- Chi tiết đầy đủ: `docs/fleet.md` + `docs/distribution.md`.

## Luồng dữ liệu chính

| Luồng | Đường đi |
|---|---|
| Học viên chat | chat.html → :7682/api/prompt → não ACP → long-poll /api/poll?wait= → render |
| Đổi não | onboarding/Cài đặt → :7682/api/brain → brain.json + restart agent |
| Agent đọc Zalo | agent → :7684/api/browser {snapshot} → WS → content.js → cây phần tử → agent |
| Clone trang | agent → open/dom/styles/css/assets/screenshot (7684) → ref-* trong clone-work/<site>/ → dựng .html → portal viewer |
| Viewer lưu trang | clone-view.html → :7682/api/save-page → .bak + ghi file |
| Onboarding | onboarding.html → :7682/api/setup (config, permissions, skill pack) |

## Điểm neo deployment

- Tất cả bind `127.0.0.1` — không lộ ra LAN.
- Không process nào tự khởi động lại — chết thì `start.sh`/`start.bat`
  chạy lại; health check ngay trong launcher (portal + chat-bridge).
- **Lane Windows portable** (zip `build-win-portable.sh` — Python
  embeddable kèm sẵn, không cần cài): `start.bat` chạy
  `tools/apply-update.py` áp staged update TRƯỚC khi mở bridge (lane
  này `DATA==SRC` nên `launcher.apply_pending` không chạy), rồi mới
  spawn bridge + `update.py --check` nền. `python/` nằm ngoài
  whitelist copy → interpreter của bundle không bị update đè.
- Log: `<root>/.logs/{portal,chat-bridge,ext-bridge,ttyd}.log`.
