# Phase 01 — `Pick-AllowOption` cho `.ps1` + vá 4 chỗ drift + typed-yes hai bên

## Lý do

Audit-3 M1 chỉ vá `.py`: `_pick_allow` ưu tiên `allow_once` (chat-
bridge.py :967) để "một cú Đồng ý không thành quyền vĩnh viễn". `.ps1`
chưa từng port — 4 đường auto-duyệt lấy `allow*` đầu tiên:

| Lane | `.py` (đúng) | `.ps1` (drift) |
|---|---|---|
| standing rule | `_pick_allow` :1901 | first `allow*` :1216 |
| task grant 15' | `_pick_allow` :1931 | first `allow*` :1245 |
| exec-allowlist | `_pick_allow` :1960 | first `allow*` :1300 |
| `__task_grant__` bấm nút | `_pick_allow` + kind-guard :3975-3979 | first `allow*` :3470 |

Não (ACP client) xếp `allow_always` trước `allow_once` trong `opts` là
hợp lệ — khi đó Windows auto-duyệt trả `optionId` của `allow_always` →
theo spec não được phép ngừng hỏi `request_permission` cho phần còn
session → standing rule cho **một** lệnh biến thành bypass consent cho
mọi action sau, kể cả ngoài phạm vi rule.

Thêm latent bug chung (không phải drift): typed-yes — `.ps1` :2744 và
`.py` :3610 cùng pick `allow*` đầu. Học viên gõ "đồng ý" cũng có thể
leo thành always. Phase này vá luôn — tinh thần M1.

## Thiết kế

Hai chế độ pick thật sự tồn tại trong code:

- **Có fallback** (standing/grant/exec-allowlist): once → allow* →
  `opts[0]` — giữ hành vi `.py` `_pick_allow`.
- **Không fallback** (typed-yes, `__task_grant__`): chỉ nhận `allow*`
  — `opts[0]` có thể là nút TỪ CHỐI, pick nhầm = auto-reject hoặc
  grant "ma" (comment `.py` :3607, :3970-3973).

→ Một helper duy nhất, tham số fallback:

```powershell
function Pick-AllowOption($opts, [switch]$NoFallback) {
    # parity _pick_allow: lọc allow* TRƯỚC rồi mới tìm "once" — tìm
    # "once" toàn cục là pick nhầm reject_once (bẫy đã ghi ở .py:973)
    $allows = @($opts | Where-Object {
        "$($_.kind)".ToLower().StartsWith("allow") })
    $once = $allows | Where-Object {
        "$($_.kind)".ToLower() -match "once" } | Select-Object -First 1
    if ($once) { return [string]$once.optionId }
    if ($allows.Count) { return [string]$allows[0].optionId }
    if (-not $NoFallback -and $opts.Count) { return [string]$opts[0].optionId }
    return $null
}
```

`.py` mở rộng signature (không đổi call-site cũ):

```python
def _pick_allow(opts, fallback=True):
    allows = [o for o in opts if kind(o).startswith("allow")]
    pick = (next((o for o in allows if "once" in kind(o)), None)
            or (allows or [None])[0])
    if pick is not None:
        return pick.get("optionId")
    return ((opts or [{}])[0].get("optionId") if fallback else None)
```

## Thay đổi

### `tools/chat-bridge.ps1`

- Thêm `Pick-AllowOption` (khối helpers gần `Get-PermBind`/`Get-GrantKey`).
- :1216 standing → `$spick = Pick-AllowOption $opts` (fallback giữ —
  `.py` có fallback `opts[0]`).
- :1245 grant → `$gpick = Pick-AllowOption $opts`.
- :1300 exec-allowlist → `$pick = Pick-AllowOption $opts`.
- :3470 `__task_grant__` → `$pick = Pick-AllowOption $rec.opts -NoFallback`
  — `-NoFallback` tương đương `.py` `_pick_allow` + guard
  `kind_pick.startswith("allow")` (:3976-3979): không allow* → không
  ghi grant, `$sendOid` rơi về opts[0]/null đúng nhánh "từ chối lượt
  này" hiện có.
- :2744 typed-yes → `$pick = Pick-AllowOption $rec.opts -NoFallback`.

### `tools/chat-bridge.py`

- `_pick_allow(opts)` → `_pick_allow(opts, fallback=True)`; typed-yes
  :3610-3614 đổi sang `_pick_allow(rec.get("opts") or [], fallback=False)`
  — vá latent bug, giữ nguyên "không fallback".

## Bẫy đã biết

- **Lọc `allow*` TRƯỚC, tìm `once` SAU** — đảo thứ tự là pick nhầm
  `reject_once` (bẫy đã ghi trong docstring `.py` :972-974). Giữ nguyên
  comment bẫy này trong cả hai file.
- `kind` so `startswith("allow")` + `"once" in kind` — khớp `.py`,
  không dùng equality (kind tương lai `allow_once_15m` vẫn đúng).
- `__task_grant__` KHÔNG được đổi semantics "chỉ ghi khi có allow*
  thật" — `-NoFallback` giữ đúng guard.
- Audit log `allow:<optionId>` giữ nguyên format — chỉ giá trị đổi
  (once thay always), không phá parser `.logs`.
- **Không đụng card `.perm` render trong `chat.html`** — phase này
  chỉ sửa pick phía bridge (quy tắc 3 INDEX: card `.perm` chạy tuần tự).

## Test

- `test-bridges.py` mục 56 mở rộng (importlib `cbm._pick_allow`):
  - `opts=[always, once]` → once (đã có, giữ)
  - `opts=[reject_once, always]` → always (đã có, giữ)
  - `opts=[always, once], fallback=False` → once
  - `opts=[reject_once, reject_always], fallback=False` → `None`
  - `opts=[reject]` (không allow*, fallback mặc định) → `opts[0]`
- Static parity (thêm vào `test-parity.py`): `.ps1` chứa
  `function Pick-AllowOption`; 4 site drift không còn pattern
  `StartsWith("allow")...break` inline (grep đếm); `kind -match "once"`
  đứng TRƯỚC nhánh `allow*` đầu trong helper.
- pwsh-gated (nếu `pwsh` tồn tại — CI Windows): extract `Pick-AllowOption`
  + bộ vector chung `tests/fixtures/pick-vectors.json`, chạy `.ps1`
  qua `pwsh -NoProfile -Command` so output với `.py`. Không có pwsh →
  skip có log, không fail.
