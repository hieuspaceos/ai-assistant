# Phase 07 — Vệ sinh root + sửa count INDEX

## Lý do

Root repo lẫn leftover + metadata stale:

- `troly-ext.zip` (14KB, 20-11) — build cũ, **untracked** (đã
  gitignore); `dist/` + `releases/` là nơi artifact thật sống.
- `troly.spec` (2KB, 27-11) — PyInstaller spec, **untracked** (`.gitignore`
  `*.spec` :24) + `261130-0956-win-portable-python` đang bỏ đường exe
  PyInstaller → file chết đôi.
- `index.html` (root, tracked từ commit đầu 230e36c) — **dead-file**:
  `serve.py:116-117` và `serve.ps1:66` đều map `/` → `/web/index.html`
  trực tiếp (không ai serve nó), `troly.spec` datas không bundle,
  không code/docs nào tham chiếu. Chỗ duy nhất nhắc tới là deny-list
  `gen-sandbox.py:308` (literal deny-write — defensive, không phải
  usage). Giả thuyết duy nhất giữ nó: "fallback landing nếu học viên
  tự mở bằng static server khác (`python -m http.server`)" — không
  tài liệu nào ghi use-case đó → hỏi owner; nếu xoá: `git rm` +
  (tuỳ chọn) rút literal khỏi `gen-sandbox.py:308` — để yên cũng
  vô hại (deny trên path không tồn tại = no-op).
- `plans/INDEX.md` header "Còn 13 plan" — thực tế 10 mục chưa-xong
  (7 `[~]` + 2 `[~O]` + 1 `[ ]`) → stale.

`sketches/` tracked có chủ đích (storyboard) — giữ. Comment/docs
tiếng Việt — đúng audience, không đổi.

## Thay đổi

- **Hỏi owner trước** rồi `rm troly-ext.zip troly.spec` — hai file
  untracked, xoá là mất hẳn (AGENTS.md repo-root: không destructive
  khi chưa OK). Nếu owner muốn giữ → move vào `releases/_old/`.
- `git rm index.html` sau khi owner xác nhận không cần fallback
  static-server — tracked nên git giữ lịch sử, an toàn hơn hai file
  trên; quyết định rút literal khỏi `gen-sandbox.py:308` hay để no-op.
- `plans/INDEX.md`: sửa header "Cập nhật" + "Còn N plan" đúng số;
  ghi chú quy tắc count = số dòng `- [` không-`[x]` (tránh stale
  tái diễn — count = cơ chế người update tay).
- Không đụng `.gitignore` — `*.spec`/`*.zip` ignore đúng rồi; vấn đề
  là file cũ nằm lại trên disk, không phải rule.

## Test

- `git status` sạch sau khi xoá (hai file untracked — không diff).
- `tools/plan_status.py --check` vẫn OK — số trong header là prose,
  không vào luật so khớp.
