# Phase 01 — Port AgentSpawn sang ctypes trong chat-bridge.py

## Lý do

`chat-bridge.ps1` KHÔNG phải parity thuần: nó chứa class C#
`AgentSpawn` nhúng (:671-862) — spawn não dưới user hạn chế
`troly-agent` (CreateProcessWithLogonW + anonymous pipes + Job
Object). Đây là sandbox Windows thật do audit-v8/S4 chốt
(decision-log:582). Bản `.py` không có đường này — spawn não thẳng
dưới user đang login.

→ Đổi start.bat sang `.py` TRƯỚC khi port = âm thầm bỏ sandbox.
Phase này phải xong + GATE trước khi ph-02 đụng start.bat.

Owner đã chọn hướng **A: port ctypes** (01-12) — không ship exe
prebuilt (đánh mất lý do portable né AV), không bỏ sandbox.

## Thay đổi — `tools/chat-bridge.py`

Port nguyên semantic của `[TroLy.AgentSpawn]` + `Start-BrainSandboxed`
+ `Get-AgentCred` (ps1 :655-1030) thành **`tools/agent_spawn.py`**
(module riêng, import lazy trong nhánh `sys.platform == "win32"` của
chat-bridge.py — tách ra để `tests/test-agent-spawn.py` ở ph-04
import trực tiếp):

1. **`Get-AgentCred`**: đọc `.devin/agent-user.cred` — file là
   `ConvertFrom-SecureString` output (setup-agent-user.ps1:75) =
   **DPAPI CurrentUser blob dạng hex text**. Giải: `bytes.fromhex(
   content)` → `ctypes` `crypt32.CryptUnprotectData` (DATA_BLOB
   in/out, không entropy) → decode **UTF-16LE** ra password.
   Không đổi format cred (setup-agent-user.ps1 giữ nguyên).
   Fail/không có file → `None` → đường spawn thường.
2. **`AgentSpawn.Start`** — ctypes:
   - `CreatePipe` ×2 → `DuplicateHandle` (DUPLICATE_SAME_ACCESS) cho
     đầu phía child inherit được; stderr dup từ `CreateFileW("NUL",
     GENERIC_WRITE, share=3, OPEN_EXISTING)` — mirror DEVNULL của .py.
   - `STARTUPINFO` STARTF_USESTDHANDLES + 3 handle con.
   - `CreateProcessWithLogonW(user, ".", pw, LOGON_WITH_PROFILE=1,
     None, cmdline, CREATE_UNICODE_ENVIRONMENT|CREATE_NO_WINDOW,
     envBlock, workdir, si, pi)`.
   - `CreateJobObjectW` + `SetInformationJobObject(
     JobObjectExtendedLimitInformation=9, KILL_ON_JOB_CLOSE=0x2000)`
     + `AssignProcessToJobObject` — bridge chết thì kernel giết cây.
   - Đóng đúng handle hai phía (mirror thứ tự đóng trong C#).
3. **envBlock** — allowlist Y HỆT ps1 `Start-BrainSandboxed` (:975-988):
   SystemRoot, windir, SystemDrive, ComSpec, PATHEXT, PATH của bridge;
   TEMP=TMP=`C:\Windows\Temp`; USERPROFILE/HOMEDRIVE/HOMEPATH/
   APPDATA/LOCALAPPDATA/USERNAME/USERDOMAIN/COMPUTERNAME của
   `troly-agent`; **`NPM_CONFIG_CACHE=$home2\.npm-cache`** (chống npx
   ghi vào cache chủ = thoát sandbox); `BRIDGE_TOKEN`. Join `\0` +
   `\0` cuối, unicode.
4. **Resolve cmd → full path** trước khi spawn (`shutil.which`) —
   ps1 comment :970-973: PATH-search của child fail khi troly-agent
   không enumerate được dir chứa binary (deny-read chỉ traverse).
5. **`IsAlive`** = `GetExitCodeProcess == STILL_ACTIVE(259)`;
   **`Kill`** = `TerminateJobObject` (không cần quyền trên process
   user khác vì bridge own job) → fallback `TerminateProcess`.
6. **Điểm tích hợp**: chỗ spawn não hiện tại của `.py` (Popen qua
   `_sandbox_wrap` :1687). Trên win32: có cred → đường AgentSpawn
   (wrap handle thành file object qua `msvcrt.open_osfhandle` +
   `os.fdopen`, stdin 'wb', stdout 'rb'); lỗi → Push-event warn
   `"không sandbox được não (<err>) — trợ lý đang chạy quyền đầy
   đủ"` rồi Popen thường — mirror :995-997. Không cred → Popen
   thường như hiện nay.
7. stderr đường sandbox → NUL (khoảng trống đã-biết giữ nguyên, ghi
   chú như ps1 :1072).

## Chống hồi quy

- Đường macOS (`sandbox-exec`) + Linux không đổi; code win32-only
  nằm sau guard `sys.platform`.
- Non-admin không `TerminateProcess` được process user khác — KHÔNG
  bỏ đường Job Object thành kill-đơn.
- `test-agent-spawn.ps1` hiện trích C# từ `chat-bridge.ps1` — file
  đó sống tới ph-03; test rewrite nằm ở ph-04.
- Không tự ý đổi cred format sang plaintext — DPAPI+ACL là thiết kế
  (decision-log:596).

## Test

- **GATE PASS 01-12 (VM win11-test, QEMU):** `vmgate.ps1` chạy
  chat-bridge.py cwd riêng `C:\Windows\Temp\tb` + `brain.json`
  → fakebrain (python.exe đổi tên, vì `python` nằm trong cmd_deny)
  spawn dưới `troly-agent` qua ctypes → **`pong:troly-agent`**;
  kill bridge → không process mồ côi (Job Object).
  Bug sửa trong quá trình verify: ctypes cần `restype`/`argtypes`
  (handle 64-bit truncate → WinError 6); workdir child cần
  troly-agent RX (WinError 267); stderr đi pipe thật (không còn
  NUL như bản C#).
- **GATE (VM Win11, bắt buộc trước ph-02):**
  - `setup-agent-user.ps1` đã chạy → `.devin/agent-user.cred` tồn tại.
  - Spawn `fakebrain.exe` (fixture S4) qua đường ctypes mới →
    `pong:troly-agent` chứng minh chạy dưới user hạn chế.
  - whoami/đọc-ghi: đọc file deny-read bị chặn, ghi `tools\` bị chặn,
    ghi `workspace\` được (ACL do setup cấp) — mức test 3-4 của
    test-agent-spawn.ps1.
  - Kill: đóng bridge → cây não chết sạch (KHÔNG process mồ côi).
- Không có cred → spawn thường + warn event hiện portal.
- `python -c "import agent_spawn"` không lỗi trên macOS (guard
  platform — import lazy trong nhánh win32).
