# ai-assistant — Codebase Summary

Bản đồ file theo vai trò. Inventory thật: `git ls-files`.

## Root

| File | Vai trò |
|---|---|
| `AGENTS.md` | Persona "giáo viên ELI10" + quy tắc an toàn — áp cho mọi session agent |
| `README.md` | Giới thiệu + cấu trúc folder |
| `SETUP.md` | Hướng dẫn cài cho học viên (Windows Terminal, Devin CLI, ttyd) |
| `start.bat` / `start.sh` | Launcher: serve :8080 + chat-bridge :7682 + ext-bridge :7684 + ttyd :7681 (chỉ khi `config.terminal` — mặc định TẮT, tiết RAM) + mở browser. `start.bat` (portable lane) chạy `apply-update.py` áp staged update TRƯỚC khi mở bridge, `win_integrate.py ensure` (shortcut/autostart/uninstall entry), spawn `tray.py`, rồi `update.py --check` nền sau |
| `brain.json` | "Não" agent đang dùng — `{id,label,cmd,args,terminal}`; mặc định devin, đổi trong onboarding/panel Cài đặt hoặc `POST /api/brain`. Field phụ `advisor {cmd,args,timeout}` (tuỳ chọn, ph-03) = não rẻ soi action gated trước card — giữ nguyên khi đổi não chính |

## tools/ — các bridge và tiện ích (chỉ runtime — ship vào bản cài)

| File | Vai trò |
|---|---|
| `serve.py` | Static server: chặn dotfiles, Host check chống rebinding, CSP `sandbox` opaque-origin `/workspace/`+`/intro/`, Range, keep-alive; bind thêm `::1` khi BIND=127.0.0.1 (Win11 resolve `localhost`→`::1`) |
| `chat-bridge.py` | Chat portal ↔ não ACP (`brain.json` chọn não, `/api/brain` đổi nóng); API config/permissions/connections/secrets/save-page/skills/standing/habit/fs-op/doctor/upload-paste; long-poll + prompt_lock + respond-gate + `/api/cancel` + `/api/new-task`; checkpoint `.trash/checkpoints/` + `/api/undo` nút Hoàn tác (ph-01); `/api/repeat-suggest`+`/api/repeat-dismiss` chip gợi ý lưu-công-cụ (no-llm-macro ph-02 — đếm tail history, dismissed chung `.logs/repeat-dismissed.json`); **consent pipeline** cho mọi `request_permission` của não: org rules `.devin/rules/*.json` (deny→trả lỗi não, ask→ép card) → standing rules `workspace/standing.json` (auto-pass khi khớp đủ site+action+value_hash+cap, chỉ task `source==user`) → task grant → exec allowlist → card; card TTL 600s (sweeper → `perm_expired` + lỗi JSON-RPC cho não + audit); typed-yes ("đồng ý" đúng-1-card đòi Origin); turn-state `workspace/.turn-state.json` + card `interrupted` khi restart giữa việc; mọi quyết định → `.logs/consents.jsonl`; advisor lane não phụ soi action trước card (`brain.json` field `advisor`); stderr não → `.logs/brain-stderr.log` + card lỗi dịch-allowlist; spawn não qua Seatbelt (macOS) / `agent_spawn.py` ctypes `CreateProcessWithLogonW` dưới `troly-agent` (Windows, khi có cred) |
| `agent_spawn.py` | Port ctypes của AgentSpawn (retire-ps1): `read_cred` (DPAPI `CryptUnprotectData` đọc `.devin/agent-user.cred`), `sandbox_env` (env allowlist cho não), `spawn` (`CreateProcessWithLogonW` + anonymous pipes + Job `KILL_ON_JOB_CLOSE`), `AgentProc` shim giống `Popen`; `SpawnError` → bridge degrade spawn thường + warn |
| `term-gate.sh` / `.ps1` | Cửa gác giữa ttyd và não — đòi mã kết nối (từ `?arg=`) trước khi exec não; macOS bọc sandbox-exec. Windows BẮT BUỘC `.ps1` (batch không đọc argv an toàn — `.cmd` đã xoá) |
| `read-brain.py` | Đọc `brain.json` → in `cmd|terminal` ĐÃ validate (charset + deny-list) — `start.bat`/`chat-terminal.py` dùng chung, tránh expansion injection trong batch |
| `gen-sandbox.py` | Sinh `.devin/agent.sb` từ `permissions.json` — whitelist write + deny-enumerate read + deny exec binary thoát-sandbox; `_grant_ok` re-validate từng grant lúc build (path_sensitive trên realpath + symlink-divergence) — enforcement point chặn TOCTOU |
| `path_guard.py` | Policy đường dẫn nhạy cảm + loader `permissions.json` dùng CHUNG: `path_sensitive` (two-way, case-insensitive, realpath), `rw_grant_ok`, `resolve_special_path` (token `home`/`tmp`/`workspace`/`project-roots`), `load_perm_entries` (forward-compat — entry schema lạ gom vào `unknown`, warn một lần, không crash không ngầm-allow), `perm_denied` (entry `access:"deny"` thắng mọi allow), `perm_allows_write` — chat-bridge kiểm lúc request/apply, gen-sandbox kiểm lúc phát quyền. Tên underscore bắt buộc; lọc `isabs` sau expanduser |
| `cmd_deny.py` | Deny-list interpreter/exec-helper dùng CHUNG (`BRAIN_CMD_DENY` + version regex + first_token/pattern_cmd_denied) — chat-bridge validate cmd não, apply-pack lint, exec_allowed; **+ org rules** `load_org_rules`/`org_rule_match`/`rule_match` cho `.devin/rules/*.json` (schema `{rules:[{id,glob,action,why,match,not_match}]}` — `why` bắt buộc, self-test `match`/`not_match` chạy lúc load); mirror tay trong term-gate.sh/ps1 |
| `setup-agent-user.ps1` | Windows sandbox (admin một lần): tạo user hạn chế `troly-agent`, ACL icacls tương đương Seatbelt, credential DPAPI → `.devin/agent-user.cred`; `chat-bridge.py` spawn não cross-user qua `CreateProcessWithLogonW` (`agent_spawn.py` + Job Object) — verify trên CI `test-windows` |
| `launcher.py` | Supervisor của bản đóng gói (`troly`) — tự dựng `~/TroLyAI`, spawn 4 process; copy code theo `CODE_DIRS`/`CODE_FILES` (tests/ + scripts/ KHÔNG ship — bản cài nhẹ hơn ~150KB) |
| `apply-update.py` | Áp staged update cho lane in-place (portable start.bat, DATA==SRC — launcher.apply_pending early-return ở đó); `start.bat` gọi TRƯỚC khi mở bridge + `update.py --check` nền SAU; `--rollback` dựng `backup-code-*`; `python/` nằm ngoài whitelist → interpreter không bị đè |
| `win_integrate.py` | Windows first-class: tạo shortcut Start Menu/Desktop/Startup bằng WScript.Shell COM (một PowerShell setup-time, chỉ khi thiếu/app đổi chỗ), entry HKCU `Uninstall\TroLyAI`, toggle `autostart` theo `workspace/config.json` qua `/api/config`, helper kill process app theo cmdline cho tray/uninstall |
| `tray.py` | Icon khay Windows bằng ctypes `Shell_NotifyIconW` + hidden window (không pystray/Pillow); mutex single-instance; menu Mở portal đúng token / Khởi động lại / Thoát — Thoát giết bridge trước để Job kéo não xuống, rồi pythonw/ttyd còn lại; luôn `NIM_DELETE` trước khi thoát |
| `uninstall.py` | Gỡ portable: kill process theo cmdline chứa app dir → xoá shortcut + HKCU Uninstall → spawn `cmd` detached delayed-delete rồi `os._exit` để nhả lock `python.exe`; mặc định keep-data xoá từng item trừ `workspace/`+`.devin/`, full chỉ khi xác nhận rõ |
| `chat-terminal.py` | Chạy ttyd theme sáng font lớn (Windows), qua term-gate.ps1 |
| `ext-bridge.py` | HTTP `/api/browser` ↔ WS extension — lái trình duyệt thật; WS auth trước handshake, cap 64MB; **loop-gate**: đếm action lặp y-hệt (per tab+action+bind) → `loop_detected` sau ngưỡng; action mang `bind` re-check trước khi chạy (lệch card → `warn` `bind_mismatch` + trả lỗi); emit-event qua `/api/emit-event` với `source:"beacon"` |
| `install-brain.py` | Cài não một nút cho preset `auto:true`: Gemini = portable Node pin-sha256 vào `DATA/node` + `npm i -g` (không cần admin), Devin = installer chính thức; gọi qua `POST /api/install-brain`, tiến trình poll bằng GET cùng path |
| `ensure-deps.py` | Tạo `.venv/` RIÊNG trong folder dữ liệu + pip các gói skill cần (openpyxl, python-docx) — idempotent, launcher gọi nền mỗi boot; không đụng Python hệ thống (tránh "externally-managed-environment") |
| `scene-player.html` | Player cho `scene.json` (demo có điều khiển) — pipeline media dormant, luồng tool mặc định không dùng |
| `render-video.py` / `tts-vieneu.py` | Render `video.mp4` từ `scene.json`: chụp frame scene-player bằng trình duyệt headless + ghép ffmpeg, xuất kèm `.vtt` theo timing; giọng đọc ưu tiên VieNeu-TTS local (Apache-2.0, env `TTS_PY`/`TTS_VOICE`), fallback `say`/SAPI — dormant cùng scene-player |
| `beacon.py` | Máy nhân viên → collector: pair (pending → approve ghi `pending_key` → pair sau nhận `machine_key`) rồi snapshot 15' (đếm lượt/version/license — không nội dung); pending poll 60s, fail backoff 300s×3 |
| `collector.py` | Trung tâm fleet (3 tier cùng code): pairing + approve/revoke + repair (re-pair máy approved → cờ `repair`, cấp lại key qua `pending_key` — migration v2), license check, dashboard, store `releases/` + `packs/` phát xuống, mirror upstream 6h. Khoá 3 tầng: `beacon_secret`/`admin_key` per-org, `telemetry.key` chỉ org-ping, `vendor_read_key` rollup-only + `release_key` upload release |
| `update.py` | Máy kéo release: manifest no-redirect → sha256 + ed25519 (`ed25519.py` vendored, `vendor-pubkey`) → stage `.devin/update-stage/` → launcher apply + rollback |
| `ed25519.py` + `vendor-pubkey` | Pure-Python ed25519 vendored (update.py verify sig release — không phụ thuộc pip) + pubkey của vendor; `TROLY_VENDOR_PUBKEY` override cho test |
| `apply-pack.py` | Áp config-pack cty vào `.devin/` — lint exec_allowlist, permissions/exec_allowlist chỉ máy mới, rules.local.md; **`trust.tier` = caller-scoped authority** (`org-prepend`/`org-append`/`agent`/`user`, thiếu → `org-append`): tier `agent`/`user` chỉ được mang skills — pack còn viết rules/allowlist/brain… → reject cả pack; `managed_only` (chỉ org) cách ly skill origin `user` sang `.devin/skills-off/` (reversible); `rules_prepend_md` compose trước `rules_local_md`; provenance ghi `.devin/skill-origins.json` (`pack:<org>`/`bank`/`agent`) — resolve fallback `user`; fail-closed: lint trước, skill ghi qua staging dir |
| `content_guard.py` | Lớp ranh giới: wrap UNTRUSTED (sanitize marker + NFKC fold + id hash + **strip LLM special tokens** `<|im_start|>`/`[INST]`/`<<SYS>>`…), detect_injection advisory, scrub_env allowlist spawn, exec_allowed glob |
| `doctor.py` | Checklist sức khỏe read-only → `GET /api/doctor` — brain.json/deps/quyền/tokens + `consent_chain` (verify hash-chain khi `.logs/consents.jsonl` có sẵn), nhãn vi/en theo `config.language`, JSON hoặc text |
| `audit_verify.py` | Verify consents.jsonl hash-chain OFFLINE (`seq`+`prev=sha256(bytes-dòng-trước)`): báo break từng dòng, truncation qua `.head`, legacy entries; `--export` xuất report JSON (pin `head_hash` ở collector sau này) |
| `plan_status.py` | `plans/status.json` = bản máy của INDEX.md (Anthropic: model ít tự ý sửa JSON hơn Markdown): `--set <id> <status>` / `--rm` / `--check` so INDEX (full-id đầu dòng + short-name khớp slug folder; dòng không-x thắng `[x]`; `blocked` không biểu diễn được trong INDEX → không tính lệch) / list |
| `backup.py` | Snapshot `.devin/`+`workspace/` trước update/pack-apply — giữ 5 bản |
| `skill_lint.py` | Lint SKILL.md trước khi vào bank (consent-harden ph-02): `skill_ok()` strict cho skill mới/unpack, advisory-warn cho skill đã ship — chặn "công thức" chứa lệnh ẩn tự-duy-trì qua phiên |
| `export-skills.sh` | keep-moat ph-03: bung `.devin/skill-packs/{vi,en,community}` ra repo public `troly-skills` (một chiều, registry Agent Skills) — chạy lúc release |
| `gom-file.py` / `nen-anh.py` | Helper lệnh dạng atomic cho workflow macro (no-llm-macro ph-01) — gom folder theo loại / nén+đổi tên ảnh; skill `/gom-file`+`/nen-anh` và recipe gọi qua `fs-op tool` |

## tests/ — test suite (stdlib, KHÔNG ship vào bản cài)

| File | Vai trò |
|---|---|
| `test-bridges.py` | Smoke test endpoint: auth 401, save-page sandbox, brain whitelist — spawn bridge thật trên port động |
| `test-packs.py` | Diff `.devin/skills/` ↔ `skill-packs/` + kiểm recipes trỏ đúng skill — bắt "quên đồng bộ pack" |
| `test-gates.py` | Mọi endpoint POST `/api/*` phải khai `GATED` (handler gọi `gate_local`) hoặc `OPEN_OK` — bắt "write đặc quyền quên consent gate"; enumerate `POST_ROUTES` dict rồi quét source method đích |
| `test-walkthrough.py` | Validator walkthrough.json: kinds/fields/`{{var}}`/cond/media tồn tại + từ cấm ("đơn giản", "chỉ cần"…) — skill `/tao-cong-cu` bắt buộc chạy sau khi sinh |
| `test-fleet.py` | GATE plan 1: collector thật, đủ vòng đời pair→approve→beacon→revoke + parity endpoint-set collector↔worker (`WORKER_ONLY` khai rõ) |
| `test-worker.py` | Integration worker: `wrangler dev` + D1 local — bootstrap lock, login/session, orgs+license HMAC, cross-org 403/404, rotate-secret, audit, last-master lock |
| `test-distribution.py` | GATE plan 2: ký→verify→stage→apply pack→rollback hermetic |
| `test-content-guard.py` | GATE plan 6: wrap byte-shape, sanitize, fold+detect, allowlist, scrub, live /api/emit-event |
| `test-consent-flow.py` | consent-harden ph-06: typed-yes (đúng-1-card + Origin), turn-state, `interrupted` card, TTL `perm_expired`, consents.jsonl |
| `test-approval-bind.py` | consent-learns ph-01: `_perm_bind` (host+target+value_hash), audit row mang bind |
| `test-standing.py` | ph-02: standing rule → auto-pass `who=standing`, cap đơn vị đồng, source≠user thì không hưởng |
| `test-advisor.py` | ph-03: verdict parser + `load_brain` sanitize advisor + live card kèm advice, advisor down/unclear → card vẫn hiện |
| `test-task-source.py` | ph-06: `source`/`grant` vào audit + `user_msg`, beacon không hưởng standing, restart `interrupted` |
| `test-org-rules.py` | `.devin/rules/*.json`: glob deny/ask, why bắt buộc, self-test match/not_match |
| `test-trust-tier.py` | ph-04: tier reject vượt quyền, managed_only quarantine+restore, origin resolve, rules_prepend |
| `test-habit.py` | ph-05: `/api/habit/save` sanitize (không text), `/api/habit/fail`×3 → retired walkthrough+manifest |
| `test-fs-op.py` | `/api/fs-op`: vùng ghi `perm_allows_write`, delete→.trash, tool whitelist + denylist argv |
| `test-consent-chain.py` | harness-lessons ph-04: hash-chain `seq`+`prev` trong consents.jsonl, `audit_verify` tamper/truncate/legacy, head file |
| `test-checkpoint.py` | trust-harness ph-01: checkpoint begin/end/diff, undo (sửa→bản cũ, tạo→.trash, xoá→trả lại, 2 lần→409, prune→404), hardlink incremental, prune 20, perf, cap per-root (skipped_roots + warn + partial + không deleted/created ma) |
| `test-task-grant.py` | trust-harness ph-04: task grant memory-only — card→grant→auto-pass cùng pattern, pattern khác vẫn hỏi, revoke→hỏi lại, new-task→mất, TTL hết, deny vẫn chặn, `exec-allowlist.json` không bị đụng |
| `test-repeat-suggest.py` | no-llm-macro ph-02: `_repeat_key` normalize, đếm ≥3, lọc dismissed/skill/tao-cong-cu, `wf_run` kind workflow, ts 30d, top3, dismiss persist |
| `test-plan-status.py` | harness-lessons ph-02: `plans/status.json` parse + enum + folder tồn tại, `--check` bắt lệch INDEX trên bản copy |
| `test-permissions-schema.py` | permissions.json: deny entries, special-path tokens, forward-compat unknown |
| `test-skill-lint.py` | `tools/skill_lint.py` — lint SKILL.md (strict mới / advisory shipped) |
| `test-moweb-loop.py` | ext-bridge loop-gate: action lặp → `loop_detected`, bind mismatch → lỗi |
| `test-agent-spawn.py` | Smoke test S4 (Windows, cần admin): `agent_spawn.spawn` ctypes → cross-user `troly-agent` → verify deny-read/write ACL + stdio + Job kill + sai pass + e2e bridge → `pong:troly-agent` |
| `test-win-integrate.py` | Unit win-firstclass chạy cả non-Windows: path shortcut, PowerShell EncodedCommand, `autostart:false` chặn Startup lnk, ensure idempotent trên mock fs, uninstall `--dry-run` keep-data, tray portal URL — không đụng registry/fs thật |
| `test-fakebrain.cs` | Não ACP giả cho CI S4 (build thành fakebrain.exe): trả initialize/session/new + echo `pong:<user>` — chứng minh não chạy dưới troly-agent thật |
| `fixtures/` | Não/ACP giả dùng chung cho live tests (standing/advisor/task-source) |

## scripts/ — build, ký, release (KHÔNG ship vào bản cài)

| File | Vai trò |
|---|---|
| `build.sh` | Đóng gói binary một file (PyInstaller) — macOS |
| `build-win-portable.sh` | Zip Windows portable: Python embeddable python.org pin sha256 (đã ký PSF → né AV flag) + `_pth` bật site-packages + deps vendor sẵn vào `Lib/site-packages` + payload release; chạy trên macOS — không cần Windows box |
| `secret-scan.py` | Quét secret trong zip release — gate chung của build-release.sh + build-win-portable.sh |
| `build-release.sh` | Release-readiness gate: test suite + secret-scan zip + changelog + git sạch |
| `build-ext.sh` | Zip `extension/` → `dist/troly-ext-<ver>.zip` upload Web Store — lint giữ `key` (EXT_ID), connectable localhost-only |
| `sign-macos.sh` + `entitlements.plist` | macOS: codesign Developer ID + notarize (`notarytool --wait`) + verify quarantine — CI gọi cùng chuỗi qua secrets, local qua keychain profile `troly-notary` |
| `sign-release.py` | Vendor: ký release offline bằng ed25519 (`sys.path` trỏ `tools/ed25519.py` + pubkey `tools/vendor-pubkey`; `--gen-key` sinh cặp khoá, privkey KHÔNG vào repo) |
| `make-license.py` | Vendor: cấp license.json ký HMAC theo org/seats/expiry |
| `sync-fork.sh` | Hút phần IMA-only từ `../ima-assistant` → `packs/ima/pack.json` (skill diff, config, workflows, rules) |
| `clone-compare.py` | So clone vs nguồn: `harvest`/`styles`/`shot` — pha 4 của /clone-trang |
| `vmgate.ps1` / `vmgate2.ps1` / `vmgate3.ps1` | Dev tool: chạy gate trên VM Win11 — vmgate = sandbox ctypes (`pong:troly-agent`), vmgate2 = boot full `start.bat` qua `%PY%`, vmgate3 = win-firstclass (shortcut/autostart/tray/uninstall); kéo code qua http server trên host |

## worker/ + collector-web/ — fleet hosted tier

| Đường | Vai trò |
|---|---|
| `worker/` | **Port của collector.py** sang Cloudflare Workers + D1 + R2 — tier vendor-hosted ĐANG CHẠY tại `troly.hieuspace.com/fleet/`; `wrangler.toml` (route/cron/binding), `src/index.js`, `schema.sql`; thêm tầng tài khoản admin 2-role (admins/sessions/audit trong D1) |
| `collector-web/` | Dashboard fleet (`index.html`): login 2 cửa (tài khoản / dán key) + tab theo vai trò — Máy, Công ty, Tài khoản, Nhật ký, Pack; cũng ship vào bản cài làm trang admin local cho IT |

## deploy/ — bộ cài cho đội triển khai

| File | Vai trò |
|---|---|
| `DEPLOY.md` | Hướng dẫn cài N máy: kiến trúc 30s, bộ cài cty, 3 tier collector, nghiệm thu, vận hành, rollback |
| `install.ps1` / `install.sh` | Cài 1 máy: copy code (loại state/machine-local, kèm `python/` từ bản portable), ttyd, license+fleet vào `.devin/`, shortcut/LaunchAgent — đường admin-install (GPO/Intune), không phải parity |
| `install-brain.ps1` | IT cài sẵn não trước khi giao máy (fleet) — portable Node pin-sha256 + `npm i -g` não + trình cài Devin; khác `tools/install-brain.*` là chạy ngoài portal, không qua POST |
| `force-install.md` | Extension qua policy: Registry/GPO/plist `ExtensionInstallForcelist` — tự cài + tự update |
| `CHECKLIST.md` | Bản in 1 trang tick từng máy |
| `vendor-infra.md` | Hạ tầng vendor trên troly.hieuspace.com: site, /releases/, /fleet/ hosted collector, org-ping |
| `company/` | Người cài tự tạo — đặt `license.json` + `fleet.json` của cty trước khi zip bộ cài |

## extension/ — MV3 "Trợ Lý AI"

| File | Vai trò |
|---|---|
| `manifest.json` | Quyền: tabs, debugger (CDP cho nhóm t*), scripting, storage |
| `background.js` | WS client tới ext-bridge; dispatch action; tab/debugger control |
| `content.js` | Snapshot cây, click/type/scroll, trích dom/styles/assets/css trong trang |

## web/ — portal

| File | Vai trò |
|---|---|
| `index.html` + `app.js` + `styles.css` | Portal chính: danh sách công cụ từ manifest, tab Chat/Terminal, section Quy trình (workflow cards) |
| `chat.html` | Giao diện chat bong bóng (markdown) ↔ chat-bridge |
| `clone-view.html` | Viewer trang clone: toàn màn hình, thanh sửa nội dung tại chỗ, Lưu/Tải về |
| `onboarding.html` | Wizard lần đầu: ngôn ngữ, tên, folder, app kết nối |
| `vendor/` | Thư viện đóng gói sẵn cho trang tĩnh |

## .devin/

| Đường | Vai trò |
|---|---|
| `skills/<tên>/SKILL.md` | Skill đang active — onboarding copy từ skill-packs |
| `skills-off/` | Skill origin `user` bị cách ly khi pack `managed_only` áp — trả về `skills/` khi flag tắt |
| `skill-origins.json` | Provenance `{sid:{origin,ts}}` — pack:`<org>` / `bank` / `agent` / `user`; `/api/skills` + managed_only resolve theo đây |
| `managed-mode.json` | `{managed_only}` cờ do pack org bật — nguồn quyết định quarantine |
| `rules/*.json` | Luật công ty — glob deny/ask so lệnh thật TRƯỚC mọi shortcut consent (loader trong `cmd_deny.py`) |
| `exec-allowlist.json` | Glob auto-duyệt — lọc metachar, match trên field lệnh thật |
| `skill-packs/vi/` | 21 skill tiếng Việt (/phong-van /huong-dan /doc-zalo /tao-cong-cu …) |
| `skill-packs/en/` | 21 skill English tương ứng (/interview /guide /read-zalo /make-tool …) |
| `skill-packs/community/` | Skill cộng đồng từ repo public `troly-skills` (keep-moat ph-02) — ship trong zip release; `_merge_community_pack` (setup + `/api/skills-sync`) merge CHỈ-THÊM vào `.devin/skills/`, không đè skill tự tạo |
| `skill-packs/recipes/` | `<lang>.json` — recipes sidebar theo ngôn ngữ, `/api/setup` ghi vào manifest; `community.json` = recipes của pack cộng đồng (skills-sync append theo command chưa có) |
| `agents/slide-builder.md` | Subagent dựng `slides.html` — GIỮ LẠI cho sau này, luồng phỏng vấn không gọi |
| `agents/video-builder.md` | Subagent `video-script.md` + `video.mp4` — GIỮ LẠI, luồng không gọi |

## templates/

`walkthrough.json` — schema màn hướng dẫn tương tác (16 step kinds:
say/prompt/input/choice/pick-file/open-url/wait-perm/wait-run/auto/
spotlight/open/watch/download/check/copy/done + cond/optional/
then_probe/media) + field `habit {steps:[{op,target_label,host}],
fail_count, retired}` — gợi ý thứ tự cho guided replay, KHÔNG phải
macro. `lesson.md` — khung guide.md (bản đọc của
walkthrough). `exercise.md`/`video-script`/`slide-deck.html` giữ lại
cho slide-builder/video-builder — luồng mặc định không dùng.

## Walkthrough (portal)

`web/app.js` render walkthrough.json thành modal từng-bước (overlay +
spotlight + widget theo kind): `prompt` POST `/api/prompt`, `wait-*`/
`auto` poll `/api/poll` tự qua bước, `open` gọi `/api/reveal` mở
Finder, `cond` probe `/api/check-connection`+`/api/check-path`,
`optional` nút Bỏ qua, tiến trình lưu localStorage. Validator
`tests/test-walkthrough.py`. Runner là renderer câm — trí tuệ sinh
nội dung nằm trong skill `/tao-cong-cu` (en: `/make-tool`), kèm pattern
prompt-optional + wait-run lặp gánh lượt hỏi lẻ giữa run.

## workspace/ — dữ liệu của học viên

| Đường | Vai trò |
|---|---|
| `config.json` | `language`, `learner_name` — onboarding ghi |
| `permissions.json` | Folder agent được đọc/ghi ngoài workspace |
| `connections.json` | Trạng thái kết nối app/web + field bí mật (`secret:true`) |
| `manifest.json` | Danh sách công cụ — portal đọc để render |
| `learner.json` | Sổ nhớ buổi phỏng vấn (phong-van-upgrade): `{learner_name, role, goal, tools_used, pains[]}` — pain `{desc, freq, per_time, connector, file_example, spec, status, tool}`; status `heard→approved→built→ran` ghi tăng dần. Nguồn sự thật profile (manifest.learner_name chỉ là bản copy cho portal); `/huong-dan` đọc để gọi đúng tên/nỗi đau, re-entry `/phong-van` đọc để tiếp việc dở |
| `tool-XX-<slug>/` | Một công cụ: walkthrough.json + guide.md — công cụ sinh trước đợt rework có thể kèm slides.html/video.mp4/exercise.md |
| `standing.json` | Standing rules "đừng hỏi lần sau" `[{site, action, cap, note, bind, created, use_count}]` — auto-pass khớp đủ bind+cap, chỉ `source=="user"` |
| `.turn-state.json` | `{state: running|done, run_id, ts}` — lượt cuối còn running khi bridge chết → restart báo `interrupted` |
| `.trash/` | Đích của mọi thao tác "xoá" (lesson qua `/api/delete-lesson`, fs-op `delete`) — hoàn tác được. `checkpoints/<turn>/` = snapshot vùng-ghi đầu lượt (hardlink file không đổi, giữ 20 gần nhất, cap 2GB; root RW ngoài workspace/ >5000 file/200MB bỏ nguyên cụm — `skipped_roots` trong manifest, diff cuối lượt theo manifest chứ không áp cap hiện tại) cho nút Hoàn tác; `undo-<ts>/` = file tạo-mới bị hoàn tác |
| `tasks/<slug>/` | Sổ việc kéo-dài nhiều session (convention AGENTS.md mục 7): `task.json` `[{step,done}]` chỉ-tick-sau-verify + `progress.txt` + `run.md` (cách resume); xong → `tasks/_done/` |
| `clone-work/<site>/` | Số liệu đo mỗi site clone: ref-dom, ref-styles, ref-css/, ref-assets, ref-shot-*, ref-states.md, tokens.md |
| `trang-*.html` | File clone thành phẩm (mở trong clone-view hoặc trực tiếp) |

## intro/

`slides.html` — deck giới thiệu tĩnh (phần giới thiệu) trước khi có bộ công cụ riêng.

## site/ — landing page troly.hieuspace.com

HTML/CSS/JS thuần (`index.html`, `privacy.html`, `tokens/base/style/
story.css`, `story.js`, `assets/` — video demo + poster). Deploy =
copy ra branch `gh-pages` (+ `CNAME`), GitHub Pages phục vụ.
`.hallmark/` giữ ảnh chụp review, không deploy.

Bố cục hiện tại: masthead (wordmark giữa, nav tách 2 cánh) → hero +
sơ đồ app (icon brand simple-icons inline SVG) → `#vong-quay`
storyband xanh đậm full-bleed (animation nhờ→làm→nhớ→tự chạy trong
`story.js`) → `#xem` switcher video → `#cho-cty` ctyband xanh nhạt:
5 tab màn hình giả render bằng HTML (fleet dashboard, máy nhân viên,
gói quy trình, người mới vào việc, người nghỉ việc) + 4 thẻ outcome +
một dòng "Cho bạn IT" + form card → formsubmit.co → `#hoi` FAQ +
bot SVG nhảy → `#tai` → footer căn giữa.

Gotcha deploy: Cloudflare cache CSS theo query string — mọi thay đổi
CSS phải bump `style.css?v=N` / `story.js?v=N` trong index.html, và
kiểm lại giá trị `?v` bằng grep sau khi sed (sed trong lệnh lỗi
syntax hoặc pattern không khớp sẽ âm thầm không chạy).

## plans/

Kế hoạch nhiều phase đã/thực thi — mỗi folder `YYMMDD-HHMM-<tên>/` có
`plan.md` + `phase-NN-*.md`. `INDEX.md` = bản người (bảng điều khiển
+ thứ tự đã chốt, tick `[ ]`/`[~]`/`[x]`/`[~O]`); `status.json` = bản
máy JSONL đồng bộ qua `tools/plan_status.py` (AGENTS.md mục 6 —
ritual đọc-sổ đầu session).

## Phân phối & vận hành (đã có)

- `tools/beacon.py` — báo danh 15' lên collector, kèm trigger
  update/apply-pack khi inbox có việc.
- `tools/collector.py` — collector một code cho 3 tier; endpoints
  /api/pair, /api/beacon, /api/license, /api/releases|packs, dashboard
  `collector-web/index.html`; `fleet-<org>.json` per-org.
- `worker/` — port collector.py → Cloudflare Workers+D1+R2, ĐANG LIVE
  tại `troly.hieuspace.com/fleet/` (tier vendor-hosted); secrets qua
  `wrangler secret` (backup `collector.json` gitignored); tài khoản
  admin 2 tầng master/cty-admin + orgs/audit trong D1 — tạo org qua
  dashboard không cần `wrangler secret put`.
- `tools/update.py` — kéo release ký ed25519 (pubkey trong `vendor-pubkey`,
  override `TROLY_VENDOR_PUBKEY` cho test), sha256 + verify + stage + rollback
  qua `tools/backup.py`; `scripts/make-license.py` cấp license.
- `tools/apply-pack.py` — áp pack cty: skills/bots/connections/workflows/
  rules/permissions + `devin_files` (whitelist mcp_config*.json —
  env-allowlist cố ý ngoài whitelist vì nó un-scrub env) +
  `mycourse_files` (chỉ máy mới); `trust.tier` giới hạn quyền của caller
  pack + `managed_only` cách ly skill user + `skill-origins.json`.
- `tools/content_guard.py` — bọc UNTRUSTED cho nội dung ngoài, sanitize,
  detect_injection, scrub_env; exec allowlist đọc `.devin/exec-allowlist.json`.
- `scripts/build-release.sh`, `sign-release.py`, `build-ext.sh`,
  `sync-fork.sh` (merge khác-biệt fork → pack), `ed25519.py` vendored.
- `packs/IMA/pack.json` v3 — pack đầu đời thật (IMA Travel DMC).
- `deploy/` — install.ps1/sh, DEPLOY.md, force-install.md, CHECKLIST.md,
  vendor-infra.md. `site/` — landing + privacy (Chrome Store).
- Docs: docs/fleet.md, docs/distribution.md, docs/SECURITY.md,
  docs/case-study-ima.md (skeleton), docs/troubleshooting-runbook.md,
  docs/sketches/ (storyboard thiết kế sản phẩm — HTML + .md).
- Test (`tests/`): test-fleet, test-worker, test-distribution,
  test-content-guard, test-packs, test-gates, test-bridges,
  test-walkthrough, test-agent-spawn.py
  (+ test-fakebrain.cs build cho CI Windows; fakebrain.py = não giả
  python cho vmgate.ps1 trên VM); consent stack:
  test-consent-flow, test-approval-bind, test-standing, test-advisor,
  test-task-source, test-org-rules, test-trust-tier, test-habit,
  test-fs-op, test-permissions-schema, test-skill-lint, test-moweb-loop,
  test-consent-chain, test-plan-status; trust-harness: test-checkpoint,
  test-task-grant; no-llm-macro: test-repeat-suggest.
