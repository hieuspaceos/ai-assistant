# Distribution — phát hành + cập nhật + config-pack

Hai kênh đi XUỐNG máy nhân viên (đều pull, không push vào máy):

| Kênh | Mang gì | Tin cậy bằng |
|---|---|---|
| **Release** | code: tools/, web/, extension/, skill-packs, docs | chữ ký **ed25519** — private key offline phía vendor |
| **Pack** | khác biệt của cty: skills, bots, connections, workflows, rules.local.md, permissions_template, exec_allowlist | org scope của collector + lint phía máy — cố ý không ký (xem `decision-log.md`) |

"Một code base duy nhất — khác biệt giữa các cty nằm trong `packs/`" —
không fork repo.

## Chuỗi release

```
vendor: build-release.sh  → test suite + secret-scan + CHANGELOG
                          → zip → sign-release.py ký ed25519
                          → releases/<ver>/{zip, manifest.json}
   ↓ đẩy lên
origin: troly.hieuspace.com/releases/   (file tĩnh — mirror ở đâu cũng
                                         được, sig bảo vệ nội dung)
   ↓ collector config "upstream" kéo 6h/lần (mirror_loop)
collector: DATA/releases/{latest.json, <file>.zip}
   ↓ beacon 15' trả {"update": man} → update.py kéo
máy NV: verify sha256 → verify sig (vendor-pubkey) → backup → stage
        → apply lúc mở app sau → backup-code-* giữ → rollback khi hỏng
          · exe/frozen lane: launcher apply_pending() + `troly --rollback`
          · portable lane (DATA==SRC): start.bat gọi apply-update.py
            TRƯỚC khi mở bridge + `update.py --check` nền SAU;
            rollback = `python\python.exe tools\apply-update.py --rollback`
```

### Vì sao ed25519 chứ không HMAC

Khoá đối xứng phải nằm trên máy để verify → trích ra được → kẻ chiếm
một máy forge release cho cả org. Với ed25519: máy chỉ nhúng
`tools/vendor-pubkey` (public — lộ không sao); private key
`~/.troly-release-key` ở máy vendor, offline, không commit.

`sig = ed25519(bytes.fromhex(sha256(zip)))` — ký trên 32 byte của
hexdigest. `tools/ed25519.py` là reference impl public-domain thuần
Python, chậm (~1s) nhưng chỉ verify một manifest mỗi lần update.

### An toàn đường tải (update.py)

- **Không follow redirect** — redirect sang host lạ = abort (DNS/proxy
  bị chơi).
- zip url tuyệt đối phải cùng host manifest.
- sha256 khớp manifest rồi mới verify sig — một mắt xích gãy = abort,
  không đè gì.
- **Whitelist zip entry**: chỉ `tools/ web/ extension/ templates/
  collector-web/ .devin/skill-packs/` + file lõi (AGENTS.md, VERSION…);
  `..`, absolute, backslash → abort (zip-slip).
- Trước khi stage: `backup.py` chụp `workspace/` + state `.devin/`.

## Config-pack

`packs/<org>/pack.json` — vendor soạn (hoặc `sync-fork.sh` hút từ fork
cũ), admin đẩy qua `POST /api/packs`:

```json
{"org": "IMA", "pack_version": 3,
 "trust": {"tier": "org-append", "managed_only": false},
 "skills": {"<id>": {"SKILL.md": "…", …}},
 "bots": [{...}], "connections": [{...}],
 "workflows": {"<file>.json": {...}},
 "rules_local_md": "…", "rules_prepend_md": "…",
 "permissions_template": [{"path": "…", "access": "read-write"}],
 "exec_allowlist": ["ls *"]}
```

- **`trust.tier`** = quyền của caller pack, không phải độ tin nội dung:
  `org-prepend`/`org-append` ghi được bề mặt org (rules/allowlist/
  brain/bots/connections/permissions); `agent`/`user` chỉ được mang
  `skills` — pack còn viết gì khác → **reject cả pack**. Thiếu `trust`
  → mặc định `org-append` (pack cũ vẫn áp). `managed_only` chỉ org
  được bật → cách ly skill origin `user` sang `.devin/skills-off/`
  (reversible; flag tắt ở pack sau → trả về). Skill đã áp stamp vào
  `.devin/skill-origins.json` (`pack:<org>`/`bank`/`agent` → fallback
  `user`; `base` = membership `skill-packs/`).
- **`rules_prepend_md`** — compose TRƯỚC `rules_local_md` trong
  `.devin/rules.local.md` (luật cty đứng đầu file học viên/agent ghi).

Máy áp qua `apply-pack.py` (beacon gọi khi inbox có `pack`):

- skills → ghi đè `.devin/skills/<id>/` (pack là sự thật của cty; skill
  user tự tạo id khác thì giữ).
- bots/connections → **merge theo id**, không xoá cái user tự tạo;
  connections giữ `status`/probe hiện có.
- workflows → `workspace/workflows/`; rules → `.devin/rules.local.md`
  (AGENTS.md đọc, đứng trên lời dặn thường, dưới luật an toàn lõi).
- `permissions_template` + `exec_allowlist` → **chỉ máy chưa onboard**
  (chưa có learner_name) — pack không được đè consent máy đang chạy.
- Lint `exec_allowlist`: pattern chứa `|`, `;`, `>`, `sudo`, `rm `,
  `curl`… hoặc first-token là interpreter/exec-helper (`pwsh *`,
  `git *`, kể cả dạng glob `git*`/`g[i]t *`) → reject cả pack
  (allowlist độc = kênh chạy code tuỳ ý). `exec_allowed` ở
  `content_guard` cũng loại các pattern này lúc chạy — file sửa tay
  không auto-duyệt được.
- Lint thêm (audit-5): `connections[].open_url` bắt buộc `http(s)`;
  tên file trong skills/workflows/mycourse_files chặn drive-absolute
  Windows (`C:/x`, `C:x`); `permissions_template` chặn `%ENV%`,
  path nhạy cảm (`path_sensitive`) và `read-write` vào vùng code
  (`rw_grant_ok`). `devin_files` whitelist cứng `mcp_config(.local).json`.
- org trong pack ≠ org máy → abort. Tải pack org khác → collector 403.
  Pack fetch không follow redirect.

## Thao tác vendor

```bash
bash scripts/build-release.sh 1.0.3        # cổng đầy đủ → releases/1.0.3/
bash scripts/build-win-portable.sh 1.0.3   # zip portable Windows (Python
                                           # embeddable pin-sha256 + deps
                                           # vendor sẵn — chạy trên macOS;
                                           # CI job build-portable cũng
                                           # build + attach vào release)
# đẩy origin (file tĩnh)
scp releases/1.0.3/* vps:site/releases/
# hoặc đẩy thẳng vào collector của một cty — cần "release_key" trong
# collector.json của collector đó (KHÔNG phải admin_key của org —
# release_key là của vendor, admin org không được đẩy release):
curl -X POST -H "X-Admin-Key: <release_key>" --data-binary @troly-1.0.3.zip \
     http://collector:8790/api/releases/troly-1.0.3.zip
curl -X POST -H "X-Admin-Key: <release_key>" -H "Content-Type: application/json" \
     -d @manifest.json http://collector:8790/api/releases
# collector KHÔNG có release_key → upload tắt hẳn (401) — release chỉ
# lên qua mirror_loop từ upstream hoặc copy tay vào DATA/releases/
# trên hosted tier (worker): upload release chỉ master — dùng session
# Bearer của tài khoản master, không phải admin_key của org khách
```

Pack: `python3 scripts/sync-fork.sh` (interim, hút từ fork) hoặc viết tay
`packs/<org>/pack.json` → `POST /api/packs`.

## Test

`python3 tests/test-distribution.py` — dựng collector thật + máy giả:
pair→approve→key → upload zip+manifest → beacon báo update → update.py
stage → `apply_pending` → VERSION đổi → pack áp merge → mọi abort path
(sha sai, sig sai, zip-slip, whitelist, org khác, allowlist độc).
