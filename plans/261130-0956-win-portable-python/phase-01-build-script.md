# Phase 01 — `scripts/build-win-portable.sh`: stage Python embeddable + vendor deps + zip

## Lý do

Artifact Windows mới = release zip hiện có + folder `python/` embeddable
chính chủ + deps cài sẵn. Script chạy được trên macOS (embeddable zip là
file Windows nhưng chỉ cần unzip — không cần chạy), nên vẫn build trên máy
dev hiện tại, không cần Windows box riêng.

## File mới: `scripts/build-win-portable.sh`

```bash
bash scripts/build-win-portable.sh <version>
# → releases/<ver>/troly-<ver>-win-portable.zip
```

### Bước 1 — tải Python embeddable (pin cứng)

```bash
PY_VER=3.12.7                      # pin, khai ở đầu script
PY_SHA256=<sha256 của file>        # pin — lấy từ trang release python.org
curl -fLO "https://www.python.org/ftp/python/$PY_VER/python-$PY_VER-embed-amd64.zip"
echo "$PY_SHA256  python-$PY_VER-embed-amd64.zip" | shasum -a256 -c -
```

Pin cả version lẫn hash — đây là dependency đi vào mọi máy khách.

### Bước 2 — stage

```
stage/
└── troly/
    ├── python/          ← giải nén embeddable zip vào đây
    │   ├── python.exe
    │   ├── pythonw.exe
    │   ├── python312._pth     ← SỬA (bước 3)
    │   └── Lib/site-packages/ ← deps vendor (bước 4)
    ├── tools/  web/  extension/  templates/  collector-web/  docs/
    ├── .devin/skill-packs/
    ├── AGENTS.md CLAUDE.md SETUP.md README.md requirements.txt
    ├── VERSION start.sh start.bat
    └── workspace/             ← seed giống build.sh (lọc clone-work,
                                 .shots, .trash, *.bak, bot.md)
```

Payload copy **cùng list + cùng lọc với `build.sh`/`troly.spec`** —
giữ 3 đường đồng nhất (comment trong build.sh đã nhấn điều này).
Cố ý KHÔNG có `brain.json`: nó là data của học viên (onboarding ghi),
không phải code — `troly.spec` seed nó vì exe lane bootstrap 1 lần,
còn portable in-place thì `start.bat` đã default `devin` khi file vắng.
Cũng khớp whitelist update (`ALLOW_FILES` không chứa brain.json —
update không bao giờ đè não đã chọn).

### Bước 3 — sửa `python312._pth`

Embeddable mặc định: chỉ `python312.zip` + `.`, **`import site` bị
comment** → site-packages không load. Sửa thành:

```
python312.zip
.
Lib\site-packages
import site
```

### Bước 4 — vendor deps (build chạy trên macOS)

```bash
# cần pip của python hệ thống máy build — target thẳng vào bundle
python3 -m pip install --no-compile --target stage/troly/python/Lib/site-packages \
    -r requirements.txt
```

- `--no-compile`: bỏ `__pycache__`/`*.pyc` biên dịch cho macOS — Windows
  tự sinh lại khi chạy.
- `openpyxl`, `python-docx` là pure-python → target macOS cài cho Windows
  được. **Nếu sau này thêm dep có binary wheel** (numpy…) thì phải
  `pip download --platform win_amd64 --only-binary=:all:` — note sẵn
  trong script.

### Bước 5 — zip + secret-scan

Zip `stage/troly/` → `troly-<ver>-win-portable.zip`, rồi **tái dùng y
nguyên khối secret-scan trong `build-release.sh`** (tách nó ra
`scripts/secret-scan.py` để cả hai script gọi — tránh fork logic).

## Checklist done

- [ ] Script chạy sạch trên macOS → zip ~40-60MB
- [ ] Trong zip: `python/pythonw.exe` là binary của python.org (verify
  bằng sha256 embeddable gốc), `Lib/site-packages/openpyxl` tồn tại
- [ ] Secret-scan pass, không file nào ngoài whitelist payload
- [ ] `start.bat` trong zip là bản đã patch (phase 02) hoặc bản gốc —
  script lấy từ repo nên tự theo state repo
