# Phase 06 — Watchdog `.ps1` tự-tỉnh: `BeginGetContext` + `WaitOne`

## Lý do

`.py` dùng `threading.Timer(TURN_TIMEOUT, _turn_watchdog)` (:3725) —
lượt treo tự gỡ kể cả khi không còn request nào tới. `.ps1` nhịp
watchdog/expire nằm **trong** vòng `while` sau `$listener.GetContext()`
blocking (:2469-2478): chỉ tick khi có request. Portal poll ~1s nên
bình thường đủ dày — nhưng tab portal đóng/freeze/mất mạng LAN thì
không request nào tới → lượt kẹt treo vĩnh viễn, `PromptBusy` không
bao giờ clear. Comment :2475 đã thừa nhận "mỗi request là một nhịp".

## Thiết kế

Đổi blocking `GetContext` → `BeginGetContext` + `AsyncWaitHandle.
WaitOne(1000)`: loop tự tỉnh mỗi ~1s, tick watchdog/expire đều đặn
kể cả khi không request nào. Giữ **đơn luồng** — `$script:PromptBusy`,
`PermPending`, `TaskGrants`… vẫn chỉ main loop đụng, không race.

```powershell
while ($listener.IsListening) {
    $async = $listener.BeginGetContext($null, $null)
    if ($async.AsyncWaitHandle.WaitOne(1000)) {
        try { $ctx = $listener.EndGetContext($async) } catch { break }
    } else {
        $ctx = $null          # nhịp trống — chỉ tick
    }
    Drain-Queue
    # ... watchdog PromptBusy + expire PermPending/LocalPending giữ
    # nguyên — chúng đã chạy mỗi vòng, giờ vòng tự quay ...
    if ($null -eq $ctx) { continue }
    # ... dispatch request như cũ ...
}
```

Giải quyết luôn cùng mùi: expire `PermPending`/`LocalPending` (:2494-)
và "não rớt giữa chừng" (:2485) cũng chỉ tick theo request — loop tự
tỉnh vá cả ba.

## Thay đổi

### `tools/chat-bridge.ps1`

- Main loop :2468-2520+: `GetContext()` → `BeginGetContext` +
  `WaitOne($TickMs)` (`$TickMs = 1000`), nhịp trống `continue` sau
  khối watchdog/expire.
- Bọc toàn bộ nhánh dispatch request trong `if ($null -ne $ctx)`.
- Comment cập nhật: bỏ "mỗi request là một nhịp", ghi "loop tự tỉnh
  ~1s — portal poll chỉ làm UI nhanh, không còn là nhịp sống".

## Bẫy đã biết

- `WaitOne(1000)` + CPU: 1 wake/giây idle = negligible.
- `EndGetContext` phải gọi khi `WaitOne` trả true — bỏ `EndGetContext`
  khi timeout (request vẫn pending trong async op) → nếu `IsListening`
  vẫn true mà loop `continue`, `BeginGetContext` kế sẽ nhận context
  đó. KHÔNG được tạo `BeginGetContext` mới khi cái cũ chưa `End` —
  giữ biến `$async` xuyên vòng nếu cần. Kiểm kỹ semantics
  HttpListener: `BeginGetContext` treo phải `EndGetContext` trước khi
  begin cái khác → implement: giữ `$pendingAsync`; tick thì check
  `IsCompleted`/`WaitOne(0)` thay vì begin mới.
- Shutdown: `listener.Stop()` từ nơi khác — `WaitOne` hết hạn tự quay
  lại check `IsListening` → thoát sạch, không treo stop.
- Giữ nguyên `TimeoutManager` đã set :2462-2465.

## Test

- **Có nhà thật để chạy**: job `test-windows` của `build.yml`
  (windows-latest) đã build `fakebrain.exe` (tests/test-fakebrain.cs)
  + chạy `.ps1` — gắn test vào job đó (ph-04 đăng ký).
- pwsh-gated: spawn `.ps1` với fake-brain-sleep +
  `TROLY_TURN_TIMEOUT=2` (env override `$TurnTimeout` :241), gửi 1
  prompt rồi KHÔNG poll thêm — sau >TTL `/api/poll` (gọi 1 lần duy
  nhất lúc cuối) phải thấy event `err "kẹt"` — chứng minh watchdog
  chạy không cần request.
- Static (ph-04): `.ps1` chứa `BeginGetContext`/`WaitOne`; không còn
  `$listener.GetContext()` blocking trần trong main loop.
- tay trên Windows: prompt → đóng portal → chờ >TTL → mở portal lại
  phải thấy card lỗi + `PromptBusy` đã clear.
