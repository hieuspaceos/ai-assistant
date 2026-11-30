# Phase 03 — Update chain giữ nguyên + SETUP.md viết lại + hook vào build-release

## Lý do

Chuỗi update (manifest ed25519 → sha256 zip → whitelist path → stage
giữa hai lần boot) là tài sản sẵn có — portable zip phải đi qua đúng cổng
đó, không mở đường riêng. Docs thì đổi nhiều nhất: bỏ prerequisite
Python, đổi UX "tải exe" → "giải nén zip".

## `update.py` — xác minh, gần như không sửa

- Whitelist path hiện chỉ cho code dirs (`tools web extension templates
  docs .devin/skill-packs` + files lẻ) → **`python/` tự nhiên nằm ngoài**
  = update không bao giờ đè interpreter. Kiểm tra bằng test: stage zip có
  entry `python/x` → phải abort (đã có test zip-slip — thêm case).
- Update zip (`troly-<ver>.zip` từ `build-release.sh`) giữ format cũ —
  chỉ code. Portable zip là **bản install mới**, hai artifact song song:
  - `troly-<ver>.zip` → update qua manifest (máy đã cài)
  - `troly-<ver>-win-portable.zip` → link tải trên landing (máy mới)
- **Update chain trên portable — BẮT BUỘC vá 2 móc** (đã verify code,
  không còn là "xác nhận"):
  1. **Check**: hôm nay chỉ `launcher.py:437` (frozen) + `beacon.ps1`
     (fleet inbox) gọi `--check` — lane `start.bat` không auto-update
     gì cả. → `start.bat` gọi `python\python.exe tools\update.py
     "%~dp0." --check` nền SAU khi bridge lên (parity với thread của
     launcher:437-440). Fallback `py -3`/`python` hệ thống khi không
     có bundle (giữ lane source cũ tự update được).
  2. **Apply — lỗ hổng lớn đã phát hiện**: `apply_pending()` nằm trong
     `launcher.bootstrap()` và **early-return khi `DATA==SRC`** — mà
     portable chạy in-place nên stage tải về **không bao giờ được áp**,
     ngầm, không lỗi. → Cần bước apply độc lập: file mới
     `tools/apply-update.py` nâng phần copy stage→DATA + `backup-code-*`
     + prune 2-bản từ `apply_pending()` (launcher giữ bản gọi riêng cho
     frozen), `start.bat` gọi nó **TRƯỚC khi mở bridge** — đúng pattern
     "áp giữa hai lần boot" né file-lock Windows. `apply-update.py`
     chạy được với `DATA==SRC` (không check chặn đó) và phải nằm trong
     whitelist update để bản mới tự vá được chính nó.
  3. **Rollback**: `troly --rollback` không tồn tại trên portable →
     `apply-update.py --rollback` (hoặc script riêng) dựng lại từ
     `.devin/backup-code-*` y hệt `launcher.rollback()`.
  4. **beacon.ps1** gọi `update`/`apply-pack` bằng bare `python`
     (line ~234): trên portable resolve được nhờ PATH prepend kế thừa
     từ start.bat — ổn, nhưng nên resolve tường minh `python\python.exe`
     trước để khỏi phụ thuộc env cha (note nhỏ, không block).

## `SETUP.md` — viết lại mục Windows

Trước (giả định): cài Windows Terminal + Devin CLI + ttyd + **Python
(winget)** + tải `TroLyAI.exe`.

Sau:

1. Tải `troly-win-portable.zip` từ trang tải.
2. Chuột phải zip → **Extract All** → chọn `C:\TroLyAI` hoặc Desktop
   (ảnh chụp từng bước — audience không biết "giải nén" là gì).
   - Cảnh báo: không giải nén vào folder OneDrive sync nếu có thể.
3. Vào folder vừa giải nén → double-click `start.bat`.
4. **Mục mới "Nếu Windows hiện màn hình xanh"**: ảnh SmartScreen →
   bấm "More info" → "Run anyway" — giải thích đây là Windows hỏi kỹ
   file lạ, không phải virus. Mục này viết trước cả khi có report, vì
   học viên gặp là hoảng.
5. Bỏ mục "cài Python bằng winget" — không còn cần. `devin` CLI +
   ttyd prerequisites giữ nguyên.

Cập nhật tương ứng: landing page `site/` — nút "Tải về" hiện trỏ
generic `releases/latest` (index.html:49) nên chỉ cần: đổi copy/label
ghi rõ "Windows: giải nén zip → start.bat" + đảm bảo portable zip nằm
trong release assets; nếu muốn 2 nút song song (exe cũ) thì tách link.
`README.md` đoạn download buttons, `CHANGELOG.md` mục release.

## `build-release.sh` — thêm bước

Sau bước zip + secret-scan + ký hiện có, gọi:

```bash
bash scripts/build-win-portable.sh "$VER"
```

→ mỗi release tự sinh cả 2 artifact trong `releases/<ver>/`. Gate thứ
tự giữ nguyên (test → zip → scan → ký → portable). Manifest
`latest.json` giữ trỏ `troly-<ver>.zip` (update); landing trỏ
portable — hai khách khác nhau.

## Checklist done

- [x] Test: update zip chứa entry `python/anything` → abort (whitelist)
- [x] `tools/apply-update.py` tồn tại + nằm trong ALLOW_DIRS/whitelist
- [x] Test apply: giả `update-stage/` + `update-pending.json` trong root
  giải nén → chạy apply-update → code đổi, `backup-code-*` sinh ra,
  `python/` nguyên — chạy được dù DATA==SRC
- [x] `apply-update.py --rollback` dựng lại bản trước đúng như
  `launcher.rollback()`
- [x] start.bat gọi apply TRƯỚC mở bridge + `--check` nền SAU mở bridge
- [x] beacon.ps1 resolve `python\python.exe` tường minh (hoặc note giữ
  kế thừa PATH)
- [ ] Update-check chạy trên portable lane (trace trong log `.logs/`)
- [x] SETUP.md Windows: đọc lại bằng mắt người-không-biết-code — mỗi
  bước có ảnh, không bước nào giả định biết "giải nén"
- [x] Landing `site/`: nút Windows → portable zip, size hiển thị đúng
- [x] `build-release.sh <ver>` chạy trọn → `releases/<ver>/` có đủ
  `troly-<ver>.zip` + `manifest.json` + `troly-<ver>-win-portable.zip`
