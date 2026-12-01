#!/usr/bin/env bash
# build-win-portable.sh — đóng zip Windows portable: Python embeddable
# CHÍNH CHỦ python.org (pythonw.exe đã ký PSF → AV/SmartScreen tin sẵn)
# + deps vendor sẵn + payload y hệt release zip + seed workspace.
# Chạy được trên macOS — embeddable zip chỉ cần unzip, không cần chạy.
#
#   bash scripts/build-win-portable.sh <version>
#   → releases/<ver>/troly-<ver>-win-portable.zip
#
# Embeddable không có pip/venv → deps phải vendor lúc build vào
# Lib/site-packages; thiếu trên máy khách thì phát bản zip mới,
# không tự sửa bundle (xem ensure-deps.py nhánh bundle).
set -euo pipefail
cd "$(dirname "$0")/.."
VER="${1:?cần version — bash scripts/build-win-portable.sh 1.0.3}"

# --- pin cứng: interpreter đi vào mọi máy khách ---
PY_VER=3.12.7
PY_SHA256=0d57bb6cb078b74d23dbfe91f77d6780d45bed328911609f1f7ee2ba1606bf44
PY_ZIP="python-$PY_VER-embed-amd64.zip"
PY_URL="https://www.python.org/ftp/python/$PY_VER/$PY_ZIP"

OUT="releases/$VER"
mkdir -p "$OUT"
STAGE="$(mktemp -d ./.portable-stage.XXXXXX)"
trap 'rm -rf "$STAGE" "${WHEELS:-}" "${DL:-}"' EXIT
BUNDLE="$STAGE/troly"
DL="$(mktemp -d)"

# --- 1. tải + verify Python embeddable ---
echo "Tải $PY_ZIP …"
curl -fLsS -o "$DL/$PY_ZIP" "$PY_URL"
echo "$PY_SHA256  $DL/$PY_ZIP" | shasum -a256 -c - >/dev/null \
    || { echo "FAIL: sha256 embeddable zip không khớp pin" >&2; exit 1; }

# --- 2. stage python/ ---
mkdir -p "$BUNDLE/python"
unzip -q "$DL/$PY_ZIP" -d "$BUNDLE/python"
rm -rf "$DL"

# --- 3. sửa python3XX._pth: bật site-packages + `import site` ---
# (embeddable mặc định chỉ python3XX.zip + '.' và comment import site
# → Lib/site-packages không load → deps vendor vô dụng)
PY_MM="$(echo "$PY_VER" | cut -d. -f1,2 | tr -d .)"   # 3.12.7 → 312
PTH="$BUNDLE/python/python$PY_MM._pth"
[ -f "$PTH" ] || { echo "FAIL: thiếu $PTH (đổi PY_VER thì đổi cả khối này)" >&2; exit 1; }
printf 'python%s.zip\n.\nLib\\site-packages\nimport site\n' "$PY_MM" > "$PTH"

# --- 4. payload — cùng list + cùng lọc với build-release.sh, thêm
# workspace seed lọc y hệt build.sh/troly.spec (clone-work/.shots/
# .trash/bot.md/*.bak). Cố ý KHÔNG có brain.json — đó là data học viên,
# start.bat default devin khi file vắng.
for d in tools web extension templates collector-web docs deploy \
         .devin/skill-packs; do
    mkdir -p "$BUNDLE/$(dirname "$d")" 2>/dev/null || true
    cp -R "$d" "$BUNDLE/$d"
done
for f in AGENTS.md CLAUDE.md SETUP.md README.md requirements.txt \
         VERSION start.sh start.bat; do
    cp "$f" "$BUNDLE/$f"
done
cp -R workspace "$BUNDLE/workspace"
rm -rf "$BUNDLE/workspace/clone-work" "$BUNDLE/workspace/.shots" \
       "$BUNDLE/workspace/.trash"
rm -f "$BUNDLE/workspace/bot.md"
find "$BUNDLE" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$BUNDLE" -name '*.pyc' -delete -o -name '*.bak' -delete

# --- 5. vendor deps vào bundle: TẢI WHEEL WINDOWS đúng ABI rồi bung ---
# pip install --target lấy wheel của OS ĐANG CHẠY — build trên macOS sẽ
# kéo lxml .so darwin vào bundle → import docx chết trên Windows.
# Phải download đúng platform/abi của embeddable (derive từ PY_VER —
# đổi PY_VER thì wheel tự theo, không hardcode cp3XX lần hai).
# rồi unzip từng wheel — wheel là zip chứa sẵn package + dist-info.
PY_SHORT="$(echo "$PY_VER" | cut -d. -f1,2)"          # 3.12.7 → 3.12
mkdir -p "$BUNDLE/python/Lib/site-packages"
WHEELS="$(mktemp -d)"
python3 -m pip download --quiet --disable-pip-version-check \
    --platform win_amd64 --implementation cp \
    --python-version "$PY_SHORT" --abi "cp$PY_MM" \
    --only-binary=:all: \
    -d "$WHEELS" -r requirements.txt
for w in "$WHEELS"/*.whl; do
    unzip -q -o "$w" -d "$BUNDLE/python/Lib/site-packages"
done
rm -rf "$WHEELS"

# --- 6. zip + secret-scan (chung gate với build-release.sh) ---
ZIP="$OUT/troly-$VER-win-portable.zip"
rm -f "$ZIP"
(cd "$BUNDLE" && zip -qr "$OLDPWD/$ZIP" .)
python3 scripts/secret-scan.py "$ZIP"

echo "PORTABLE OK: $ZIP ($(du -h "$ZIP" | cut -f1))"
