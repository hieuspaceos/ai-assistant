# Phase 05 — `permissions.json`: forward-compat + special-paths + deny-entry

## Lý do

`workspace/permissions.json` là *file của khách* — nó sẽ sống qua
nhiều version app. Codex vấp đúng bug này ở 0.112.0: token mới
từ config mới làm runtime cũ crash. Ba nâng cấp từ
`codex-rs/protocol/src/permissions.rs`:

1. **`Unknown`-token forward-compat** — field/access-type lạ phải
   *representable*: runtime cũ warn-and-ignore, không fail load.
2. **Special-paths** — path trừu tượng user hiểu hơn literal:
   `project-roots`, `tmp`, `home`, `workspace` resolve ở executor
   (`FileSystemSpecialPath`).
3. **Deny-entry** — `access: read|read-write|deny`: đọc rộng một
   folder nhưng deny riêng `.git`, `.env`, `brain.json` — thay vì
   hardcode deny trong `.sb`.

## Thay đổi

- `tools/path_guard.py`: parser giữ nguyên entry lạ vào danh sách
  `unknown` (log warn một lần, không die); resolve `special-paths`
  trước khi so path; `deny` entry thắng mọi allow.
- `workspace/permissions.json` schema docs: ghi version-field,
  ví dụ special-path + deny-entry.
- `tools/gen-sandbox.py`: đọc deny-entry từ permissions.json thay
  vì chỉ hardcode — giữ hardcode tối thiểu `.env`/`brain.json`/
  `.git` làm đáy.
- **Enforcement tầng bridge (audit 27-11 v4):** `gen-sandbox` là
  macOS Seatbelt — Windows không có enforcement tầng kernel.
  Deny-entry phải enforce cả trong `path_guard`/`perm_allows_*`
  (điểm bridge kiểm path của mọi file-op) — nếu không "deny"
  chỉ hiệu lực trên Mac, Windows agent vẫn đọc/ghi được path
  bị deny qua tool bridge. Check deny trước check allow.

## Test

- permissions.json chứa `{"access": "teleport"}` → app vẫn chạy,
  log warn, entry bị ignore.
- `{"path": "home", "access": "read"}` + deny `.env` → đọc được
  `~/foo` nhưng không đọc được `~/.env`.
- Round-trip: file cũ (schema hiện tại) load nguyên vẹn.

## Kết quả (xong — commit 36064d3)

- `path_guard.py`: `resolve_special_path` (token + prefix),
  `load_perm_entries` trả `(entries, unknown)` — access/field lạ
  warn-một-lần không crash; `perm_denied` so MỘT chiều (grant folder
  cha vẫn được, deny carve ở enforcement).
- `gen-sandbox.py`: deny entry → `(deny file-read* file-write*
  (subpath ...))`; đáy: `.env*` regex deny r+w, `brain.json`
  deny-read, `.git` deny r+w.
- Bridge py+ps1: deny check trong POST /api/permissions (request-time
  + re-check lúc apply — Windows không có Seatbelt nên đây là lớp
  duy nhất), check-path ẩn denied path, GET trả key `unknown`.
- `workspace/permissions.json`: `version: 1` + description ghi
  schema deny/special-path/forward-compat.
- Test: `tests/test-permissions-schema.py` PASS (30 check).
