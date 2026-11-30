#!/usr/bin/env bash
# export-skills.sh — bung .devin/skill-packs/ ra folder export để push
# lên repo public `troly-skills` (registry Agent Skills / skills.sh).
# Một chiều: source of truth = repo ai-assistant; repo export chỉ nhận
# bản copy lúc release. Chạy:  bash tools/export-skills.sh [đích]
set -euo pipefail
cd "$(dirname "$0")/.."
DST="${1:-../troly-skills}"

mkdir -p "$DST"
for pack in vi en community; do
    src=".devin/skill-packs/$pack"
    [ -d "$src" ] || continue
    rm -rf "$DST/$pack"
    cp -R "$src" "$DST/$pack"
done
find "$DST" -name '.DS_Store' -delete

# README + LICENSE đứng đầu — nội dung, không secret; git history của
# repo đích do người maintain commit (một chiều, không CI hai chiều).
cat > "$DST/README.md" <<'EOF'
# troly-skills — bộ skill tiếng Việt (+English) cho dân văn phòng

Skill pack của Trợ Lý AI (https://troly.hieuspace.com) — đọc Zalo,
xử lý Excel/Word, nén ảnh, đăng WordPress… Format `SKILL.md` chuẩn
Agent Skills — chạy được trên mọi agent hỗ trợ spec, không lock vào
Trợ Lý AI (một số skill ghi "cần extension Trợ Lý AI" là dùng thêm
cầu nối trình duyệt riêng).

- `vi/` — bộ tiếng Việt
- `en/` — bộ tiếng Anh
- `community/` — skill do học viên góp, đã qua review

Source of truth: github.com/hieuspaceos/ai-assistant — folder
`.devin/skill-packs/`; repo này chỉ nhận bản export mỗi release.
EOF
cat > "$DST/LICENSE" <<'EOF'
MIT License

Copyright (c) 2026 hieuspaceos

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
EOF
echo "Export xong → $DST (vi: $(ls "$DST/vi" 2>/dev/null | wc -l | tr -d ' '), en: $(ls "$DST/en" 2>/dev/null | wc -l | tr -d ' '), community: $(ls "$DST/community" 2>/dev/null | wc -l | tr -d ' '))"
