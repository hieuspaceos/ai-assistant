# Phase 04 — Egress allowlist trong `.sb` + verify wall sau spawn

## Lý do

`gen-sandbox.py` phát `(allow network-outbound)` không giới hạn
host — não trong sandbox vẫn `curl` tới bất kỳ máy chủ nào. Với
não chạy qua ACP (mọi network cần thiết đi qua bridge :7682 /
extension :7684), egress mở không cần thiết. Openworker bắt mọi
traffic qua local proxy chỉ mở host được tick
(`docs/macos-sandbox.md`: "localhost on the proxy's port, nothing
else").

Và `_sandbox_wrap` **fail-open**: thiếu `sandbox-exec` hoặc gen
profile lỗi → `return argv` chạy trần (comment đã ghi "spawn não
KHÔNG Seatbelt"). Openworker ngược lại: verify wall **từ trong**
sandbox trước khi session chạy, không đạt → refuse.

## Thay đổi

`tools/gen-sandbox.py`:

- Thay `(allow network-outbound)` bằng allowlist:
  `(allow network-outbound (remote tcp "localhost:7682")
  (remote tcp "localhost:7684"))` + deny phần còn lại mặc định
  (profile đã `(deny default)`).
- Cân nhắc thêm allow DNS (`remote tcp/udp *:53`) CHỈ nếu não
  cần resolve — não ACP không cần; để deny, ghi note nếu sau này
  não khai egress riêng thì mở rộng bằng key trong
  `.devin/sandbox-hosts.json` (machine-level, KHÔNG để pack/
  permissions.json tự thêm host — học `workspace_trust`: config
  machine-level tách khỏi project-level).
- Verify trên máy thật: sandbox-exec một lệnh test trong profile
  mới, `nc -z 127.0.0.1 7682` pass, `nc -z` host ngoài fail.

`tools/chat-bridge.py`:

- `Acp.__init__` sau spawn (macOS, khi sb có): gửi canary — não
  đọc `~/Library/Keychains` (path trong `_SENSITIVE_DIRS`) qua
  fs/read → phải bị deny. Đọc được → log + broadcast cảnh báo
  "lớp bảo vệ file đang tắt" + ghi consents row
  `result: "sandbox-wall-down"` — KHÔNG refuse chạy (audience
  không sửa được; nhưng phải ghi dấu rõ, khác im lặng hiện tại).
- `TROLY_NO_SANDBOX` giữ escape-hatch; khi env set → cũng ghi
  row `sandbox-bypassed-by-env`.

Windows: không đổi (user-account sandbox đã degrade bằng warn).

## Test

- `.devin/agent.sb` regen chứa chỉ 2 remote-allow localhost;
  `sandbox-exec -f` + `curl` host ngoài → bị chặn; call bridge
  :7682 từ trong → OK.
- `TROLY_NO_SANDBOX=1` spawn → consents có row bypass.
- Canary mock (fs/read trả lỗi đúng) → không row warning; trả
  nội dung được → row `sandbox-wall-down` + broadcast warn.
- Bridge restart không phá session não (hành vi cũ).
