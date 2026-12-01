# Phase 04 — Parity test hành vi `.py ↔ .ps1`

## Lý do

`test-parity.py` hiện chỉ so **bề mặt tĩnh**: tập endpoint `/api/*`,
CSP suffixes, secrets endpoint-keys. `test-deny-parity.py` so deny-
list. Drift A1 (pick-order) lọt qua cả hai vì không có đường nào so
*hành vi*: nếu test parity loại này tồn tại, M1 phải được port ngay
từ audit-3 chứ không đợi audit-7 phát hiện.

pwsh **không có trên máy dev macOS** → behavioral test thật chỉ chạy
được trên CI Windows. Tin tốt: `.github/workflows/build.yml` đã có
job `test-windows` trên `windows-latest` — đang lint-parse `.ps1`,
build `test-fakebrain.cs` → `fakebrain.exe` và chạy
`tests/test-agent-spawn.ps1`. Harness của phase này gắn thẳng vào job
đó; job `test` (ubuntu) liệt kê test file từng dòng (`test-bridges`,
`test-parity`, `test-packs`, `test-worker`) → file test mới phải
đăng ký tường minh ở **cả hai job**. Thiết kế hai tầng:

## Thiết kế

**Tầng 1 — static parity checks** (mở rộng `test-parity.py`, chạy
mọi nền, regex/constants so hai file):

- `Pick-AllowOption` tồn tại trong `.ps1`; thứ tự trong helper:
  nhánh `once` đứng trước nhánh `allow*` đầu (parse body function).
- Không còn inline-pick ngoài helper: đếm `StartsWith("allow")` trong
  `.ps1` — chỉ được nằm trong `Pick-AllowOption` (và comment). Mọi
  call-site auto-duyệt phải qua helper (grep `Pick-AllowOption` ≥4).
- Constants parity: `GRANT_TTL` ↔ `$GrantTtl`, `CKPT_*` ↔ `$Ckpt*`
  (gồm cap mới ph-03), `PermTtl`, `TurnTimeout` default — parse số
  literal/env-default hai bên, so bằng nhau.
- Advisor: `.ps1` phải có warn-event rõ khi `brain.json.advisor` tồn
  tại HOẶC lane advisor thật (ph-05) — assert chuỗi warn/ Spawn call.
- Watchdog: `.ps1` có `BeginGetContext`/`WaitOne` (ph-06) thay vì
  blocking `GetContext` trần.

**Tầng 2 — pwsh-gated behavioral** (file mới
`tests/test-ps1-behavior.py`, skip + log khi `shutil.which("pwsh")`
là None — CI Windows chạy thật):

- Vector chung `tests/fixtures/pick-vectors.json`:
  `[{opts, no_fallback, expect}]` — case `[always,once]→once`,
  `[reject_once,always]→always`, `[reject*],no_fb→null`…
- Harness: `.py` chạy `cbm._pick_allow` qua fixture; `.ps1` nhỏ
  `pwsh -NoProfile` dot-source function extract từ file (regex tách
  khối `function Pick-AllowOption {...}` — không chạy cả monolith vì
  nó bind listener khi load) → so output từng vector.
- Cùng kỹ thuật extract-function cho `Get-GrantKey` ↔ `_grant_key`
  (key kind+exe+folder giống nhau — vector `tests/fixtures/
  grant-vectors.json`).

**Đăng ký** file test mới vào chỗ CI liệt kê suite
(`.github/workflows/*` hoặc docs — tìm điểm đăng ký hiện có).

## Thay đổi

- `tests/test-parity.py`: thêm section "behavior parity (static)".
- `tests/test-ps1-behavior.py` (mới).
- `tests/fixtures/pick-vectors.json`, `tests/fixtures/
  grant-vectors.json` (mới).
- `.github/workflows/build.yml`: đăng ký `test-ps1-behavior.py` vào
  job `test` (ubuntu — chạy tầng static + skip-log pwsh) và nếu
  harness pwsh viết dạng `.ps1` riêng thì gắn vào job `test-windows`
  (đã có sẵn `fakebrain.exe` build sẵn — tái dùng cho ph-06 luôn).

## Bẫy đã biết

- **Không dot-source cả `chat-bridge.ps1`** — file chạy listener
  khi load; extract đúng khối function bằng regex rồi dot-source
  scriptblock.
- Static check không so thân hàm từng ký tự — so **thứ tự nhánh** và
  **call-site**, kẻo brittle khi refactor format.
- Constants so giá trị **default**, env override không so (hai bên
  đều cho env đè).
- Skip message phải in rõ "pwsh absent — static-only" để không ai
  tưởng behavioral đã chạy.

## Test

- `python3 tests/test-parity.py` xanh trên code sau ph-01/03/05/06.
- `python3 tests/test-ps1-behavior.py`: trên mac (không pwsh) → SKIP
  in rõ; trên CI Windows → PASS.
- Tự kiểm: cố tình revert `Pick-AllowOption` ở 1 site → static check
  phải đỏ (negative test).
