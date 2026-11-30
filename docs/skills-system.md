# ai-assistant — Skills System

Skill = "cuốn sổ công thức": file `SKILL.md` viết sẵn quy trình cho một
việc lặp lại. Không có skill agent vẫn làm được — có skill thì kết quả
ổn định và nhanh hơn.

## Vị trí và vòng đời

```
.devin/skill-packs/vi/         21 skill tiếng Việt   (kho mẫu)
.devin/skill-packs/en/         21 skill English      (kho mẫu)
.devin/skill-packs/community/  skill cộng đồng đã curate (không theo ngôn ngữ)
.devin/skill-packs/recipes/<lang>.json + community.json   recipes sidebar
        │ onboarding (/api/setup) copy pack ngôn ngữ + merge community
        │ POST /api/skills-sync: nạp bổ sung community sau update release
        │   — cả hai CHỈ THÊM, không đè skill học viên tự tạo
        │        + ghi recipes vào manifest.json
        ▼
.devin/skills/<tên>/SKILL.md   ← skill ACTIVE, agent đọc thư mục này
```

- **Sửa skill → sửa ở `.devin/skills/` rồi đồng bộ sang pack vi** —
  `test-packs.py` bắt buộc hai bản giống nhau, quên đồng bộ = test đỏ.
  Bản en là dịch thuật, không cần giống chữ với vi.
- **Skill mới muốn phát cho học viên → copy vào CẢ HAI pack.** Skill chỉ
  nằm ở `.devin/skills/` sẽ KHÔNG có trong bản đóng gói `troly`
  (launcher chỉ bundle `skill-packs/`) — đã từng mất `/clone-trang`
  vì lỗi này. `tests/test-packs.py` kiểm tự động.
- Skill mới do agent tự viết khi học viên lặp một lời nhờ nhiều lần —
  đặt thẳng vào `.devin/skills/`, không cần đăng ký thêm.
- `/gom-skill` (`pack-skill` en) nén skill tự sinh gửi người quản kho →
  sau review vào `skill-packs/community/` → release sau phát lại cho mọi
  máy (vòng hai chiều của skill bank). Luật curate trong
  `skill-packs/community/README.md`.
- **Publish ra ngoài**: `tools/export-skills.sh` bung `skill-packs/` +
  README + LICENSE ra repo public `troly-skills` (một chiều, source of
  truth = repo này) để list lên registry Agent Skills (skills.sh) —
  `test-packs.py` kiểm `name`/`description` khớp spec AAIF.

## Provenance — skill từ đâu tới (`skill-origins.json`)

Mọi skill trong `.devin/skills/` có một `origin` — quyết định
`managed_only` có được tắt nó không và portal hiển thị nguồn gốc:

| origin | Nguồn |
|---|---|
| `pack:<org>` | Do config-pack của cty `<org>` cài qua `apply-pack` |
| `base` | Repo-shipped — skill nằm trong `skill-packs/` (resolve bằng membership, không cần stamp) |
| `bank` | Từ org skill bank (harvest/pull hai chiều) |
| `agent` | Agent tự viết (skill `tao-cong-cu` tự stamp khi ghi) |
| `user` | Fallback — skill có mặt nhưng không ai khai nguồn |

`.devin/skill-origins.json` = `{<tên>: {origin, ts}}` — chỉ `pack:`/
`bank`/`agent` cần ghi; `base` suy ra từ membership, `user` là fallback.

**`managed_only`** (field `trust.managed_only` trong pack — chỉ tier
`org-*` được bật): skill origin `user` bị **cách ly** sang
`.devin/skills-off/` (move, hoàn tác được — pack sau tắt flag thì trả
về). `/api/skills` vẫn liệt kê chúng với `disabled:true` + `reason`,
slash-menu hiện mờ không gọi được. `base`/`pack:<org>`/`bank`/`agent`
không bị đụng.

**Trust tier** trong manifest pack (`trust.tier`) = quyền của **caller
pack**, không phải độ tin của nội dung: `agent`/`user` chỉ được mang
skills — pack còn ghi rules/allowlist/brain/bots… → reject cả pack
(fail-closed, lint trước mọi ghi). `org-prepend`/`org-append` mới ghi
được bề mặt org (`rules.local.md` — prepend đặt trước phần local, append
đặt sau). Thiếu `trust` → mặc định `org-append` để pack cũ vẫn áp.

## SKILL.md contract

```yaml
---
name: ten-skill            # = tên folder, lệnh học viên gõ /ten-skill
description: >-            # một đoạn — agent dùng để quyết định invoke
  làm gì, khi nào dùng, giới hạn
triggers: [user, model]    # user = học viên gõ /ten; model = agent tự nhận
allowed-tools: [read, exec, write, webfetch, ask_user_question]
verify:                    # OPTIONAL — hợp đồng kiểm chứng sau khi chạy
  - dir: "."               #   check máy: dir tương đối workspace/ ("." = root)
    glob: "*.xlsx"         #   pattern count-glob (cho phép comma-list)
    sub: 1                 #   đếm đệ quy ** (optional)
    fresh_min: 30          #   chỉ tính file sửa trong N phút (optional)
    min_count: 1
  - hint: "Mở file kết quả — số dòng khớp việc vừa nhờ"   # checklist người tick
---
```

Khi học viên gõ `/<skill>` xong, portal fetch `GET /api/skill-verify` →
chạy các check máy qua `/api/count-glob` → chip xanh/đỏ + panel checklist
người tick (y hệt luồng workflow; đỏ → tự gửi prompt nhờ não sửa).
Chỉ khai check máy khi skill có convention ghi kết quả vào `workspace/`;
skill ghi cạnh file gốc (chỗ không xác định) dùng `hint` — tránh đỏ giả.

Phần thân = hướng dẫn theo phong cách "checklist + bẫy đã gặp":

- Viết **hành động cụ thể** (lệnh extension nào, lưu file nào), không
  viết nguyên tắc chung chung.
- Ghi rõ **bẫy thật đã xảy ra** và cách tránh — đây là phần giá trị
  nhất của skill (VD: "đo DOM tĩnh chỉ thấy panel accordion đang mở").
- Văn phong theo `AGENTS.md`: tiếng Việt, ELI10 khi nói với học viên,
  không "đơn giản/chỉ cần/dễ".

## Danh mục skill (pack vi ↔ en)

| vi | en | Việc |
|---|---|---|
| phong-van | interview | Phỏng vấn → công cụ cá nhân (skill + walkthrough + guide) |
| tao-cong-cu | make-tool | Gói việc lặp lại → skill /command + walkthrough.json + guide.md |
| huong-dan | guide | Chế độ gia sư dẫn dùng công cụ theo guide |
| mo-web | open-web | Lái trình duyệt thật qua extension |
| doc-zalo | read-zalo | Đọc/trả lời Zalo Web |
| doc-outlook | read-outlook | Đọc Outlook Web |
| cap-nhat-sheet | update-sheet | Đọc/ghi Google Sheets |
| dang-bai | publish-post | Đăng bài WordPress (nháp trước) |
| seo-meta | seo-meta | Sửa meta bài WP qua REST |
| lam-excel | work-excel | openpyxl: đọc/ghi/lọc .xlsx |
| lam-word | work-word | python-docx: điền template .docx |
| tom-tat-file | summarize-file | Tóm tắt nội dung file |
| loc-khach | split-customers | Tách danh sách khách theo tỉnh |
| gom-file | gather-files | Dọn Downloads/Desktop |
| nen-anh | compress-images | Nén + đổi kích thước ảnh |
| anh-web | web-images | Đổi tên + nén ảnh export Canva |
| xuat-canva | export-canva | Dẫn học viên export đúng từ Canva |
| zalo-oa | zalo-oa | Gửi tin Zalo OA qua API chính thức |
| gom-skill | pack-skill | Đóng gói skill tự sinh chia sẻ |
| clone-trang | clone-page | Clone trang mẫu → HTML của học viên |
| trang-moi | new-page | Thêm trang chi tiết vào site clone |

Pipeline clone (`data-cs-*` markers): xem `clone-pipeline.md`.

## Contract dữ liệu xuyên skill

- **Manifest**: `workspace/manifest.json` — `/phong-van`/`/tao-cong-cu`
  sinh bài, portal đọc hiển thị. Format: danh sách `{id, title, folder,
  has_slides, has_video, has_exercise, has_walkthrough, ...}` — tab
  portal hiện/ẩn theo cờ; `has_walkthrough` → nút "▶ Dùng ngay".
  Tool mới chỉ `has_walkthrough:true` (ba cờ media false — chuẩn
  guide + walkthrough, không slide/video/bài tập).
- **Walkthrough**: `tool-XX/walkthrough.json` — schema trong
  `templates/walkthrough.json` (16 kinds + cond/optional/then_probe/
  media); runner `web/app.js`, validator `tests/test-walkthrough.py`.
- **`data-cs-*` markers** — contract giữa `clone-trang` (sinh),
  `clone-view.html` (sửa), `trang-moi` (nhân bản): `data-cs`,
  `data-cs-type`, `data-cs-text/img/link/bg`, `data-cs-page`,
  `data-cs-template`, `data-cs-ref`. Bảng đầy đủ: `clone-pipeline.md`.
- **permissions.json** — mọi skill đụng folder ngoài `workspace/` phải
  kiểm tra trước (xem `SECURITY.md`).

## Bot bundle — đơn vị chia sẻ "cả trợ lý"

`gom-skill` (vi) / `pack-skill` (en) có mode gói bot: một bot trong
`workspace/bots.json` + các skill nó tham chiếu → `bot-<slug>.zip`:

```
bot-hang.zip
├── bot.json    # {name, avatar, role, skills[], needs[], recipes[],
│               #  instructions} — KHÔNG kèm id, triggers
├── README.txt  # 3 dòng: làm gì, cần nối gì, nhắc đọc instructions
└── skills/<tên>/   # thư mục skill đầy đủ
```

Nhập qua portal: menu chip trợ lý → "Nhập trợ lý từ file" →
`POST /api/bot-import` (preview instructions trước) →
`POST /api/bot-import-confirm` (ghi thật, KHÔNG tự activate).
Bot hay sau curate → thêm `skill-packs/roles/<id>.json` để phát cho mọi
máy như role template (xem `SECURITY.md` mục "Bot / skill nhập").
