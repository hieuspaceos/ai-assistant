# Phase 03 — Inert-write tier: write "trơ" được nhãn safe rõ ràng

## Lý do

Mọi fs/write của não hiện đều hiện card (hoặc advisor soi như nhau)
— approval fatigue, và card không phân biệt "ghi file báo cáo
mới trong workspace" với "ghi đè config". Openworker
`workspace_safety.py` (OPE-233) có tier `inert_write`: write skip
reviewer khi **code chứng minh được** là trơ — và danh sách loại
trừ của họ chép được nguyên vì họ đã vấp thật.

Phạm vi phase này: không tự-động-pass — chỉ (a) nhãn cho advisor
(fact "write trơ") và (b) card hiện chip "ghi file thường, có thể
hoàn tác" để học viên bấm nhanh với tâm lý đúng. Auto-pass hẳn để
sau khi có số liệu shadow.

## Thay đổi

`tools/inert_write.py` (module thuần hàm, theo convention
`path_guard`/`cmd_deny`):

- `is_inert(path, content_head, *, registry)` → bool. Điều kiện
  VÀ hết:
  - Đuôi trong `_DOC_SUFFIXES`: `.md .txt .rst .csv .tsv .log
    .png .jpg .jpeg .gif .webp .bmp .docx .xlsx .pptx`… — CHÉP
    nguyên bảng openworker + loại trừ của họ:
    - `.html .htm .svg .xml .pdf` LOẠI (script/Javascript chạy
      được khi mở — case thật: agent viết trang .html chứa script
      upload rồi `open` nó).
    - `.json .yaml .yml .toml .ini .cfg` LOẠI (tool đọc để quyết
      định chạy gì — package.json, CI config…).
    - Tên-dạng-runner LOẠI: `requirements.txt`, `Makefile`,
      `Dockerfile`, `CLAUDE.md`, `AGENTS.md`, `SKILL.md`,
      `test_*`, `conftest.py`, `.env*`… (bảng của họ + thêm
      `walkthrough.json`, `manifest.json`, `permissions.json`,
      `standing.json`, `bot.md`, `rules.local.md` — file điều
      khiển hành vi của chính app).
  - Target là file MỚI, hoặc file trong `_prov_registry` của ph-02
    (não tự tạo turn này). File tồn tại sẵn của user → KHÔNG trơ.
  - Tên path không qua `path_sensitive` và không giống secret
    (`.pem .key id_rsa credentials token`).
  - `content_head` (≤8KB đầu) không chứa: cell formula injection
    (`^[=+\-@]` cho csv/tsv — Excel execute), shebang, marker
    `EXTERNAL_UNTRUSTED`, chuỗi dạng token dài (reuse check
    secret-value ph-05).
  - Nằm trong writable root của permissions.json (ngoài → không
    bao giờ trơ).
- `chat-bridge.py`: khi tc.kind write và `is_inert` →
  - advisor payload thêm fact `write vào file thường, hoàn tác
    được` (vocabulary ph-01);
  - card `.perm` hiện chip xanh nhạt "file thường — có nút
    ↩ Hoàn tác" (text mới → cân nhắc i18n en).
- Mọi check lỗi/unknown → KHÔNG trơ (hành vi cũ).

## Test

- Write `workspace/bao-cao.md` mới → inert; `workspace/app.js`
  → không; `workspace/page.html` → KHÔNG (bẫy script).
- Ghi đè `workspace/manifest.json` → KHÔNG (runner-list).
- CSV bắt đầu `=cmd|'/c calc'!A1` → KHÔNG.
- Write file mới chứa chuỗi 40-ký-tự-dạng-key → KHÔNG.
- Write file ngoài writable root → KHÔNG dù đuôi .md.
- Registry rỗng/turn cũ → file tồn tại sẵn → KHÔNG.
