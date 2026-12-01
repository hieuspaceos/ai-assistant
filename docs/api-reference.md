# ai-assistant — API Reference

Ba endpoint group trên máy học viên, tất cả bind `127.0.0.1`, JSON
thuần. API của collector/worker (fleet — bind public, model khoá
khác) nằm ở `docs/fleet.md`, không lặp lại ở đây.

## Auth — bắt buộc từ v1.0

Mọi call phải kèm "mã kết nối" `.devin/bridge.token`:

- Header `X-Bridge-Token: <mã>` — hoặc
- Query `?token=<mã>` — tiện cho lệnh một dòng / WebSocket.

```bash
TOKEN=$(cat .devin/bridge.token)
curl -s "http://localhost:7682/api/poll?since=0&token=$TOKEN"
curl -s -H "X-Bridge-Token: $TOKEN" http://localhost:7684/api/browser/status
```

Thiếu/sai → `401 {"err":"thiếu hoặc sai mã kết nối"}`. Miễn:
`GET /api/health` (liveness) và `OPTIONS` (preflight CORS). Chi tiết mô
hình khoá: `SECURITY.md`.

---

## 1. ext-bridge :7684 — lái trình duyệt (`tools/ext-bridge.py`)

```
POST http://localhost:7684/api/browser?token=<mã>
{"action": "<action>", "tabId": <id>, ...params}
→ {"ok": true, ...} | {"ok": false, "err": "..."}
```

Extension kết nối `ws://localhost:7684/ext?token=<mã>&v=<version>`
— `connected:false` nghĩa là extension chưa mở/chưa nạp/chưa pair.
WS auth check **trước** handshake (sai/thiếu token → HTTP 401, không
phải 101 rồi đóng); một message WS tích luỹ quá 64 MB → cắt kết nối.
`extVersion` trong response status là version extension tự báo; portal
so với `extVersion` của `/api/health` (manifest trong payload) để hiện
pill "Extension bản cũ" khi lệch.

| action | params | Trả về |
|---|---|---|
| `status` | — | `{connected, extVersion}` — extension có nối không + bản của nó |
| `tabs` | — | danh sách tab `{id, url, title}` |
| `open` | `url` | `tabId` tab mới |
| `activate` | `tabId` | focus tab |
| `close` | `tabId` | đóng tab |
| `snapshot` | `tabId?` | cây phần tử có `ref` e1,e2… để bấm |
| `click` | `tabId?, ref\|text` | bấm theo ref hoặc chữ hiển thị |
| `type` | `tabId?, ref, text` | gõ vào ô |
| `scroll` | `tabId?, dy, sel?` | cuộn trang/vùng (`dy:-99999` về đầu) |
| `scrollables` | `tabId?` | vùng cuộn s1,s2… cho `scroll sel=` |
| `query` | `tabId?, sel, attr?` | text/attr của phần tử khớp selector |
| `read` | `tabId?, sel?` | toàn văn trang đã lọc gọn |
| `fetch` | `tabId?, url` | tải URL bằng phiên của tab (đọc được sheet private) |
| `key` | `tabId?, sel?, ref?, key` | Enter/Tab/Escape/Delete/mũi tên |
| `paste` | `tabId?, sel?, text` | dán text/TSV qua clipboard |
| `rect` | `tabId?, sel\|ref` | toạ độ tâm phần tử |
| `dom` | `tabId?, sel?` | HTML sống đã render (toàn trang hoặc vùng) |
| `styles` | `tabId?, sel, deep?, depth?` | computed style + box (~120 phần tử đầu khi deep) |
| `assets` | `tabId?` | ảnh, SVG, font, link CSS, background-image |
| `css` | `tabId?` | nội dung stylesheet (rule đầy đủ; `blocked` → fetch href) |
| `screenshot` | `tabId?` | chụp tab → đường dẫn file `.shots/` |
| `wait` | `tabId?, ms` | chờ (tối đa 5s) |
| `reload` | — | nạp lại extension sau khi sửa code |

Hai param xuyên suốt (mọi action): `expectUrl` — bail `{ok:false}` nếu
tab không còn ở URL khớp prefix (snapshot lúc trang A, tab navigate
sang B → không bấm bừa); và mọi response từ content script kèm `url`
hiện tại của tab để agent tự kiểm chứng. Ref `e1/s1`… là Map trong
isolated world — trang gắn `data-tlai` giả không đổi được mục tiêu;
ref chết sau mỗi `snapshot` mới. Debugger của nhóm t* tự detach sau
~2 phút không lệnh (banner "đang gỡ lỗi" không treo mãi).

**Nhóm t* — input THẬT qua CDP** (app chặn event giả như Zalo #richInput,
grid Google Sheets):

| action | Dùng khi |
|---|---|
| `tclick` `sel\|ref\|x,y` | click giả không ăn |
| `tright` | mở context menu |
| `tmove` | hover lộ nút/menu ẩn |
| `ttype` `sel\|ref, text` | gõ vào editor phức tạp |
| `tinsert` `text, mode?` | chèn tại con trỏ; `mode=char` ghi vào grid Sheets |
| `tkey` `key, modifiers?` | phím thật (`modifiers:4` = Cmd/Ctrl) |
| `tdetach` | tháo debugger, tắt banner "đang gỡ lỗi" |

Lưu ý: `screenshot` dính `MAX_CAPTURE_..._PER_SECOND` của Chrome — đợi
vài giây chụp lại, đừng bỏ ảnh (ảnh là chuẩn so của clone-pipeline).

---

## 2. chat-bridge :7682 — portal chat + quản trị (`tools/chat-bridge.py`)

Body limit: 1 MB mặc định, **8 MB riêng `/api/save-page`** (trang clone
có ảnh base64), **15 MB riêng `/api/upload-paste`** (ảnh base64 trên
dây — cap 10MB sau giải mã).

### GET

| Path | Trả về |
|---|---|
| `/api/health` | `{"ok":true, "brain":"<id não>", "version":"<VERSION>", "extVersion":"<version extension kỳ vọng>"}` — **miễn token** |
| `/api/brain` | não hiện tại + danh sách preset (kèm cờ `installed` + `quirks` — ghi chú "tính khí" não dạng `{vi,en}` hoặc string, text hiển thị UI; file `brain.json` ghi quirks phải là string ≤200 ký tự, dạng khác bị loại khi load) |
| `/api/poll` | output mới từ session não ACP. `?since=<n>` con trỏ; `since<0` = reset (replay toàn bộ + `reset:true`). `?wait=<ms>` = long-poll: chờ tới khi có event mới hoặc hết `wait` (cap 30s) — chỉ `.py`, `.ps1` bỏ qua `wait` (HttpListener tuần tự, giữ request sẽ kẹt mọi call khác). Khi `reset:true` response kèm `perm_pending` = id các card perm (`perm-*` + `local-*`) còn sống ở bridge — UI dùng nó để mờ/khoá card replay lên nhưng đã hết hạn |
| `/api/permissions` | nội dung `permissions.json` — kèm key `unknown` khi có entry schema-lạ (forward-compat: entry không hiểu trả nguyên, không áp, không crash) |
| `/api/connections` | nội dung `connections.json` |
| `/api/config` | nội dung `config.json` |
| `/api/standing` | `{rules:[{site, action, cap, note, bind, created, use_count}]}` — danh sách standing rule "đừng hỏi lần sau" trong `workspace/standing.json` |
| `/api/doctor` | checklist sức khỏe máy học viên (read-only, logic trong `tools/doctor.py`, lang theo config) → `{checks:[...]}` |
| `/api/check-path` | `?path=<đường dẫn>` → `{ok, isdir}` — onboarding kiểm folder tồn tại trước khi xin quyền; chỉ trả isdir, không metadata; path nhạy cảm **hoặc nằm dưới entry `access:"deny"`** → false luôn (chống oracle dò file) |
| `/api/count-glob` | `?path=<dir>&pattern=<glob>[&sub=1][&fresh=<phút>]` → `{ok, count, capped}` — verify engine hỏi "folder có đủ N file khớp pattern không"; trả SỐ, không trả tên file (danh sách file = lộ nội dung máy); `pattern` cho phép comma-list (`*.jpg,*.png`, dedup); `sub=1` đếm đệ quy `**`; `fresh` chỉ đếm file sửa trong N phút gần nhất; pattern chứa `..`/`/`/`\` → về `*`; folder không tồn tại/nhạy cảm → count 0; cap 2000 |
| `/api/skill-verify` | `?name=<skill>` → `{ok, name, verify:[…]}` — đọc khối `verify:` trong frontmatter `SKILL.md` (trust-harness ph-02): mỗi phần tử là check máy `{dir, glob, min_count, fresh_min?, sub?}` (`dir` tương đối `workspace/`) hoặc `{hint}` = dòng checklist người tick. `.devin` bị serve chặn dotfile nên portal đọc qua bridge — serve không mở exception. name lạ → 404; ký tự ngoài `a-z0-9-` → 400 |
| `/api/bots` | `{active, bots, templates}` — bot đã tạo + template nghề từ `skill-packs/roles/` |
| `/api/skills` | `{skills:[{name, desc, origin, disabled?, reason?}]}` — slash-menu trong chat: tên folder `.devin/skills/*/` + mô tả cắt từ frontmatter `description:` của SKILL.md (≤120 ký tự) + `origin` (provenance: `pack:<org>`/`base`/`bank`/`agent`/`user` từ `.devin/skill-origins.json` + membership skill-packs). Khi pack `managed_only` đang áp, skill origin `user` bị cách ly sang `.devin/skills-off/` và hiện trong list với `disabled:true` + `reason` (slash-menu hiện mờ, không gọi được). Chỉ metadata, không trả nội dung file |
| `/api/install-brain` | `{ok, running, state, id, step, log}` — tiến trình cài não (onboarding poll); state `running`/`done`/`error`; proc chết giữa chừng mà state file kẹt `running` → trả `error` (chỉ `.py`) |
| `/api/pick-folder` | `{ok, supported}` — probe nút "duyệt folder" có hiện không (macOS osascript / Windows PowerShell / Linux zenity); OS nào không có cách → UI giấu nút, giữ ô gõ tay |
| `/api/grants` | `{ok, grants:[{key, left}]}` — task grants đang sống (trust-harness ph-04): quyền ~15 phút CHỈ trong memory bridge (không ghi `exec-allowlist.json`); key = `kind|exe|folder`; `left` = giây còn lại. Chip portal "⚡ Đang tự cho phép" + nút Thu hồi. Restart bridge hoặc "Việc mới" → mất sạch |
| `/api/repeat-suggest` | `{suggest:[{key, count, sample_prompt, kind}]}` — top 3 việc lặp ≥3 lần trong 30 ngày (no-llm-macro ph-02) → portal render chip "Lưu thành công cụ". Đếm **lazy lúc GET** (không IO nóng): `.py` đọc tail ≤512KB `chat-history.jsonl`, `.ps1` đếm trên EventStore RAM (restart đếm lại). `prompt_key` = lowercase + bỏ quoted/path/số; workflow đếm theo `wf:<id>` (kind `workflow`, event `wf_run` qua `/api/emit-event`). Lọc: dismissed (`.logs/repeat-dismissed.json`), prompt gọi skill/recipe có sẵn (`.devin/skills` + `skill-packs` + manifest), prompt của chính flow `/tao-cong-cu` |

### POST

| Path | Body | Tác dụng |
|---|---|---|
| `/api/prompt` | `{text, source?, grant?}` | gửi prompt vào não ACP. Não đang bận một lượt khác → `409 {"err":"đang bận"}`. Não chết → bridge tự bật lại, trả 503 "gửi lại sau". `source` ∈ `user`/`schedule`/`watch`/`suggestion`/`beacon` (server-side whitelist, lạ/rỗng → `user`) — ghi vào `user_msg` event + mọi row `consents.jsonl` của lượt, và **standing rule chỉ auto-pass khi `source=="user"`** (việc beacon/schedule/watch khởi động không được hưởng phê duyệt đứng của người). `grant` (dict `{created_by, grant_scope, expires}` — groundwork cho task do bên thứ ba tạo) truyền nguyên vào audit row. **Typed-yes**: text fold-ra đúng "đồng ý"/"gửi đi"/"duyệt"/"cho phép" VÀ đúng MỘT card đang mở còn hạn VÀ Origin loopback → tính như bấm nút duyệt (audit `who=typed-yes`); "ok"/"ừ"/"được"… nằm trong nhóm ambiguous → event `warn` nhắc bấm nút, KHÔNG BAO GIỜ tính là duyệt |
| `/api/cancel` | — | nút "■ Dừng" trong chat: não đang chạy lượt (`prompt_lock` locked) → notification ACP `session/cancel` (không id). Không có lượt → vẫn `{ok:true}` — idempotent, bấm dư không hại. Não phớt lờ cancel thì lượt cứ chạy tới done — endpoint KHÔNG kill process |
| `/api/undo` | `?turn=N` (query) hoặc `{turn}` | nút "↩ Hoàn tác" trên chip checkpoint (trust-harness ph-01): trả file về trạng thái trước lượt N — file sửa/xoá → copy bản cũ từ `workspace/.trash/checkpoints/N/`, file tạo-mới → move vào `.trash/undo-<ts>/` (không xoá hẳn). Lượt đang chạy (`prompt_lock`) → `409`; `turn` lạ → `400`; checkpoint đã prune (quá 20 gần nhất) → `404`; đã undo rồi → `409` "đã hoàn tác" (chặn trả đè file người sửa tay sau đó). Thành công → `{ok, restored[], removed_new[], skipped[]}` + broadcast `{t:"undone",turn,n,skipped}`; checkpoint cũng ghi `skipped` cho file >50MB/đầy 500MB không chụp được, và `skipped_roots` cho root RW ngoài workspace/ vượt cap per-root (5000 file/200MB — bỏ nguyên cụm, event checkpoint kèm `partial:true`, UI hiện "(một phần)") |
| `/api/grants/revoke` | — | thu hồi toàn bộ task grant ngay (nút "Thu hồi" trên chip portal) → `{ok, revoked}`. **OPEN_OK**: thu hồi quyền không thể leo quyền |
| `/api/skills-sync` | — | nạp skill cộng đồng mới sau update release (keep-moat ph-02): merge `.devin/skill-packs/community/` vào `.devin/skills/` — CHỈ THÊM, không đè skill tự tạo; recipes `recipes/community.json` append vào manifest theo command chưa có. Idempotent → `{ok, added}`. **OPEN_OK**: nguồn = pack trong release zip đã verify ed25519 |
| `/api/repeat-dismiss` | `{key}` | nút "Để sau" trên chip gợi ý (no-llm-macro ph-02): ghi `key:true` vào `.logs/repeat-dismissed.json` — key không xuất hiện lại trong `/api/repeat-suggest`. **OPEN_OK** (không gate): chỉ ghi file log nội bộ, cap 200 entry, key ≤200 ký tự |
| `/api/new-task` | — | nút "＋ Việc mới": hội thoại sạch context. Giữ `prompt_lock` suốt `session/new` (não sống — ACP đa session) hoặc `spawn_brain` (não chết/từ chối → respawn); bận → `409`. Broadcast `cleared` (ranh giới: `replay_history` chỉ đọc SAU marker gần nhất — history file KHÔNG xoá) rồi `ready` tự mở lock; `cleared` cũng clear `local_pending` (card gate chờ chết theo hội thoại). Lỗi spawn → `503` |
| `/api/config` | `{terminal?:bool, language?:vi\|en}` | whitelist merge vào `config.json` — chỉ 2 key này. `terminal:true` → spawn ttyd ngay qua term-gate (khỏi restart); `false` → giết theo pidfile/port. `language` đổi ngôn ngữ portal/chat (UI tự reload sau khi ghi). Key lạ → `400` |
| `/api/brain` | `{id}` hoặc `{cmd, args?, terminal?, label?}` | đổi não: ghi `brain.json` + restart agent; preset không đủ `requires` → 404 kèm `missing`; `cmd` chỉ nhận tên lệnh trần `[A-Za-z0-9_.-]+` và ngoài denylist interpreter/exec (exact-match + `_BRAIN_CMD_DENY_RE` cho hậu tố version như `python3.12`; so **case-insensitive**); `terminal` cũng phải tên trần và qua cùng denylist, sai → về `cmd`/preset. **Mọi đổi não → consent gate `202 {pending, msg}`** — kể cả preset (agent tự gọi được endpoint qua token nên preset đổi thẳng = tự kill session); card custom ghi "chạy lệnh tuỳ ý" vì denylist không đầy đủ |
| `/api/respond` | `{id, optionId, remember?}` | hai loại card, CẢ HAI đều **bắt buộc `Origin` loopback** (card ACP: id do não tự khai + não có sẵn token → thiếu Origin là não tự duyệt) — thiếu/khác → `403` và card KHÔNG bị consume: (a) card ACP — `id` phải đang pending (ghi khi bridge dispatch `session/request_permission`, TTL 600s; `id` non-scalar hoặc trùng card đang mở — kể cả `local-*` — bị từ chối ngay lúc đăng ký + báo `-32602` cho agent): không khớp/hết hạn/đã trả → `404`; `optionId` lạ → `400` (không huỷ card). (b) card nội bộ `local-*` (consent gate): nhận `ok`/`__cancel__`; hợp lệ → apply một lần. `optionId:"__cancel__"` = huỷ. **macOS (NATIVE_GATE):** cả hai loại card duyệt qua hộp thoại native (`osascript`) do bridge spawn — option duyệt qua HTTP → `403` dù đủ token+Origin (proof-of-human; card ACP approve pick theo `_pick_allow` — ưu tiên `allow_once` trước `allow_always`, không phải `allow*` đầu tiên); `__cancel__` vẫn nhận qua HTTP và giết dialog đang mở; quyết định phát `perm_done` để UI đóng card. Dialog native KHÔNG có nút cancel — bấm "Không"/hết hạn = declined → đóng card hẳn, không phát lại card đường HTTP. `NATIVE_MAX=2`: đạt trần dialog đang mở thì gate từ chối (`409` cho endpoint, `-32602` cho não ACP) — không queue, không downgrade card. `remember:true` kèm option duyệt (checkbox "lần sau đừng hỏi") → ghi standing rule vào `workspace/standing.json` — bind của chính card đó (site/action/value_hash + cap = mệnh giá lớn nhất parse từ title, **đơn vị đồng**); card thiếu `value_hash` thì bỏ — auto-pass mù cấm. **Task grant (ph-04):** card ACP trên non-native kèm option `__task_grant__` ("Cho phép trong tác vụ", nút confirm-2-nhấn trong UI); bấm → bridge ghi grant memory-only TTL 900s (`kind|exe|folder`) rồi trả option `allow*` thật cho não — card không có option `allow*` nào → KHÔNG ghi grant, báo não `-32602`. Card native macOS giữ nguyên không có option này |
| `/api/delete-lesson` | `{folder}` | consent gate → `202 {pending, msg}`; bấm Đồng ý mới xoá — thực ra **move** vào `workspace/.trash/<folder>-<ts>-<hex>` + gỡ manifest (khôi phục được), không xoá hẳn |
| `/api/save-page` | `{file, html}` | ghi `.html` **chỉ dưới `workspace/`**; tự tạo `<file>.bak` trước khi ghi đè; chặn `..` |
| `/api/permissions` | `{path, access, note?}` hoặc `{paths:[...], access, note?}` | `access` ∈ `read`/`read-write`/**`deny`** (deny thắng mọi allow — cấm một folder con bên trong vùng đã grant). Path nhận cả token trừu tượng `home`/`tmp`/`workspace`/`project-roots` (+ suffix, VD `home/.env`) — resolve ở bridge. consent gate → `202 {pending, msg}`; batch `paths` (≤20) = **một** card, folder không tồn tại đi vào `skipped`; folder nhạy cảm (root, home, `~/.ssh`, keychain, profile trình duyệt, `LaunchAgents`/`Startup`…) → `400` ngay, không card — so **hai chiều**: path nằm dưới HOẶC chứa folder nhạy cảm đều chặn (`~/Library` chứa Keychains); path nằm dưới entry deny hiện có → `400` (cấm thắng mọi cho phép, deny mới thêm sau request cũng bắt lúc apply); `access:"read-write"` trên folder chứa/trong mã nguồn trợ lý (ngoài `workspace`/`.devin/skills`/`.logs` vốn writable sẵn) → `400` — ghi được `tools/*.py` là code chạy ngoài sandbox; lúc bấm Đồng ý (`_apply`) mọi path **re-validate lại** — folder đã mất/đổi thành symlink nhạy cảm sau request bị bỏ qua kèm event `err`, không ghi grant độc; sau khi duyệt: thêm folder + regen `.devin/agent.sb` (macOS — build profile còn kiểm lại từng grant bằng `_grant_ok`: realpath đụng sensitive hoặc diverge khỏi normpath → bỏ emit, chặn symlink swap sau approve); `access:"read-write"` trên folder NGOÀI `workspace/` >5000 file/200MB (cap checkpoint per-root) → response kèm `warn` "Hoàn tác sẽ không cover hết" — cảnh báo trước khi bấm Đồng ý, không chặn grant (probe đếm rẻ dừng sớm) |
| `/api/remove-permission` | `{path}` | consent gate → `202 {pending, msg}`; sau khi duyệt: gỡ quyền + regen `.devin/agent.sb` (macOS) |
| `/api/connections` | `{app, ...}` | cập nhật trạng thái kết nối app; `app.probe` phải khớp schema cố định (`http` chỉ URL loopback, `tabs`/`mcp`/`path`/`wp`/`zalo-oa` theo từng kiểu) — probe tuỳ ý → 400; `app.open_url` chỉ nhận `http(s)://` (`javascript:`/`data:` → 400); `open_url` **mới hoặc đổi** → **consent gate** `202` (card hiện đích link — nút "Mở trang" quen-thuộc trỏ site lạ là phishing); upsert status/name giữ nguyên `open_url` → chạy thẳng |
| `/api/remove-connection` | `{id}` | gỡ kết nối — **consent gate** `202` (agent tự gỡ = mất nút âm thầm) |
| `/api/secrets` | `{app, fields}` | lưu field bí mật (ô `secret:true` trong connections) — **consent gate** `202` (ghi credential là đặc quyền); đổi `url`/`host`/`endpoint` → **xoá toàn bộ field còn lại** sau khi duyệt — giữ creds cũ qua host mới là kênh exfil; card báo trước "sẽ XOÁ thông tin cũ" |
| `/api/setup` | `{language, learner_name, ...}` | onboarding: ghi config, cài skill pack đúng ngôn ngữ. Config đã có `language` (re-setup) → **consent gate** `202 {pending, msg}` — agent gọi lại không đè được skill/config |
| `/api/check-connection` | `{id}` | probe trạng thái app (http/tabs/wp/…) — `run_probe` tự kiểm lại schema trước khi chạy (probe cũ lọt vào file từ trước khi có check) |
| `/api/bot` | `{action, ...}` | `create`/`activate`/`delete`/`rename` bot; `create` kẹp `instructions` ≤500 chữ + `recipes` chuẩn hoá `{command, meaning}` (≤20×~120) + cap 50 bot; activate/delete → **consent gate** `202` — card activate **preview trích `instructions`** (payload nạp mọi session) chứ không chỉ hiện tên; activate → cài skill thiếu + ghi `workspace/bot.md`; `id:null` → bỏ chọn |
| `/api/bot-import` | `{file: "<base64 zip>"}` | bung bundle bot vào temp → trả `{preview:{stage,name,avatar,instructions,skills,needs,bundled}}`; chống zip-slip; body cap 8MB |
| `/api/bot-import-confirm` | `{stage}` | ghi thật: cài skill (không đè) + thêm bot vào `bots.json`; KHÔNG tự activate; stage dùng một lần |
| `/api/install-brain` | `{id}` hoặc `{id, login:true}` | cài não một nút (`tools/install-brain.py` — preset có `auto:true`, node portable trong `DATA/node`, không cần admin) hoặc mở terminal đăng nhập não (OAuth cần terminal thật, chích PATH `DATA/node` cho não cài lén). **Chỉ `.py`** (ps1 đã đóng băng). Máy đã onboard/fleet → **consent gate** `202 {pending, msg}`; máy chưa onboard → chạy luôn (nút bấm là consent, y hệt `/api/setup` lần đầu); POST lặp lúc đang cài = no-op |
| `/api/pick-folder` | — | mở hộp chọn folder native (macOS `osascript` / Windows WinForms `FolderBrowserDialog` qua `powershell -STA` / Linux `zenity`) → `{ok, path}` dạng `~/...`; serial một hộp (`_pick_folder_lock`), timeout/huỷ → `{cancelled:true}` (walkthrough `pick-file`, settings "+ thêm folder") |
| `/api/reveal` | `{path}` | `open -R` / `explorer /select,` / `xdg-open` folder-chứa (highlight không thực thi file) — nút "Mở trong Finder" của walkthrough + chip 📂 trên path trong chat; cùng chống-oracle của check-path: chỉ dưới `~`, không `.devin`, không vùng nhạy; không tồn tại → lỗi |
| `/api/upload-paste` | `{data, mime?}` | dán ảnh vào ô chat → ghi `workspace/inbox/paste-<ts>.<ext>`; `data` nhận data-URL hoặc base64 trần; whitelist mime (png/jpg/gif/webp/bmp); cap 10MB sau giải mã; tên file server tự đặt; trả `{ok, path}` tương đối để chèn vào prompt |
| `/api/support-bundle` | — | nút "Gói nhật ký lỗi" trong Cài đặt → **consent gate** `202` (nhật ký rời máy); duyệt → zip `.logs/` (bỏ `chat-history*`, file >5MB) + `config.json` rút gọn (`language`/`learner_name`/`terminal` — không secret) ra Desktop → OneDrive/Desktop → Downloads (đích cố định, không nhận từ client), rồi reveal file |
| `/api/emit-event` | `{t, source?, ...}` | kênh event nội bộ cho đồng nghiệp bridge (ext-bridge → `inj_suspect`/`loop_detected`/`warn`, launcher → `env_scrub`) — append vào event store để beacon đếm thống kê. `t` phải trong whitelist `inj_suspect`/`perm:auto`/`env_scrub`/`loop_detected`/`warn`/`wf_run` (portal đếm workflow chạy cho repeat-suggest), type lạ → `400`; field lọc qua whitelist (`action`/`patterns`/`dropped`/`title`/`pattern`/`msg`/`kind`/`tab`) + `source` (mặc định `beacon`). `err` CỐ Ý không nhận — broadcast `err` clear toàn bộ card đang mở + mark lượt done; tín hiệu rollout (`pack_applied`/`update_applied`) cũng không cho phát — agent tự emit được giả báo "đã update" (audit-6 F8) |
| `/api/standing` | `{index}` hoặc `{site, action}` | xoá standing rule — xoá quyền tự-làm = GIẢM quyền nên **không gate** (OPEN_OK): agent xoá được rule nhưng hệ quả chỉ là trợ lý hỏi lại nhiều hơn. Thêm rule chỉ có một đường: tick "đừng hỏi" + duyệt card (ghi `bind` của lần đó — auto-pass mù cấm). Rule khớp đủ site+action+`value_hash`+cap (mệnh giá trong title ≤ cap) mới auto-pass `who=standing`; dùng xong `use_count++` |
| `/api/habit/save` | `{tool, steps:[{op, target_label?, host?}]}` | ghi `habit` vào `workspace/<tool>/walkthrough.json` — gợi-ý-thứ-tự cho guided replay (mo-web), **sanitize cứng**: chỉ giữ `op` (whitelist op) + `target_label` (≤80) + `host` (≤120), KHÔNG text nội dung; giữ `fail_count`/`retired` cũ. `tool` phải `tool-XX-*` và walkthrough phải tồn tại |
| `/api/habit/fail` | `{tool}` | `fail_count++`; `>=3` → `retired:true` trong walkthrough **và** manifest lesson (portal hiện badge "⟳ dạy lại") |
| `/api/fs-op` | `{op, src?, dst?, script?, args?}` | chuỗi bước file/tool xác-định-trước không tốn não (no-llm-macro): `copy`/`copy_tree`/`move`/`delete`/`tool`. Đích phải trong vùng `perm_allows_write` (workspace/.devin/skills/.logs hoặc grant `read-write`) — sensitive + deny chặn trước; `delete` = move vào `workspace/.trash/fs-op-<ts>/` (hoàn tác được); `tool` chỉ chạy `tools/*.py` qua denylist + argv siết metachar + timeout 120s. Mọi op ghi audit `consents.jsonl` (`who=macro`) |

---

## 3. serve :8080 — static file server (`tools/serve.py`)

Không có API — chỉ GET file tĩnh. Đặc điểm:

- **Host check**: chỉ nhận `Host:` thuộc `localhost`/`127.0.0.1`/`[::1]`
  (mọi port) — chống DNS rebinding; Host khác/thiếu → 403. `serve.ps1`
  miễn lo (http.sys chỉ bind prefix localhost).
- Chặn đường dẫn chứa dotfiles (`.devin`, `.git`) — secrets của học viên
  nằm trong `.devin/`, không được lộ ra HTTP.
- **CSP** trên mọi `.html` dưới `/workspace/` và `/intro/` (so path
  đã-unquote + lower-case — `%6dy-course`/`/MY-COURSE` không bypass;
  gắn kể cả response 206): **`sandbox allow-scripts
  allow-top-navigation-by-user-activation allow-popups
  allow-modals`** — trang rơi vào
  opaque origin (không `allow-same-origin`): không đọc được
  `localStorage.bridge_token`, không DOM-đọc portal qua
  iframe/`window.open`, không register service worker — kèm
  `connect-src 'none'` chặn mọi fetch/XHR/WS. Clone-view sửa trang qua
  `srcdoc` đã lọc script vì trang giờ opaque (không đọc DOM được nữa).
- HTTP/1.1 keep-alive; `/web/vendor/*` cache `max-age=3600`, còn lại
  `no-store`; `Range` single-range → `206` + `Content-Range`
  (`bytes=-N` = suffix), vượt biên → `416`, multi-range → `200` trọn.
- `GET /web/` → portal · `/workspace/trang-*.html` → file clone ·
  `/web/clone-view.html?src=/workspace/<file>.html` → viewer sửa trang.

## 4. ttyd :7681 — terminal (tuỳ chọn)

Không spawn não trần — mọi đường đều qua **term-gate**
(`tools/term-gate.sh` / `.ps1`, áp ở `start.sh`, `chat-terminal.ps1`,
`tools/launcher.py`; `term-gate.cmd` chỉ còn là forwarder không-kèm-arg
— `.cmd` không thể đọc `%1` an toàn, expansion re-parse → injection):

```
ttyd -p 7681 -i 127.0.0.1 -W -a <gate>
```

`-a` cho ttyd append `?arg=` của URL iframe vào cuối lệnh gate; portal
(`app.js`) tự gắn `?arg=<BRIDGE_TOKEN>`. Gate đòi nhập đúng mã kết nối
trong shell (sai 3 lần → thoát; `.sh` timeout 90s mỗi lần đọc — `.cmd`
không có timeout được do `set /p`) rồi mới `exec <não>` —
macOS bọc thêm `sandbox-exec -f .devin/agent.sb`. `TROLY_TERM_STRICT=1`
bỏ qua `?arg=` luôn hỏi tay — token qua argv lộ trong `ps` của máy
multi-user. Trang web lạ mở được
WS ttyd nhưng chỉ gặp prompt mã, không chạm được shell.
