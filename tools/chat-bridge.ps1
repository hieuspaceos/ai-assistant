# chat-bridge.ps1 — cầu nối giữa chat UI trong portal và "não" AI qua ACP.
#
# Chạy một agent CLI nói chuẩn ACP (JSON-RPC qua stdin/stdout) như process
# con — mặc định `devin acp`, đổi được sang não khác qua brain.json ở gốc
# project hoặc POST /api/brain. Nhận prompt từ browser qua HTTP,
# đẩy các event (text stream, tool call, xin phép) về browser bằng polling.
# Bản PowerShell này y hệt tools/chat-bridge.py (dùng cho macOS/Linux).
#
# Endpoints (mặc định port 7682, chỉ localhost):
#   GET  /api/poll?since=N -> {"events": [...], "next": M}
#   POST /api/prompt       -> {"text": "..."} gửi lời nhắn
#   POST /api/respond      -> {"id": N, "optionId": "..."} trả lời xin phép
#   GET  /api/health       -> {"ok": true, "brain": ..., "version": ...}
#   GET  /api/brain        -> não hiện tại + danh sách preset (kèm đã cài chưa)
#   POST /api/brain        -> {"id": <preset>} hoặc {"cmd","args"} đổi não

param(
    [int]$Port = 7682,
    [string]$WorkDir = (Split-Path -Parent $PSScriptRoot),
    [string]$Devin = "devin"
)

$ErrorActionPreference = "Stop"

# Chỉ trang local (host loopback, mọi port — portal có thể chạy port khác
# khi 8080 bận) được gọi API từ browser; request không có Origin
# (Invoke-RestMethod từ agent) vẫn cho qua — trang web lạ bị chặn 403.
function Test-LocalOrigin($origin) {
    if ([string]::IsNullOrEmpty($origin)) { return $false }
    try { $h = ([uri]$origin).Host } catch { return $false }
    return $h -eq "localhost" -or $h -eq "127.0.0.1" -or $h -eq "::1" -or $h.EndsWith(".localhost")
}

# ---------- não AI qua ACP ----------
$BrainFp = Join-Path $WorkDir "brain.json"

# "Chìa khoá nhà" dùng chung cho mọi bridge — start.bat sinh trước; đây
# chỉ là fallback (ghi atomic bằng .NET để không race với bridge khác)
$TokenFp = Join-Path $WorkDir ".devin\bridge.token"
# GetBytes static chỉ có từ .NET 7+ (pwsh 7); PowerShell 5.1 mặc định
# Windows dùng .NET Framework → phải qua instance Create().GetBytes().
function Get-CsHex([int]$n) {
    $r = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $b = New-Object byte[] $n; $r.GetBytes($b)
        return ([BitConverter]::ToString($b)).Replace('-', '').ToLower()
    } finally { $r.Dispose() }
}
function Get-BridgeToken {
    if (Test-Path $TokenFp) {
        $t = (Get-Content $TokenFp -Raw -Encoding UTF8).Trim()
        if ($t) { return $t }
    }
    # CSPRNG — Get-Random là System.Random (seed ~32bit, đoán được theo
    # thời điểm process); đây là chìa khoá cho mọi API đặc quyền
    $t = Get-CsHex 24
    New-Item -ItemType Directory -Force -Path (Split-Path $TokenFp) | Out-Null
    try {
        $fs = [IO.File]::Open($TokenFp, [IO.FileMode]::CreateNew)
        $b = [Text.Encoding]::UTF8.GetBytes($t)
        $fs.Write($b, 0, $b.Length); $fs.Close()
        return $t
    } catch [IO.IOException] {
        # Thua race → chờ thằng thắng ghi xong rồi đọc; file tồn tại mà
        # rỗng (ai đó tạo file trống) → ghi thẳng, không có gì để mất.
        Start-Sleep -Milliseconds 50
        $t2 = (Get-Content $TokenFp -Raw -Encoding UTF8).Trim()
        if ($t2) { return $t2 }
        [IO.File]::WriteAllText($TokenFp, $t)
        return $t
    }
}
$BridgeToken = Get-BridgeToken
$env:BRIDGE_TOKEN = $BridgeToken   # não + ttyd kế thừa khi spawn

function Test-Authed($req) {
    # Mọi API ngoại trừ /api/health + OPTIONS phải trình "chìa khoá nhà":
    # header X-Bridge-Token (fetch/curl) hoặc ?token= (một dòng lệnh)
    $tok = $req.Headers["X-Bridge-Token"]
    if (-not $tok) { $tok = $req.QueryString["token"] }
    # constant-time — '-ceq' thoát sớm theo byte đầu khác (timing oracle)
    $a = [Text.Encoding]::UTF8.GetBytes([string]$tok)
    $b = [Text.Encoding]::UTF8.GetBytes($BridgeToken)
    if ($a.Length -ne $b.Length) { return $false }
    $d = 0
    for ($i = 0; $i -lt $a.Length; $i++) { $d = $d -bor ($a[$i] -bxor $b[$i]) }
    return ($d -eq 0)
}
function Get-AppVersion {
    $vf = Join-Path $WorkDir "VERSION"
    if (Test-Path $vf) { $v = (Get-Content $vf -Raw -Encoding UTF8).Trim(); if ($v) { return $v } }
    return "0"
}
function Get-ExtVersion {
    # version extension "đúng" = version trong payload đang chạy
    try { $m = Get-Content (Join-Path $WorkDir "extension\manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json; return $m.version } catch { return $null }
}
# Các não biết nói ACP mà onboarding gợi ý. requires = binary phải có trên
# PATH thì preset mới coi là "đã cài" (adapter qua npx vẫn cần CLI gốc để
# đăng nhập — vd codex-acp cần `codex`).
$BrainPresets = @(
    [pscustomobject]@{ id="devin";   label="Devin";                   cmd="devin";   args=@("acp","--process-model","in-process");        terminal="devin";   requires=@("devin");   cost="paid";  auto=$true;
        desc=@{ vi="Não mặc định — đi kèm bộ trợ lý này";                              en="Default brain — ships with this assistant" }
        quirks=@{ vi="não mặc định của app — khớp portal và skill nhất";               en="the app's default brain — best fit for the portal and skills" } }
    [pscustomobject]@{ id="gemini";  label="Gemini CLI (Google)";     cmd="gemini";  args=@("--acp");                                      terminal="gemini";  requires=@("gemini");  cost="free";  auto=$true;
        desc=@{ vi="Miễn phí với tài khoản Google cá nhân — não gợi ý cho người mới";  en="Free with a personal Google account — suggested brain for new users" }
        quirks=@{ vi="ACP native, cài 1-nút; cân bằng tốt giữa chat và terminal";      en="native ACP, one-step install; balanced across chat and terminal" } }
    [pscustomobject]@{ id="codex";   label="Codex CLI (OpenAI)";      cmd="npx";     args=@("-y","@agentclientprotocol/codex-acp");        terminal="codex";   requires=@("npx","codex"); cost="paid";
        desc=@{ vi="Qua adapter codex-acp — cần cài + đăng nhập Codex CLI";            en="Via codex-acp adapter — needs Codex CLI installed and signed in" }
        quirks=@{ vi="shell-forward: phát huy nhất ở Terminal mode; trong chat-mode (không shell) sẽ yếu hơn"; en="shell-forward: shines in Terminal mode; weaker in chat mode (no shell)" } }
    [pscustomobject]@{ id="claude";  label="Claude Code (Anthropic)"; cmd="npx";     args=@("-y","@agentclientprotocol/claude-agent-acp"); terminal="claude";  requires=@("npx","claude"); cost="paid";
        desc=@{ vi="Qua adapter claude-agent-acp — cần cài + đăng nhập Claude Code";   en="Via claude-agent-acp adapter — needs Claude Code installed and signed in" }
        quirks=@{ vi="thích đọc file trước khi sửa; mạnh về việc kéo dài nhiều phiên"; en="likes to read files before editing; strong on long multi-session work" } }
    [pscustomobject]@{ id="opencode"; label="OpenCode";               cmd="opencode"; args=@("acp");                                       terminal="opencode"; requires=@("opencode"); cost="byok";
        desc=@{ vi="App miễn phí — cần tự nối model (API key) của bạn";                en="Free app — needs your own model (API key) connected" }
        quirks=@{ vi="mang model của bạn — chất lượng tuỳ model nối vào";              en="bring your own model — quality depends on the model you connect" } }
    [pscustomobject]@{ id="goose";   label="Goose (Block)";           cmd="goose";   args=@("acp");                                        terminal="goose";   requires=@("goose");   cost="byok";
        desc=@{ vi="App miễn phí — cần tự nối model (API key) của bạn";                en="Free app — needs your own model (API key) connected" }
        quirks=@{ vi="mang model của bạn — chất lượng tuỳ model nối vào";              en="bring your own model — quality depends on the model you connect" } }
)

# Interpreter/exec helper không được làm "não" tự nhập — args của chúng
# là code-exec trần (parity BRAIN_CMD_DENY trong cmd_deny.py — file này
# là bản mirror tay, cập nhật khi cmd_deny đổi).
$BrainCmdDeny = @("python3","python","py","sh","bash","zsh","fish","dash",
    "osascript","node","deno","bun","ruby","perl","php","pwsh",
    "powershell","cmd","env","nice","xargs","find","make","rake",
    "npm","npx","yarn","pnpm","gem","pip","pip3","curl","wget",
    "nc","ncat","socat","busybox","open","rundll32","regsvr32",
    "mshta","wscript","cscript","wmic","certutil","bitsadmin",
    "eval","exec","launchctl",
    "ssh","scp","sftp","rsync","ftp","telnet","rlogin","rsh",
    "tmux","screen","script","expect","lldb","gdb","dtrace",
    "automator","swift","sudo","crontab","at","atq","atrm",
    "sandbox-exec","sqlite3","mysql","psql","redis-cli","mongosh",
    "mongo","qlmanage","spctl","codesign",
    "security","pbcopy","pbpaste","screencapture",
    "git","awk","gawk","nawk","mawk","tar","vim","vi","nvim",
    "nano","emacs","less","more","most","man","nohup","setsid",
    "timeout","flock","watch","parallel","shortcuts","xcrun",
    "docker","podman","su","doas",
    # batch audit-3/audit-5 (trước sót — mirror cmd_deny.py):
    "brew","gh","java","jshell","dotnet","mono","lua","luajit",
    "r","rscript","tclsh","groovy","scala","kotlin","xcodebuild",
    "plutil","go","cargo","julia","ipython","pypy","micropython",
    "gjs","qjs","nodemon","tsx","ts-node","bunx","uv","uvx","pipx",
    "conda","poetry","pdm","jupyter","vitest","jest","mocha","clj",
    "clojure","lein","stack","cabal","mise","asdf")
# Họ interpreter hậu tố VERSION (python3.12, perl5.40…) — exact-match
# không bắt được; mirror _BRAIN_CMD_DENY_RE (cmd_deny.py).
$BrainCmdDenyRe = [regex]'(?x)^(?:
    (i?python|pypy|jython|micropython|pyspark)[\d.]*w? | py |
    perl[\d.]* | ruby[\d.]* | php[\d.]* | pip[\d.]* | node(js)?[\d.]* |
    (ba|z|fi|da|k|c|tc)?sh\d* | pwsh[\d.]* |
    lua(jit)?[\d.]* | tclsh[\d.]* | r(script)?[\d.]* |
    java\w* | jshell | groovy\w* | scala | kotlin[\w.]* | dotnet | mono |
    brew | gh | go | cargo | xcodebuild | plutil | shortcuts |
    bundle | irb | pry | julia[\w.]* | gjs | qjs | runghc | ghci
)$'
function Test-BrainDenied([string]$name) {
    $n = $name.ToLower()
    return ($BrainCmdDeny -contains $n) -or ($n -match $BrainCmdDenyRe)
}

function Get-Brain {
    # brain.json → não đang dùng; id khớp preset thì lấy preset làm nền;
    # thiếu file/cmd → preset devin (tên binary vẫn override được bằng
    # tham số -Devin như trước). Y hệt load_brain() trong chat-bridge.py.
    try { $b = Get-Content $BrainFp -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $b = $null }
    $fromPreset = $false
    if ($b -and -not $b.cmd -and $b.id) {
        $p = $BrainPresets | Where-Object { $_.id -eq $b.id } | Select-Object -First 1
        if ($p) { $b = $p; $fromPreset = $true }
    }
    # cmd/terminal phải là tên lệnh trần; cmd do FILE tự khai nằm trong
    # deny-list cũng rơi về devin — trước đây chỉ check ở POST /api/brain,
    # còn brain.json sửa tay ("/bin/evil", "powershell") vẫn spawn thẳng.
    if ($b -and $b.cmd -and ([string]$b.cmd -match '^[A-Za-z0-9_.-]+$') -and
        ($fromPreset -or -not (Test-BrainDenied ([string]$b.cmd)))) {
        if (-not $b.PSObject.Properties["args"]) { $b | Add-Member -NotePropertyName args -NotePropertyValue @() }
        # terminal cũng qua deny-list: file sửa tay terminal:"powershell"
        # → term-gate.cmd exec shell trần trong ttyd (parity load_brain py).
        if (-not $b.PSObject.Properties["terminal"] -or -not $b.terminal -or
            ([string]$b.terminal -notmatch '^[A-Za-z0-9_.-]+$') -or
            (Test-BrainDenied ([string]$b.terminal))) {
            $b | Add-Member -NotePropertyName terminal -NotePropertyValue $b.cmd -Force
        }
        # quirks (harness-lessons ph-03): text hiển thị — file chỉ giữ
        # string (cap 200) hoặc object vi/en; dạng khác → bỏ. File thiếu
        # quirks mà id khớp preset → thừa hưởng quirks preset.
        if ($b.PSObject.Properties["quirks"]) {
            if ($b.quirks -is [string] -and $b.quirks.Length -gt 200) {
                $b.quirks = $b.quirks.Substring(0, 200)
            } elseif (-not ($b.quirks -is [string]) -and
                      -not ($b.quirks -is [pscustomobject]) -and
                      -not ($b.quirks -is [hashtable])) {
                $b.PSObject.Properties.Remove("quirks")
            }
        }
        if (-not $b.PSObject.Properties["quirks"]) {
            $pq = $BrainPresets | Where-Object { $_.id -eq $b.id } | Select-Object -First 1
            if ($pq -and $pq.PSObject.Properties["quirks"]) {
                $b | Add-Member -NotePropertyName quirks -NotePropertyValue $pq.quirks
            }
        }
        return $b
    }
    return [pscustomobject]@{ id="devin"; label="Devin"; cmd=$Devin; args=@("acp","--process-model","in-process"); terminal=$Devin }
}

$script:SessionId = $null
$script:NextId = 10
$script:AcpDead = $false
$script:AcpProc = $null
$script:AcpSub = $null
$script:EventStore = New-Object System.Collections.ArrayList
$script:EventBase = 0          # số event đã cắt khỏi đầu — cursor poll đếm tuyệt đối
$MaxEvents = 3000

# Card xin phép chỉ được trả lời khi đang pending — giống chat-bridge.py:
# /api/respond trước đây nhận id/optionId tuỳ ý → tự duyệt thay học viên.
$script:PermPending = @{}      # id -> @{ options = @(optionId); ts = epoch }
# Task grants (trust-harness ph-04) — "cho phép trong tác vụ này":
# quyền có HẠN sống CHỈ trong memory bridge (không đụng file allowlist
# lệnh); restart bridge = mất sạch; "Việc mới" = clear.
$script:TaskGrants = @{}       # grant_key -> expires_epoch (unix sec)
$GrantTtl = 900
try {
    if ($env:TROLY_GRANT_TTL) {
        $GrantTtl = [Math]::Max(10, [int]$env:TROLY_GRANT_TTL)
    }
} catch {}
# parity ph-06 — always-on groundwork: task.source (enum) + grant
# {created_by, grant_scope, expires} — cron chạy bằng grant của NGƯỜI
# TẠO, không phải principal mới. /api/prompt set mỗi lượt.
$script:TaskSources = @("user", "schedule", "watch", "suggestion", "beacon")
$script:TaskSource = "user"
$script:TaskGrant = $null
$TurnFp = Join-Path $WorkDir "workspace\.turn-state.json"
$script:PromptBusy = $false    # serialize /api/prompt — 2 prompt đồng thời → 409
$script:PromptSince = $null    # mốc bắt đầu lượt — cho watchdog tick dưới main loop
$PermTtl = 600                 # perm treo >10 phút coi như chết
$PermMax = 200                 # trần chống phình

# Não treo giữa lượt quá lâu → watchdog giết + mở prompt (parity
# TURN_TIMEOUT bên .py). TROLY_TURN_TIMEOUT giây — override cho test.
$TurnTimeout = 1200
try { if ($env:TROLY_TURN_TIMEOUT) { $TurnTimeout = [int]$env:TROLY_TURN_TIMEOUT } } catch {}

# Consent gate (parity với chat-bridge.py): write đặc quyền qua card do
# bridge tự phát. RESIDUAL: agent cũng gọi /api/respond được — card chặn
# im lặng + bắt nghi thức, respond card nội bộ đòi Origin trình duyệt.
$script:LocalPending = @{}     # "local-<hex>" -> @{ apply = [scriptblock]; ts = epoch; title = string }

# Audit consent (parity _audit_consent bên .py — consent-harden ph-06):
# mọi quyết định qua gate ghi một dòng TRƯỚC khi forward. Append-only.
$ConsentFp = Join-Path $WorkDir ".logs\consents.jsonl"
function Get-PermBind($tc, $title) {
    # parity _perm_bind py (consent-learns ph-01): bind approval vào
    # nội dung card đã show — host + target-label + hash field ngữ
    # nghĩa (title + rawInput), KHÔNG hash DOM (fragile).
    $raw = $tc.rawInput
    try {
        $rj = ($raw | ConvertTo-Json -Compress -Depth 6)
        $blob = "$title`0" + $rj.Substring(0, [Math]::Min(4000, $rj.Length))
    } catch { $blob = "$title" }
    $hst = ""
    if ($raw) {
        $hst = if ($raw.host) { [string]$raw.host } `
               elseif ($raw.domain) { [string]$raw.domain } `
               else { [string]$raw.url }
        if ($hst -match '://') {
            try { $hst = ([uri]$hst).Host } catch {}
        }
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    $h = ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($blob)) |
          ForEach-Object { $_.ToString("x2") }) -join ''
    return @{ host = $hst.Substring(0, [Math]::Min(120, $hst.Length))
              target = ("$title").Substring(0, [Math]::Min(120, "$title".Length))
              value_hash = $h.Substring(0, 16) }
}

function Pick-AllowOption($opts, [switch]$NoFallback) {
    # parity _pick_allow .py (audit-3 M1, audit-7 port): ưu tiên
    # allow_once — một cú bấm "Đồng ý" không được leo thành quyền vĩnh
    # viễn: não xếp allow_always trước allow_once trong opts mà pick
    # allow* đầu tiên thì auto-duyệt trả always. Không có once thì
    # allow* bất kỳ; cuối cùng opts[0] trừ khi -NoFallback (typed-yes,
    # __task_grant__: pick nhầm nút TỪ CHỐI là ngược ý học viên).
    # Bẫy: lọc allow* TRƯỚC rồi mới tìm "once" — tìm "once" toàn cục là
    # pick nhầm reject_once (bẫy đã ghi ở docstring .py :972-974).
    $allows = @($opts | Where-Object {
        "$($_.kind)".ToLower().StartsWith("allow") })
    $once = $allows | Where-Object {
        "$($_.kind)".ToLower() -match "once" } | Select-Object -First 1
    # Trả .optionId THÔ (không cast [string]): optionId thiếu → $null
    # giống .get() .py → caller coi như không-pick; cast [string] biến
    # nó thành "" — check `$null -eq $pick` trượt, gửi optionId rỗng
    # lên não.
    if ($once) { return $once.optionId }
    if ($allows.Count) { return $allows[0].optionId }
    if (-not $NoFallback -and $opts.Count) { return $opts[0].optionId }
    return $null
}

# Hash-chain (harness-lessons ph-04, parity _consent_chain .py): seq +
# prev = sha256(bytes-dòng-trước). prev hash BYTES THẬT trong file nên
# chuỗi nối tiếp được qua cả hai writer; dòng legacy (thiếu seq) ngắt
# chuỗi → dòng sau là genesis mới (seq 0, prev null).
$script:ConsentSeq = -1
$script:ConsentPrev = $null
$script:ConsentLoaded = $false
# audit-7 ph-05: advisor lane chưa port sang .ps1 — brain.json.advisor
# tồn tại thì warn một lần/boot + audit row ghi advisor="unsupported"
# (không im lặng về lane vắng — tính năng mất lặng là lỗi tệ nhất).
$script:AdvisorConfigured = $false
$script:AdvisorWarned = $false

function Write-ConsentAudit($rid, $action, $summary, $who, $at, $result, $bind, $source, $grant) {
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $ConsentFp) | Out-Null
        $s = [string]$summary; if ($s.Length -gt 200) { $s = $s.Substring(0, 200) }
        $r = [string]$result;  if ($r.Length -gt 80)  { $r = $r.Substring(0, 80) }
        if (-not $source -or $script:TaskSources -notcontains $source) { $source = "user" }
        $row = [ordered]@{
            audit_id = [string]$rid; action = $action; summary = $s
            who = $who; at = [int64]$at
            decided = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            result = $r; source = $source }   # ph-06 — luôn khai trên row
        if ($bind) {   # approval binding (consent-learns ph-01)
            $row.bind = [ordered]@{
                host = ([string]$bind.host); target = ([string]$bind.target)
                value_hash = ([string]$bind.value_hash) } }
        if ($grant) {  # cron-creator-authority (ph-06)
            $row.grant = [ordered]@{
                created_by = ([string]$grant.created_by)
                grant_scope = ([string]$grant.grant_scope)
                expires = [int64]$grant.expires } }
        if ($script:AdvisorConfigured) {   # ph-05 — lane vắng cũng ghi
            $row.advisor = "unsupported" }
        # Nối chuỗi: đọc file 1 lần lúc boot, sau đó O(1)/ghi — dòng
        # cuối có seq → tiếp chuỗi, không thì genesis mới.
        if (-not $script:ConsentLoaded) {
            $script:ConsentLoaded = $true
            try {
                if (Test-Path $ConsentFp) {
                    $last = [string](Get-Content $ConsentFp -Tail 1 -Encoding UTF8)
                    if ($last) {
                        $lr = $last | ConvertFrom-Json
                        if ($null -ne $lr.seq -and $lr.PSObject.Properties["prev"]) {
                            $script:ConsentSeq = [int64]$lr.seq
                            $sha = [Security.Cryptography.SHA256]::Create()
                            $script:ConsentPrev = ($sha.ComputeHash(
                                [Text.Encoding]::UTF8.GetBytes($last)) |
                                ForEach-Object { $_.ToString("x2") }) -join ''
                        }
                    }
                }
            } catch {}
        }
        $row.seq = $script:ConsentSeq + 1
        $row.prev = $script:ConsentPrev
        $line = ($row | ConvertTo-Json -Compress)
        $sha2 = [Security.Cryptography.SHA256]::Create()
        $h = ($sha2.ComputeHash([Text.Encoding]::UTF8.GetBytes($line)) |
              ForEach-Object { $_.ToString("x2") }) -join ''
        [IO.File]::AppendAllText($ConsentFp, $line + "`n", [Text.Encoding]::UTF8)
        $script:ConsentSeq = $row.seq
        $script:ConsentPrev = $h
        # head file {seq,hash} — verify phát hiện file bị cắt đuôi
        try {
            [IO.File]::WriteAllText("$ConsentFp.head",
                ([ordered]@{ seq = $row.seq; hash = $h } | ConvertTo-Json -Compress),
                (New-Object Text.UTF8Encoding($false)))   # KHÔNG BOM —
                # BOM làm json.load của audit_verify đọc hỏng
        } catch {}
    } catch {}   # audit hỏng không được giết consent flow
}

# Standing approvals (parity consent-learns ph-02): "lần sau đừng hỏi"
# → workspace/standing.json [{site, action, cap, note, bind, created,
# use_count}]. Auto-pass chỉ khi KHỚP ĐỦ site+action+value_hash+cap.
$StandingFp = Join-Path $WorkDir "workspace\standing.json"
function Get-StandingRules {
    try {
        $r = Get-Content $StandingFp -Raw -Encoding UTF8 | ConvertFrom-Json
        return @(@($r) | Where-Object { $null -ne $_ } | Select-Object -First 100)
    } catch { return @() }
}
function Save-StandingRules($rules) {
    $rules = @($rules | Select-Object -Last 100)
    if ($rules.Count -eq 0) { Set-Content $StandingFp "[]" -Encoding UTF8; return }
    ConvertTo-Json -InputObject (, $rules) -Depth 6 |
        Set-Content $StandingFp -Encoding UTF8
}
$script:MoneyRe = [regex]'(\d[\d.,]*)\s*(triệu|tr|nghìn|k|đ|vnd|vnđ|\$|usd)?'
function Get-MoneyLines($text) {
    # parity _money_lines py — mệnh giá trong text → ĐỒNG. '.' =
    # ngăn-cách-nghìn VN ("800.000" = 800000đ), ',' = thập phân.
    $out = @()
    foreach ($m in $script:MoneyRe.Matches("$text")) {
        $num = $m.Groups[1].Value
        $u = "$($m.Groups[2].Value)".ToLower()
        if ($num.Contains('.') -and $num.Contains(',')) { continue }
        if ($num.Contains('.')) {
            $parts = $num.Split('.')
            $sep = $true
            for ($i = 1; $i -lt $parts.Count; $i++) {
                if ($parts[$i].Length -ne 3) { $sep = $false; break }
            }
            if ($sep) { $num = ($parts -join '') }
            # ngược lại → dấu chấm thập phân — giữ nguyên
        }
        $raw = $num -replace ',', '.'
        $v = 0.0
        if (-not [double]::TryParse($raw, [Globalization.NumberStyles]::Float,
                [Globalization.CultureInfo]::InvariantCulture, [ref]$v)) { continue }
        if ($u -eq 'triệu' -or $u -eq 'tr') { $v *= 1000000 }
        elseif ($u -eq 'k' -or $u -eq 'nghìn') { $v *= 1000 }
        elseif ($u -eq '$' -or $u -eq 'usd') { }
        elseif ($v -ge 10000) { }
        else { $v *= 1000 }
        $out += $v
    }
    return $out
}
function Test-StandingMatch($rules, $bind, $kind) {
    # parity _standing_match py — trả rule khớp đủ hoặc $null
    if (-not $bind) { return $null }
    foreach ($r in $rules) {
        if ([string]$r.site -ne [string]$bind.host) { continue }
        if ([string]$r.action -ne [string]$kind) { continue }
        $rb = $r.bind
        if (-not $rb -or [string]$rb.value_hash -ne [string]$bind.value_hash) { continue }
        if ($null -ne $r.cap -and "$($r.cap)" -ne "") {
            $cap = 0.0
            if (-not [double]::TryParse("$($r.cap)",
                    [Globalization.NumberStyles]::Float,
                    [Globalization.CultureInfo]::InvariantCulture,
                    [ref]$cap)) { continue }
            $lines = @(Get-MoneyLines $bind.target)
            if (-not $lines.Count -or ($lines | Where-Object { $_ -gt $cap })) { continue }
        }
        return $r
    }
    return $null
}
function Get-GrantKey($tc, $title) {
    # parity _grant_key py (ph-04) — key HẸP: kind + exe + folder đích;
    # KHÔNG full argv, KHÔNG '*' toàn cục.
    $kind = "$($tc.kind)"; if (-not $kind) { $kind = "other" }
    if ($kind.Length -gt 40) { $kind = $kind.Substring(0,40) }
    $exe = ""; $d = ""
    $raw = $tc.rawInput
    if ($raw) {
        foreach ($k in @("cmd","command")) {
            $v = [string]$raw.$k
            if ($v -and $v.Trim()) {
                $exe = [IO.Path]::GetFileName(($v.Trim() -split '\s+')[0])
                if ($exe.Length -gt 60) { $exe = $exe.Substring(0,60) }
                break
            }
        }
        foreach ($k in @("path","filePath","file_path","dir","directory")) {
            $v = [string]$raw.$k
            if ($v -and $v.Trim()) {
                try {
                    $p = [IO.Path]::GetFullPath($v.Trim())
                    $d = if (Test-Path $p -PathType Container) { $p } else { [IO.Path]::GetDirectoryName($p) }
                } catch {}
                break
            }
        }
    }
    if (-not $d -and $tc.locations -and $tc.locations.Count -and $tc.locations[0].path) {
        try {
            $p = [IO.Path]::GetFullPath([string]$tc.locations[0].path)
            $d = if (Test-Path $p -PathType Container) { $p } else { [IO.Path]::GetDirectoryName($p) }
        } catch {}
    }
    if ($d.Length -gt 200) { $d = $d.Substring(0,200) }
    return ($kind + "|" + $exe + "|" + $d)
}
function Test-GrantHit($tc, $title) {
    # parity _grant_hit py — grant còn hạn khớp key → trả key; lazy sweep.
    $k = Get-GrantKey $tc $title
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $exp = $script:TaskGrants[$k]
    if ($null -eq $exp) { return $null }
    if ($exp -le $now) { $script:TaskGrants.Remove($k); return $null }
    return $k
}
function Add-StandingRule($rec) {
    # parity _standing_add py — tick "đừng hỏi" + duyệt → ghi rule kèm
    # bind của lần đó; thiếu value_hash thì bỏ (auto-pass mù cấm).
    $bind = $rec.bind
    if (-not $bind -or -not [string]$bind.value_hash) { return }
    $rules = @(Get-StandingRules)
    # Dedupe (parity py): tick nhớ lại việc Y HỆT → ghi đè rule cũ,
    # không nhân đôi theo value_hash
    $h = [string]$bind.value_hash
    $rules = @($rules | Where-Object {
        [string]($_.bind.value_hash) -ne $h })
    $ml = @(Get-MoneyLines $rec.title)
    $cap = $null
    if ($ml.Count) { $cap = ($ml | Measure-Object -Maximum).Maximum }
    $note = "đừng hỏi: " + [string]$rec.title
    if ($note.Length -gt 80) { $note = $note.Substring(0, 80) }
    $rules += [ordered]@{
        site = [string]$bind.host; action = [string]$rec.kind; cap = $cap
        note = $note; bind = $bind
        created = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); use_count = 0 }
    Save-StandingRules $rules
}

# Typed-yes (parity _fold_yes/_TYPED_YES bên .py — consent-harden ph-06):
# "đồng ý"/"gửi đi" gõ trong chat tính như bấm nút — CHỈ khi đúng MỘT
# card đang mở còn hạn. "ok"/"ừ"/emoji KHÔNG BAO GIỜ tính.
function ConvertTo-YesFold($s) {
    # "đ" (U+0111) KHÔNG decompose dưới FormD — map tay kẻo "đồng ý"
    # fold thành "đong y" không bao giờ khớp (parity _fold_yes bên .py).
    $n = ([string]$s).Replace("đ", "d").Replace("Đ", "d").Normalize(
        [Text.NormalizationForm]::FormD).ToLower().Trim()
    $sb = New-Object Text.StringBuilder
    foreach ($ch in $n.ToCharArray()) {
        if ([Globalization.CharUnicodeInfo]::GetUnicodeCategory($ch) -ne
            [Globalization.UnicodeCategory]::NonSpacingMark) {
            [void]$sb.Append($ch)
        }
    }
    return ($sb.ToString() -replace '\s+', ' ')
}
$script:TypedYes = @("dong y", "gui di", "duyet", "cho phep")
$script:TypedAmbig = @("ok", "okay", "okie", "u", "uk", "dc", "duoc",
    "duoc roi", "di", "lam di", "yes", "co", "roi", "k")

function New-Gate($title, [scriptblock]$applyFn) {
    if ($script:LocalPending.Count -ge $PermMax) {
        $script:LocalPending.Clear()
    }
    $rid = "local-" + (Get-CsHex 8)
    $ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $script:LocalPending[$rid] = @{ apply = $applyFn; ts = $ts; title = $title
        bind = (Get-PermBind @{} $title) }
    Push-Event ([ordered]@{
        t = "perm"; id = $rid; title = $title; exp = $ts + $PermTtl
        options = @(
            @{ optionId = "ok"; name = "Đồng ý" },
            @{ optionId = "__cancel__"; name = "Không" })
    })
    return $rid
}

# Folder NHẠY CẢM không được cấp quyền dù request hợp lệ — card xác nhận
# không bảo vệ được người bấm đại "Đồng ý" (parity path_sensitive() py).
# Resolve junction/symlink nếu path tồn tại — parity path_guard.realpath:
# junction sẵn có trỏ vào vùng nhạy mà chỉ so lexical là lọt check.
# Path chưa tồn tại (xin grant mới) giữ dạng lexical — y realpath().
function Resolve-RealPath($rpl) {
    # .LinkTarget chỉ có từ PowerShell 6 — máy học viên Windows 10/11
    # mặc định PS 5.1 nơi property này trả $null → check trước đây silent
    # no-op và junction vẫn lách. PS 5.1 expose target qua .Target.
    # Vòng tối đa 8 hop cho link chồng link (realpath resolve hết).
    $cur = $rpl
    for ($hop = 0; $hop -lt 8; $hop++) {
        try {
            $item = Get-Item $cur -Force -ErrorAction Stop
            $lt = $item.LinkTarget
            if (-not $lt -and $item.Target) { $lt = @($item.Target)[0] }
            if (-not $lt) { break }
            if (-not [IO.Path]::IsPathRooted([string]$lt)) {
                $lt = Join-Path (Split-Path $cur -Parent) $lt
            }
            $cur = [IO.Path]::GetFullPath([string]$lt).TrimEnd('\', '/').ToLower()
        } catch { break }
    }
    return $cur
}

function Test-SensitivePath($p) {
    $rpl = Resolve-RealPath ([IO.Path]::GetFullPath([string]$p).TrimEnd('\', '/').ToLower())
    $home = [IO.Path]::GetFullPath($env:USERPROFILE).TrimEnd('\', '/')
    if ($rpl -match '^[a-z]:$' -or $rpl -eq $home.ToLower()) { return $true }
    $sens = @("$home\.ssh", "$home\.gnupg", "$home\.aws", "$home\.kube",
        "$home\.config\gh", "$home\.claude", "$home\.codex", "$home\.gemini",
        "$home\.opencode", "$home\.config\opencode", "$home\.config\devin",
        "$home\AppData\Local\devin",
        "$env:LOCALAPPDATA\Google\Chrome\User Data",
        "$env:LOCALAPPDATA\Microsoft\Edge\User Data",
        "$env:APPDATA\Mozilla\Firefox",
        "$env:LOCALAPPDATA\BraveSoftware\Brave-Browser\User Data",
        "$env:LOCALAPPDATA\Arc\User Data",
        "$env:LOCALAPPDATA\Vivaldi\User Data",
        "$env:APPDATA\Opera Software",
        "$env:APPDATA\Microsoft\Credentials",
        "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup",
        "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp",
        # binary chạy ngoài mọi hàng rào — ghi được = code thoát sandbox
        "$env:WINDIR", "$env:ProgramFiles", "${env:ProgramFiles(x86)}",
        "$env:LOCALAPPDATA\Programs")
    foreach ($s in $sens) {
        if (-not $s) { continue }
        $sl = $s.TrimEnd('\', '/').ToLower()
        # Hai chiều: path NẰM TRONG folder nhạy cảm hoặc CHỨA folder nhạy
        # cảm — grant "AppData\Local" mà chỉ so một chiều sẽ đọc hết Chrome
        # User Data (vô hiệu toàn bộ deny-list con).
        if ($rpl -eq $sl -or $rpl.StartsWith($sl + '\') -or
            $sl.StartsWith($rpl + '\')) { return $true }
    }
    return $false
}

# read-write trong/trùm folder mã nguồn = ghi được tools\*.ps1 → code chạy
# ngoài mọi hàng rào (parity rw_grant_ok trong chat-bridge.py). Path nằm
# trong vùng writable sẵn (workspace…) thì cho qua — thừa nhưng vô hại.
function Test-RwGrantOk($p) {
    $rpl = Resolve-RealPath ([IO.Path]::GetFullPath([string]$p).TrimEnd('\', '/').ToLower())
    $cwdl = [IO.Path]::GetFullPath($WorkDir).TrimEnd('\', '/').ToLower()
    if ($rpl -ne $cwdl -and -not $rpl.StartsWith($cwdl + '\') -and
        -not $cwdl.StartsWith($rpl + '\')) { return $true }
    foreach ($d in @("workspace", ".devin\skills", ".logs")) {
        $w = [IO.Path]::GetFullPath((Join-Path $WorkDir $d)).TrimEnd('\', '/').ToLower()
        if ($rpl -eq $w -or $rpl.StartsWith($w + '\')) { return $true }
    }
    return $false
}

# Dòng stdout của acp chạy qua event -> queue, main loop xử lý
$lineQueue = New-Object 'System.Collections.Concurrent.ConcurrentQueue[string]'
# stderr của não → queue → Drain-Queue ghi .logs\brain-stderr.log (parity
# _stderr_reader bên .py). KHÔNG broadcast thô — stderr có thể chứa token.
$script:BrainErrQ = New-Object 'System.Collections.Concurrent.ConcurrentQueue[string]'
$script:BrainErrTail = New-Object System.Collections.ArrayList   # 64 dòng gần nhất cho card dịch
$script:LastErrCardAt = @{}      # loại lỗi → epoch — dedup 60s (ERR_CARD_DEDUP_S)
$BrainErrLogFp = Join-Path $WorkDir ".logs\brain-stderr.log"
$script:AcpErrSub = $null        # subscription ErrorDataReceived (đường non-sandbox)
$script:ExpectDeath = $false     # bridge tự giết não (đổi não/watchdog) → không bắn card crash

# ---------- sandbox: spawn não dưới user hạn chế "troly-agent" ----------
# Khi .devin\agent-user.cred tồn tại (setup-agent-user.ps1 đã chạy), não
# được spawn bằng CreateProcessWithLogonW dưới user kém quyền — stdio ACP
# đi qua anonymous pipe (handles kernel object, inherit cross-user được).
# Bridge kill bằng Job Object handle của chính nó tạo (KHÔNG phải
# OpenProcess/TerminateProcess — non-admin không mở được process user khác).
# Job tạo kèm KILL_ON_JOB_CLOSE-ish: TerminateJobObject giết cả cây con.
$script:AcpIn = $null      # FileStream ghi vào stdin não (chỉ sandbox)
$script:AcpOut = $null     # stdout reader của não (chỉ sandbox)
$script:AcpHandle = [IntPtr]::Zero   # process handle (creator = full access)
$script:AcpJob = [IntPtr]::Zero      # Job Object → kill tree
$script:AcpTask = $null    # ReadLineAsync đang chờ (chỉ sandbox)

$AgentCredFp = Join-Path $WorkDir ".devin\agent-user.cred"

function Get-AgentCred {
    # @{user, password} hoặc $null. Cred là DPAPI blob — chỉ đúng Windows
    # user của học viên giải mã được (troly-agent đọc file cũng vô dụng).
    if ($env:TROLY_NO_SANDBOX -eq "1" -or -not (Test-Path $AgentCredFp)) {
        return $null
    }
    try {
        $sec = ConvertTo-SecureString (Get-Content $AgentCredFp -Raw).Trim()
        $pw = [Net.NetworkCredential]::new("x", $sec).Password
        if (-not $pw) { return $null }
        return @{ user = "troly-agent"; password = $pw }
    } catch { return $null }
}

# C# spawn helper — CreateProcessWithLogonW + anonymous pipes + Job Object.
# Add-Type compile một lần khi script chạy (cached theo type name).
if (-not ([System.Management.Automation.PSTypeName]"TroLy.AgentSpawn").Type) {
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace TroLy {
public static class AgentSpawn {
    [StructLayout(LayoutKind.Sequential)]
    struct SA { public int n; public IntPtr sd; public bool inherit; }
    [StructLayout(LayoutKind.Sequential)]
    struct PI { public IntPtr proc, thread; public int pid, tid; }
    [StructLayout(LayoutKind.Sequential)]
    struct SI {
        public int cb; public string reserved, desktop, title;
        public int x, y, xSize, ySize, xCnt, yCnt, fill, flags;
        public short show, res2; public IntPtr res2p;
        public IntPtr inH, outH, errH;
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CreatePipe(out IntPtr r, out IntPtr w, ref SA sa, uint size);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool DuplicateHandle(IntPtr srcP, IntPtr src, IntPtr dstP,
        out IntPtr dst, uint access, bool inherit, uint options);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcessWithLogonW(string user, string domain,
        string password, int logonFlags, string app, string cmdline,
        int flags, IntPtr env, string cwd, ref SI si, out PI pi);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern IntPtr CreateJobObject(IntPtr attr, string name);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr proc);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool TerminateJobObject(IntPtr job, uint exitCode);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool TerminateProcess(IntPtr proc, uint exitCode);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetExitCodeProcess(IntPtr proc, out int code);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateFileW(string name, uint access, uint share,
        ref SA sa, uint disp, uint flags, IntPtr tmpl);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetInformationJobObject(IntPtr job, int cls,
        IntPtr info, uint len);

    [StructLayout(LayoutKind.Sequential)]
    struct JOBBASIC {
        public long pTime, jTime;
        public uint flags, minWS, maxWS, active, affinity, prio, sched;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct IOC { public ulong a, b, c, d, e, f; }
    [StructLayout(LayoutKind.Sequential)]
    struct JOBEXT {
        public JOBBASIC basic; public IOC io;
        public UIntPtr pMem, jMem, pPeak, jPeak;
    }

    const int STILL_ACTIVE = 259;

    public sealed class Result {
        public int Pid;
        public IntPtr Process;      // handle con — creator có full access
        public IntPtr Job;          // Job Object → TerminateJobObject kill tree
        public SafeFileHandle StdinWrite;
        public SafeFileHandle StdoutRead;
        public string Error;
    }

    static IntPtr InheritableDup(IntPtr h) {
        // đầu pipe phía child cần inherit; đầu phía bridge giữ không-inherit
        IntPtr d;
        if (!DuplicateHandle(GetCurrentProcess(), h, GetCurrentProcess(),
                             out d, 0, true, 2))  // DUPLICATE_SAME_ACCESS
            throw new Win32Exception(Marshal.GetLastWin32Error());
        return d;
    }

    static IntPtr NulWrite() {
        var sa = new SA { n = Marshal.SizeOf<SA>(), inherit = false };
        return CreateFileW("NUL", 0x40000000, 3, ref sa, 3, 0, IntPtr.Zero);
    }

    // envBlock: "K=V\0K=V\0\0" — Marshal.StringToHGlobalUni giữ \0 trong
    // chuỗi + thêm \0 cuối → block unicode double-null đúng chuẩn.
    public static Result Start(string user, string password, string cmdline,
                               string workdir, string envBlock) {
        var r = new Result();
        var sa = new SA { n = Marshal.SizeOf<SA>(), inherit = false };
        IntPtr inR, inW, outR, outW;
        if (!CreatePipe(out inR, out inW, ref sa, 0) ||
            !CreatePipe(out outR, out outW, ref sa, 0)) {
            r.Error = "CreatePipe: " + Marshal.GetLastWin32Error();
            return r;
        }
        IntPtr cIn, cOut, cErr;
        try {
            cIn = InheritableDup(inR);
            cOut = InheritableDup(outW);
            cErr = InheritableDup(NulWrite());   // stderr → NUL (như .py DEVNULL)
        } catch (Exception e) {
            r.Error = "dup: " + e.Message; return r;
        }
        var si = new SI { cb = Marshal.SizeOf<SI>() };
        si.flags = 0x100;                       // STARTF_USESTDHANDLES
        si.inH = cIn; si.outH = cOut; si.errH = cErr;
        IntPtr env = Marshal.StringToHGlobalUni(envBlock);
        PI pi;
        try {
            bool ok = CreateProcessWithLogonW(user, ".", password, 1,
                null, cmdline,
                0x400 | 0x08000000,              // UNICODE_ENV | NO_WINDOW
                env, workdir, ref si, out pi);
            if (!ok) {
                r.Error = "CreateProcessWithLogonW: " +
                          Marshal.GetLastWin32Error();
                CloseHandle(cIn); CloseHandle(cOut); CloseHandle(cErr);
                CloseHandle(inR); CloseHandle(inW);
                CloseHandle(outR); CloseHandle(outW);
                return r;
            }
        } finally { Marshal.FreeHGlobal(env); }
        CloseHandle(cIn); CloseHandle(cOut); CloseHandle(cErr);
        CloseHandle(inR); CloseHandle(outW);    // bridge chỉ giữ đầu của mình
        IntPtr job = CreateJobObject(IntPtr.Zero, null);
        if (job != IntPtr.Zero) {
            // KILL_ON_JOB_CLOSE (0x2000): het handle job -> kernel giet ca
            // cay. Bridge chet dot ngot / bi force-kill thi con van khong
            // thanh process mo coi.
            var ext = new JOBEXT();
            ext.basic.flags = 0x2000;
            IntPtr p = Marshal.AllocHGlobal(Marshal.SizeOf<JOBEXT>());
            try {
                Marshal.StructureToPtr(ext, p, false);
                SetInformationJobObject(job, 9, p,
                    (uint)Marshal.SizeOf<JOBEXT>());
            } finally { Marshal.FreeHGlobal(p); }
            AssignProcessToJobObject(job, pi.proc);
        }
        CloseHandle(pi.thread);
        r.Pid = pi.pid; r.Process = pi.proc; r.Job = job;
        r.StdinWrite = new SafeFileHandle(inW, true);
        r.StdoutRead = new SafeFileHandle(outR, true);
        return r;
    }

    public static bool IsAlive(IntPtr hProcess) {
        int code;
        if (!GetExitCodeProcess(hProcess, out code)) return false;
        return code == STILL_ACTIVE;
    }

    // Kill tree qua Job — không cần quyền trên từng process (non-admin
    // không TerminateProcess được process user khác; Job Object thì được
    // vì bridge là owner của job). Fallback giết process chính.
    public static void Kill(IntPtr hJob, IntPtr hProcess) {
        if (hJob != IntPtr.Zero) {
            TerminateJobObject(hJob, 1);
            CloseHandle(hJob);
        } else if (hProcess != IntPtr.Zero) {
            TerminateProcess(hProcess, 1);
        }
    }
}
}
'@ -ReferencedAssemblies System.IO.FileSystem, System.Runtime.InteropServices, Microsoft.Win32.Primitives, System.ComponentModel.Primitives
}

function Test-BrainAlive {
    if ($script:AcpHandle -ne [IntPtr]::Zero) {
        return [TroLy.AgentSpawn]::IsAlive($script:AcpHandle)
    }
    return ($script:AcpProc -and -not $script:AcpProc.HasExited)
}

function Stop-Brain {
    # Bridge TỰ giết (đổi não / watchdog / shutdown) — đánh dấu để EOF
    # không bị đọc thành crash card (parity expect_death bên .py).
    $script:ExpectDeath = $true
    # Sandbox: giết cả cây qua Job Object (non-admin không Kill được
    # process user khác — handle Job của chính bridge mới là đường đi).
    if ($script:AcpHandle -ne [IntPtr]::Zero) {
        try { [TroLy.AgentSpawn]::Kill($script:AcpJob, $script:AcpHandle) } catch {}
        $script:AcpHandle = [IntPtr]::Zero; $script:AcpJob = [IntPtr]::Zero
        return
    }
    try { if ($script:AcpProc -and -not $script:AcpProc.HasExited) { $script:AcpProc.Kill($true) } } catch {}
}

function Send-Acp($obj) {
    $json = ($obj | ConvertTo-Json -Depth 20 -Compress)
    # Ghi byte UTF-8 thẳng vào stream — không qua WriteLine vì WriteLine
    # dùng Console.InputEncoding (OEM codepage) làm hỏng tiếng Việt có dấu.
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json + "`n")
    $w = if ($script:AcpIn) { $script:AcpIn } else { $script:AcpProc.StandardInput.BaseStream }
    $w.Write($bytes, 0, $bytes.Length)
    $w.Flush()
}

function Call-Acp($method, $params) {
    $id = $script:NextId; $script:NextId += 1
    Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $id; method = $method; params = $params })
    return $id
}

$script:AcpReplies = @{}   # parity .py — reply của não theo id, Drain-Queue ghi

function Wait-AcpReply($mid, $timeoutSec) {
    # Chờ não trả lời call `$mid` — handshake ACP bắt buộc tuần tự
    # (initialize xong mới được session/new — não từ chối "Invalid
    # request" nếu session/new đi trước). Bơm Drain-Queue vì reader
    # là event-driven (queue đổ trong Drain-Queue).
    $end = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $end) {
        Drain-Queue
        $k = [string]$mid
        if ($script:AcpReplies.ContainsKey($k)) {
            $r = $script:AcpReplies[$k]
            $script:AcpReplies.Remove($k)
            return $r
        }
        if ($script:AcpDead) { return $null }
        Start-Sleep -Milliseconds 50
    }
    return $null
}

$script:RunId = 0        # parity .py — bump ở /api/prompt, event kèm run_id

function Push-Event($ev) {
    if (-not $ev.Contains("run_id")) { $ev["run_id"] = $script:RunId }
    [void]$script:EventStore.Add($ev)
    if ($ev.t -in @("done", "err")) {
        try { Save-Json $TurnFp @{ state = "done"    # parity .py — lượt
            ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() } } catch {}
        # trust-harness ph-01 (parity broadcast .py): cuối lượt → diff
        # file ↔ checkpoint → event "checkpoint" (nút Hoàn tác).
        Invoke-CkptEnd $ev["run_id"]
    }
    if ($ev.t -in @("ready", "done", "err")) {
        # parity _append bên .py: mỗi card perm bị huỷ theo lượt bắn kèm
        # perm_done — UI xám card cũ, không chờ vô hạn. LocalPending cố
        # ý KHÔNG đụng — card gate nội bộ sống qua lượt.
        foreach ($k in @($script:PermPending.Keys)) {
            [void]$script:EventStore.Add([ordered]@{
                t = "perm_done"; id = $k; run_id = $script:RunId })
        }
        $script:PermPending.Clear()
        $script:PromptBusy = $false   # kết lượt (kể cả não chết → err) → mở prompt
    }
    if ($ev.t -eq "cleared") {
        # "Việc mới" = quên mọi trạng thái chờ — parity _append bên .py:
        # card gate nội bộ đang treo chết theo (UI đã xoá màn hình).
        $script:LocalPending.Clear()
    }
    if ($script:EventStore.Count -gt $MaxEvents) {
        $excess = $script:EventStore.Count - $MaxEvents
        $script:EventStore.RemoveRange(0, $excess)
        $script:EventBase += $excess
    }
}

function Push-BrainErrCard {
    # parity _brain_err_card bên .py — stderr KHÔNG broadcast thô (có thể
    # chứa token/path); chỉ bản dịch tiếng Việt của regex-allowlist lên UI.
    if ($script:ExpectDeath) { return }   # bridge tự giết → không phải crash
    $blob = (($script:BrainErrTail | ForEach-Object { [string]$_ }) -join "`n")
    if ($blob.Length -gt 4096) { $blob = $blob.Substring($blob.Length - 4096) }
    $blob = $blob.ToLower()
    $kind = "dead"; $msg = "trợ lý vừa dừng đột ngột — chạy lại file start rồi thử lại"
    if (-not $blob.Trim()) {
        $kind = "crash"
        $msg = "não vừa tắt ngay khi mở — gửi lại tin nhắn để mình thử lại, hoặc đổi não khác trong Cài đặt"
    } elseif ($blob -match 'unauthorized|401|token expired|login required|oauth|not logged|authentication') {
        $kind = "auth"
        $msg = "phiên đăng nhập của não đã hết — đăng nhập lại giúp mình nhé (vào Cài đặt → mục Bộ não)"
    } elseif ($blob -match 'rate.?limit|quota|insufficient') {
        $kind = "quota"
        $msg = "não đang bị giới hạn lượt dùng — chờ một lát rồi nhắn lại, hoặc đổi não khác trong Cài đặt"
    }
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ($script:LastErrCardAt[$kind] -and
        ($now - $script:LastErrCardAt[$kind]) -lt 60) { return }
    $script:LastErrCardAt[$kind] = $now
    Push-Event ([ordered]@{ t = "err"; msg = $msg })
}

function Start-BrainSandboxed($brain, $cred) {
    # Spawn não dưới user "troly-agent" kém quyền (setup-agent-user đã cấp
    # ACL). Trả $true khi spawn + handshake được đẩy đi; $false → caller
    # rơi về spawn thường (vẫn hơn kẹt chết, kèm event cảnh báo).
    # Resolve cmd -> full path: PATH-search của child có thể fail khi
    # troly-agent không enumerate được dir chứa binary (deny-read chỉ
    # cho traverse) — full path bỏ qua search, chỉ cần exec trên file.
    $cmdPath = $brain.cmd
    try { $cmdPath = (Get-Command $brain.cmd -ErrorAction Stop).Source } catch {}
    $cmdline = '"' + $cmdPath + '"'
    foreach ($a in @($brain.args)) { $cmdline += ' "' + $a + '"' }
    $home2 = "C:\Users\$($cred.user)"
    $envPairs = [ordered]@{
        SystemRoot = $env:SystemRoot; windir = $env:windir
        SystemDrive = $env:SystemDrive; ComSpec = $env:ComSpec
        PATHEXT = $env:PATHEXT; PATH = $env:PATH
        TEMP = "C:\Windows\Temp"; TMP = "C:\Windows\Temp"
        USERPROFILE = $home2; HOMEDRIVE = "C:"; HOMEPATH = "\Users\$($cred.user)"
        APPDATA = "$home2\AppData\Roaming"; LOCALAPPDATA = "$home2\AppData\Local"
        USERNAME = $cred.user; USERDOMAIN = $env:COMPUTERNAME
        COMPUTERNAME = $env:COMPUTERNAME
        # npx adapter: cache RIENG trong profile troly-agent — nếu xài
        # chung ~/.npm của chủ thì agent ghi được package vào cache chủ
        # → chủ npx exec code agent đặt = thoát sandbox.
        NPM_CONFIG_CACHE = "$home2\.npm-cache"
        BRIDGE_TOKEN = $script:BridgeToken
    }
    $envBlock = (($envPairs.GetEnumerator() |
                  ForEach-Object { "$($_.Key)=$($_.Value)" }) -join "`0") + "`0"
    $res = [TroLy.AgentSpawn]::Start($cred.user, $cred.password,
                                   $cmdline, $WorkDir, $envBlock)
    if (-not $res -or $res.Error) {
        Push-Event ([ordered]@{ t = "err"; msg = "không sandbox được não ($($res.Error)) — trợ lý đang chạy quyền đầy đủ" })
        return $false
    }
    $script:AcpHandle = $res.Process
    $script:AcpJob = $res.Job
    # ::new() resolve overload theo kiểu thật — New-Object sẽ coerce
    # SafeFileHandle thành string rồi chọn ctor (string path, FileMode)
    # và đi tìm file "Microsoft.Win32.SafeHandles.SafeFileHandle".
    $script:AcpIn = [IO.FileStream]::new($res.StdinWrite, [IO.FileAccess]::Write)
    $script:AcpOut = [IO.StreamReader]::new(
        [IO.FileStream]::new($res.StdoutRead, [IO.FileAccess]::Read),
        [Text.Encoding]::UTF8)
    # Đọc stdout bằng ReadLineAsync — KHÔNG dùng thread: scriptblock PS
    # trên raw Thread không có runspace → crash. Task hoàn thành được
    # drain trong Drain-Queue (vốn đã chạy mỗi request, đơn luồng).
    $script:AcpTask = $script:AcpOut.ReadLineAsync()
    $script:AcpDead = $false
    $script:ExpectDeath = $false   # spawn xong → từ đây chết = crash thật
    # initialize PHẢI có result trước khi session/new — bắn liền nhau
    # thì não trả "Invalid request" và SessionId mãi rỗng → prompt kẹt
    $mid = Call-Acp "initialize" @{
        protocolVersion = 1
        clientCapabilities = @{
            fs = @{ readTextFile = $false; writeTextFile = $false }
            terminal = $false
        }
    }
    $r = Wait-AcpReply $mid 30
    if ($r -and $r.result) {
        $mid2 = Call-Acp "session/new" @{ cwd = $WorkDir; mcpServers = @() }
        Wait-AcpReply $mid2 30 | Out-Null
    }
    return $true
}

function Start-Brain {
    # Bật (hoặc đổi) não: giết agent cũ nếu còn sống, spawn theo brain.json
    # rồi bắt tay ACP chuẩn (initialize + session/new).
    $brain = Get-Brain
    # audit-7 ph-05: advisor (não phụ soi card trước khi hiện) chưa port
    # sang .ps1 — cấu hình có trong brain.json thì warn TƯỜNG MINH một
    # lần/boot thay vì mất tính năng im lặng.
    if ($brain.PSObject.Properties["advisor"] -and $brain.advisor) {
        $script:AdvisorConfigured = $true
        if (-not $script:AdvisorWarned) {
            $script:AdvisorWarned = $true
            Push-Event ([ordered]@{ t = "warn"; msg =
                "não phụ advisor chưa hỗ trợ trên Windows — card xin phép " +
                "vẫn hiện bình thường, không có bước soi trước" })
        }
    } else {
        $script:AdvisorConfigured = $false
    }
    Stop-Brain   # giết não cũ — cả hai đường (Process.Kill / Job Object)
    foreach ($sub in @($script:AcpSub, $script:AcpErrSub)) {
        try { if ($sub) { Unregister-Event -SourceIdentifier $sub.SourceIdentifier } } catch {}
    }
    $script:AcpSub = $null; $script:AcpErrSub = $null
    foreach ($s in @($script:AcpIn, $script:AcpOut)) {
        try { if ($s) { $s.Dispose() } } catch {}
    }
    $script:AcpIn = $null; $script:AcpOut = $null; $script:AcpTask = $null
    $script:AcpProc = $null
    $script:SessionId = $null
    # Có cred user hạn chế → spawn trong sandbox (S4); lỗi → về đường
    # thường kèm cảnh báo (degrade về policy-only chứ không kẹt chết)
    $cred = Get-AgentCred
    if ($cred -and (Start-BrainSandboxed $brain $cred)) { return }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $brain.cmd
    $psi.Arguments = [string]::Join(" ", @($brain.args))
    $psi.WorkingDirectory = $WorkDir
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    # stderr PHẢI đọc đều — buffer đầy mà không ai đọc → agent bị khóa chết.
    # ErrorDataReceived đổ vào BrainErrQ → Drain-Queue ghi .logs (parity
    # stderr=PIPE + _stderr_reader bên .py). Đường sandbox: C# AgentSpawn
    # vẫn dup stderr → NUL — khoảng trống đã biết, chưa chạm C#.
    $psi.RedirectStandardError = $true
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.UseShellExecute = $false
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    # env scrub (parity content_guard.scrub_env): não kế thừa TOÀN BỘ env
    # user — `printenv` trong sandbox đọc được OPENAI_API_KEY/AWS đang
    # set. Spawn bằng allowlist; cty truyền thêm qua env-allowlist.json.
    $keep = @("PATH","HOME","USER","USERNAME","LOGNAME","LANG","LC_ALL",
        "LC_CTYPE","TZ","TMPDIR","TEMP","TMP","SHELL","TERM",
        "BRIDGE_TOKEN","BRAIN_TERM","TROLY_DATA",
        "SystemRoot","SystemDrive","WINDIR","APPDATA","LOCALAPPDATA",
        "USERPROFILE","HOMEDRIVE","HOMEPATH","COMSPEC","PATHEXT",
        "ProgramData","ProgramFiles","ProgramFiles(x86)","PSModulePath",
        "NUMBER_OF_PROCESSORS","OS","PROCESSOR_ARCHITECTURE",
        "XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME",
        "XDG_RUNTIME_DIR","DISPLAY","SSH_AUTH_SOCK",
        "DBUS_SESSION_BUS_ADDRESS",
        # proxy vars — cấu hình mạng, máy sau proxy cty cần não lên net
        "HTTP_PROXY","HTTPS_PROXY","NO_PROXY","ALL_PROXY",
        "http_proxy","https_proxy","no_proxy","all_proxy")
    try {
        $exf = Join-Path $WorkDir ".devin\env-allowlist.json"
        if (Test-Path $exf) {
            $exd = Get-Content $exf -Raw | ConvertFrom-Json
            foreach ($k in @($exd.extra)) { $keep += [string]$k }
        }
    } catch {}
    $psi.EnvironmentVariables.Clear()
    $dropped = 0
    foreach ($kv in [System.Environment]::GetEnvironmentVariables().GetEnumerator()) {
        if ($keep -contains $kv.Key -or $kv.Key.StartsWith("TROLY_")) {
            $psi.EnvironmentVariables[$kv.Key] = [string]$kv.Value
        } else { $dropped++ }
    }
    if ($dropped -gt 0) {
        Push-Event ([ordered]@{ t = "env_scrub"; dropped = $dropped })
    }
    $script:AcpProc = New-Object System.Diagnostics.Process
    $script:AcpProc.StartInfo = $psi
    try { $null = $script:AcpProc.Start() } catch {
        # binary não chưa cài → báo UI, bridge vẫn sống để học viên đổi não
        $script:AcpDead = $true
        Push-Event ([ordered]@{ t = "err"; msg = "không chạy được '$($brain.cmd)' — não trợ lý chưa cài. Vào mục Cài đặt đổi sang não khác." })
        return
    }
    $script:AcpDead = $false
    $script:AcpProc.StandardInput.AutoFlush = $true
    $script:AcpSub = Register-ObjectEvent -InputObject $script:AcpProc -EventName OutputDataReceived -MessageData $lineQueue -Action {
        if ($null -ne $EventArgs.Data -and $EventArgs.Data.Trim()) {
            $Event.MessageData.Enqueue($EventArgs.Data.Trim())
        }
    }
    $script:AcpErrSub = Register-ObjectEvent -InputObject $script:AcpProc -EventName ErrorDataReceived -MessageData $script:BrainErrQ -Action {
        if ($null -ne $EventArgs.Data -and $EventArgs.Data.Trim()) {
            $Event.MessageData.Enqueue($EventArgs.Data.Trim())
        }
    }
    $script:AcpProc.BeginOutputReadLine()
    $script:AcpProc.BeginErrorReadLine()
    $script:ExpectDeath = $false   # spawn xong → từ đây chết = crash thật
    $mid = Call-Acp "initialize" @{
        protocolVersion = 1
        clientCapabilities = @{
            fs = @{ readTextFile = $false; writeTextFile = $false }
            terminal = $false
        }
    }
    $r = Wait-AcpReply $mid 30
    if ($r -and $r.result) {
        $mid2 = Call-Acp "session/new" @{ cwd = $WorkDir; mcpServers = @() }
        Wait-AcpReply $mid2 30 | Out-Null
    }
}

function Drain-Queue {
    # stderr não → file + vòng đệm tail cho card dịch (parity _stderr_reader).
    $el = $null
    while ($script:BrainErrQ.TryDequeue([ref]$el)) {
        try { [IO.File]::AppendAllText($BrainErrLogFp, ($el + "`r`n")) } catch {}
        [void]$script:BrainErrTail.Add($el)
        if ($script:BrainErrTail.Count -gt 64) { $script:BrainErrTail.RemoveAt(0) }
    }
    # Đường sandbox: đã có task ReadLineAsync xong chưa → đổ vào queue.
    # EOF (Result=null) hoặc pipe gãy → không đặt task mới; IsAlive trong
    # Test-BrainAlive lo phần phát hiện não chết.
    if ($script:AcpTask -and $script:AcpTask.IsCompleted) {
        try { $l = $script:AcpTask.Result } catch { $l = $null }
        if ($null -ne $l -and $l.Trim()) { $lineQueue.Enqueue($l.Trim()) }
        $script:AcpTask = if ($null -ne $l) {
            $script:AcpOut.ReadLineAsync()
        } else { $null }
        if ($null -eq $l -and -not $script:AcpDead) {
            Push-BrainErrCard   # stdout đóng giữa chừng = não vừa chết
        }
    }
    $line = $null
    while ($lineQueue.TryDequeue([ref]$line)) {
        try { $m = $line | ConvertFrom-Json } catch { continue }
        # Reply của một call đang chờ — ghi trước, vẫn cho các nhánh
        # dưới xử lý tiếp (sessionId, err, done) như thường
        if ($null -ne $m.id -and `
            ($m.PSObject.Properties.Name -contains "result" -or `
             $m.PSObject.Properties.Name -contains "error")) {
            $script:AcpReplies[[string]$m.id] = $m
        }
        # Kết quả của session/new (bất kể id nào)
        if ($null -eq $script:SessionId -and $m.result -and $m.result.sessionId) {
            $script:SessionId = $m.result.sessionId
            Push-Event ([ordered]@{ t = "ready"; sessionId = $script:SessionId })
            continue
        }
        if ($m.error) {
            Push-Event ([ordered]@{ t = "err"; msg = "$($m.error.message)" })
            continue
        }
        # Kết quả cuối của một lượt prompt
        if ($m.id -and $m.result -and ($m.result.PSObject.Properties.Name -contains "stopReason")) {
            Push-Event ([ordered]@{ t = "done" })
            continue
        }
        # Agent hỏi xin phép -> chuyển cho UI
        if ($m.method -eq "session/request_permission") {
            # id do CHÍNH não tự khai: (1) không scalar → hashtable key rác
            # + JSON-RPC reply không khớp; (2) trùng card đang mở → che card
            # local (đọc id qua /api/poll) — bấm "Đồng ý" của học viên thành
            # approval cho tool call của não. Từ chối + báo lỗi cả hai.
            $badId = ($null -eq $m.id) -or `
                ($m.id -isnot [string] -and $m.id -isnot [int] -and $m.id -isnot [long]) -or `
                $script:PermPending.ContainsKey([string]$m.id) -or `
                $script:LocalPending.ContainsKey([string]$m.id)
            if ($badId) {
                try { Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                    error = @{ code = -32602; message = "id không hợp lệ" } }) } catch {}
                continue
            }
            $p = $m.params; $tc = $p.toolCall
            $opts = @()
            $optIds = @()
            foreach ($o in $p.options) {
                $opts += [ordered]@{ optionId = $o.optionId; name = $o.name; kind = $o.kind }
                $optIds += [string]$o.optionId
            }
            # kẹp độ dài title do não gửi — phình thì lọt thẳng vào store
            $ttl = if ($tc.title) { [string]$tc.title } else { "Trợ lý muốn làm một việc" }
            if ($ttl.Length -gt 200) { $ttl = $ttl.Substring(0, 200) }
            # candidates lệnh — parity _perm_candidates: ưu tiên field
            # LỆNH (cmd/command); text/input chứa văn bản bất kỳ, não đặt
            # chuỗi hiền vào đó mà toolCall làm việc khác thì auto-duyệt bừa.
            $cands = @()
            if ($tc.rawInput) {
                foreach ($k in @("cmd","command")) {
                    if ($tc.rawInput.$k -is [string] -and
                        $tc.rawInput.$k.Trim()) {
                        $cands += $tc.rawInput.$k
                    }
                }
            }
            if (-not $cands.Count) { $cands = @($ttl) }
            # Org rules (.devin\rules\*.json) — luật công ty đứng TRƯỚC
            # mọi đường tắt (precedence quy tắc 4 INDEX): deny → trả lỗi
            # cho não + event perm:deny; ask → ép card kèm why, exec-
            # allowlist không được nhảy qua.
            $orgHit = Find-OrgRule $cands
            if ($orgHit -and $orgHit.action -eq "deny") {
                Push-Event ([ordered]@{ t = "perm:deny"; title = $ttl
                                        why = $orgHit.why; rule = $orgHit.id })
                try { Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                    error = @{ code = -32602
                               message = "bị luật công ty cấm: " +
                                   $orgHit.why.Substring(0, [Math]::Min(160, $orgHit.why.Length)) } }) } catch {}
                continue
            }
            # Standing approvals (parity .py — consent-learns ph-02):
            # org rule thắng tuyệt đối + chỉ task.source==user +
            # bind khớp đủ → auto-pass không card, audit via=standing.
            # parity .py: TaskSource (server biết qua /api/prompt body)
            # thắng khai báo não — não tự xưng "user" không được hưởng
            # standing của task beacon/schedule.
            $tsrc = if ($script:TaskSource -ne "user") { $script:TaskSource } `
                    elseif ($tc.source) { [string]$tc.source } `
                    elseif ($m.params.source) { [string]$m.params.source } `
                    else { "user" }
            if (-not $orgHit -and $tsrc -eq "user") {
                    $sbind = Get-PermBind $tc $ttl
                    $srules = @(Get-StandingRules)
                    $srule = Test-StandingMatch $srules $sbind ([string]$tc.kind)
                    if ($null -ne $srule) {
                        $srule.use_count = [int]$srule.use_count + 1
                        try { Save-StandingRules $srules } catch {}
                        $spick = Pick-AllowOption $opts
                        Push-Event ([ordered]@{ t = "perm:auto"; title = $ttl
                            pattern = ("standing:" + $(if ($srule.site) { $srule.site } else { "?" })) })
                        Write-ConsentAudit $m.id "perm" $ttl "standing" 0 `
                            $(if ($null -ne $spick) { "allow:$spick" } else { "standing-no-opt" }) $sbind `
                            $tsrc $script:TaskGrant
                        try {
                            if ($null -ne $spick) {
                                Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                                    result = @{ outcome = @{ outcome = "selected"; optionId = $spick } } })
                            } else {
                                Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                                    error = @{ code = -32602; message = "không có option duyệt" } })
                            }
                        } catch {}
                        continue
                    }
            }
            # Task grants (parity ph-04): nút "Cho phép trong tác vụ
            # này" trên card trước → request cùng key (kind+exe+folder)
            # auto-duyệt ~15', KHÔNG hiện card. Bậc dưới standing,
            # trên exec-allowlist; org rule đã chạy trước.
            $gkey = $null
            if (-not $orgHit) { $gkey = Test-GrantHit $tc $ttl }
            if ($null -ne $gkey) {
                $gpick = Pick-AllowOption $opts
                Push-Event ([ordered]@{ t = "perm:auto"; title = $ttl
                    pattern = ("grant:" + $gkey) })
                Write-ConsentAudit $m.id "perm" $ttl "grant" 0 `
                    $(if ($null -ne $gpick) { "allow:$gpick" } else { "grant-no-opt" }) `
                    (Get-PermBind $tc $ttl) $tsrc $script:TaskGrant
                try {
                    if ($null -ne $gpick) {
                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                            result = @{ outcome = @{ outcome = "selected"; optionId = $gpick } } })
                    } else {
                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                            error = @{ code = -32602; message = "không có option duyệt" } })
                    }
                } catch {}
                continue
            }
            # exec allowlist (parity content_guard): lệnh khớp glob trong
            # .devin/exec-allowlist.json → auto-duyệt không card. Denylist
            # metachar lọc pattern độc (file bị sửa tay). Rule "ask" thì
            # BỎ QUA allowlist — ép card kèm why.
            $alMatched = $null
            if (-not $orgHit) {
            try {
                $alf = Join-Path $WorkDir ".devin\exec-allowlist.json"
                if (Test-Path $alf) {
                    $alPats = @((Get-Content $alf -Raw | ConvertFrom-Json).patterns)
                    foreach ($pat in $alPats) {
                        $pl = ([string]$pat).Trim()
                        if (-not $pl -or $pl.ToLower() -match '[|<>;&`]|(\$\()|sudo|rm |curl|wget|certutil|powershell|bash|python|node |sh |eval') { continue }
                        # pattern phải bắt đầu bằng tên lệnh — `*`/`?` trần
                        # khớp mọi lệnh = tắt gate (parity .py)
                        if ($pl[0] -notmatch '[a-zA-Z0-9._-]') { continue }
                        foreach ($c in $cands) {
                            $cn = ($c -replace '\s+', ' ').Trim()
                            # parity .py — lệnh chứa metachar (chain/
                            # redirect) không auto-duyệt dù khớp glob:
                            # "git status *" cũng nuốt "&& rm -rf ~"
                            if ($cn -match '[|<>;&`]|(\$\()') { continue }
                            if ($cn -like $pl -or $cn -like "$pl *") {
                                $alMatched = $pl; break
                            }
                        }
                        if ($alMatched) { break }
                    }
                }
            } catch {}
            }
            if ($alMatched) {
                $pick = Pick-AllowOption $opts
                Push-Event ([ordered]@{ t = "perm:auto"; title = $ttl; pattern = $alMatched })
                try {
                    if ($null -ne $pick) {
                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                            result = @{ outcome = @{ outcome = "selected"; optionId = $pick } } })
                    } else {
                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id
                            error = @{ code = -32602; message = "không có option duyệt" } })
                    }
                } catch {}
                continue
            }
            if ($script:PermPending.Count -ge $PermMax) { $script:PermPending.Clear() }
            $permTs = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            $script:PermPending[[string]$m.id] = @{
                options = @($optIds) + @("__task_grant__")
                opts = $opts
                title = $ttl
                bind = (Get-PermBind $tc $ttl)
                kind = [string]$tc.kind
                grant_key = (Get-GrantKey $tc $ttl)
                source = $tsrc
                grant = $script:TaskGrant
                ts = $permTs
            }
            $evPerm = [ordered]@{
                t = "perm"; id = $m.id
                title = $ttl
                exp = $permTs + $PermTtl
                # ph-04: nút thứ hai "Cho phép trong tác vụ này" — lựa
                # chọn RIÊNG (audit-3 M1: một cú "Đồng ý" không được
                # biến thành quyền rộng hơn ý định)
                options = @($opts) + @([ordered]@{
                    optionId = "__task_grant__"
                    name = "Cho phép trong tác vụ này"
                    kind = "allow_once" })
            }
            if ($orgHit) { $evPerm.why = $orgHit.why }   # rule "ask": card hiện lý do luật cty
            Push-Event $evPerm
            continue
        }
        if ($m.method -ne "session/update") {
            # Request lạ từ agent (vd: fs/read_text_file, terminal/*) —
            # trả lời lỗi ngay, nếu không agent chờ vô hạn.
            if ($null -ne $m.id -and $m.method) {
                Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $m.id; error = @{ code = -32601; message = "client không hỗ trợ $($m.method)" } })
            }
            continue
        }
        $u = $m.params.update
        $su = $u.sessionUpdate
        if ($su -eq "agent_message_chunk" -and $u.content.text) {
            Push-Event ([ordered]@{ t = "text"; text = $u.content.text })
        } elseif ($su -eq "tool_call") {
            Push-Event ([ordered]@{ t = "tool"; title = (if ($u.title) { $u.title } else { "đang làm việc" }); status = "in_progress" })
        } elseif ($su -eq "tool_call_update" -and ($u.status -eq "completed" -or $u.status -eq "failed")) {
            Push-Event ([ordered]@{ t = "tool"; title = "$($u.title)"; status = $u.status })
        }
    }
}

# ---------- permissions.json + connections.json (Phase 0) ----------
$McDir = Join-Path $WorkDir "workspace"
$PermFp = Join-Path $McDir "permissions.json"
$ConnFp = Join-Path $McDir "connections.json"
$ConfigFp = Join-Path $McDir "config.json"
$SkillPacks = Join-Path $WorkDir ".devin\skill-packs"
$SkillsDir = Join-Path $WorkDir ".devin\skills"
$BotsFp = Join-Path $McDir "bots.json"
$BotMdFp = Join-Path $McDir "bot.md"
$RolesDir = Join-Path $SkillPacks "roles"
$InstallFp = Join-Path $WorkDir ".devin\install-brain.json"
$script:InstallProc = $null     # process install-brain đang chạy (1 cái)
$script:ImportStages = [ordered]@{}  # stage_id -> @{dir;bot;skills} (nhập bot 2 bước; ordered để evict đúng cái cũ nhất — parity dict.pop(next(iter)))
$SkillNameRe = [regex]'^[a-zA-Z0-9_-]{1,64}$'   # parity SKILL_NAME_RE

# Não cài "lén" (install-brain) nằm trong DATA\node hoặc ~\.local\bin —
# prepend vào PATH để spawn + preset installed-check thấy được (parity
# _augment_brain_path bên .py). Gọi lại sau mỗi lần cài xong.
function Add-BrainPath {
    foreach ($d in @((Join-Path $WorkDir "node\bin"),
                    (Join-Path $WorkDir "node"),
                    (Join-Path $env:USERPROFILE ".local\bin"))) {
        if ((Test-Path $d -PathType Container) -and
            (($env:PATH -split ';') -notcontains $d)) {
            $env:PATH = "$d;$env:PATH"
        }
    }
}
Add-BrainPath

function Load-Json($fp, $fallback) {
    try { return Get-Content $fp -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $fallback }
}
# Entry JSON có thể là hashtable (file mới ghi) hoặc PSCustomObject (file
# đã có qua ConvertFrom-Json) — chuẩn hoá về hashtable để so/ghi thống nhất.
function Copy-Props($o) {
    $h = @{}
    if ($null -eq $o) { return $h }
    if ($o -is [hashtable]) { foreach ($k in @($o.Keys)) { $h[$k] = $o[$k] } }
    else { foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = $p.Value } }
    return $h
}
function Save-Json($fp, $obj) {
    # Ghi ra file tạm rồi đổi tên (atomic — crash giữa chừng không corrupt),
    # UTF8 KHÔNG BOM — file có BOM làm json.load() của Python/jq đọc hỏng.
    $json = $obj | ConvertTo-Json -Depth 20
    $tmp = "$fp.tmp"
    [IO.File]::WriteAllText($tmp, $json, [Text.UTF8Encoding]::new($false))
    Move-Item -Force $tmp $fp
}

# ---------- org rules — parity cmd_deny.py (.devin/rules/*.json) ----------
# Luật công ty bridge ép, so trên lệnh thật trước mọi đường tắt
# (precedence quy tắc 4 INDEX). Schema: {"rules":[{id,glob,action,why,
# match,not_match}]} — why BẮT BUỘC, match/not_match là self-test chạy
# lúc load (rule fail ví dụ chính nó → bỏ + báo file:lỗi).
function Test-RuleGlob($glob, $cmd) {
    $c = ([string]$cmd -replace '\s+', ' ').Trim()
    $g = ([string]$glob).Trim()
    return ($g -and ($c -like $g -or $c -like "$g*"))
}
function Get-OrgRules {
    # trả @{rules=@(); errors=@()} — file/rule lỗi không giết bridge
    $rules = @(); $errors = @()
    $d = Join-Path $WorkDir ".devin\rules"
    if (-not (Test-Path $d)) { return @{rules=$rules; errors=$errors} }
    foreach ($fp in (Get-ChildItem $d -Filter *.json | Sort-Object Name | Select-Object -First 20)) {
        $doc = $null
        try { $doc = Get-Content $fp.FullName -Raw -Encoding UTF8 | ConvertFrom-Json } catch {
            $errors += "$($fp.Name): JSON lỗi"; continue
        }
        $raw = $doc.rules
        if ($null -eq $raw) { $errors += "$($fp.Name): thiếu 'rules' list"; continue }
        $i = 0
        foreach ($r in @($raw | Select-Object -First 50)) {
            $i++
            $rid = [string]($r.id); if (-not $rid) { $rid = "#$i" }
            $glob = [string]($r.glob); if (-not $glob) { $glob = [string]($r.pattern) }
            if (-not $glob) { $errors += "$($fp.Name): rule $rid thiếu glob"; continue }
            $action = ([string]($r.action)); if (-not $action) { $action = "deny" }
            $action = $action.ToLower()
            if ($action -notin @("deny","ask")) { $errors += "$($fp.Name): rule $rid action lạ: $action"; continue }
            $why = ([string]($r.why)).Trim()
            if (-not $why) { $errors += "$($fp.Name): rule $rid thiếu why (lý do hiện cho học viên)"; continue }
            # self-test lúc load — ví dụ match phải khớp, not_match không được
            $bad = $false
            foreach ($ex in @($r.match)) {
                if (-not (Test-RuleGlob $glob $ex)) {
                    $errors += "$($fp.Name): rule $rid self-test gãy — '$ex' phải khớp"; $bad = $true; break
                }
            }
            if ($bad) { continue }
            foreach ($ex in @($r.not_match)) {
                if (Test-RuleGlob $glob $ex) {
                    $errors += "$($fp.Name): rule $rid self-test gãy — '$ex' không được khớp"; $bad = $true; break
                }
            }
            if ($bad) { continue }
            $rules += @{ id = $rid.Substring(0, [Math]::Min(60,$rid.Length))
                         glob = $glob.Substring(0, [Math]::Min(200,$glob.Length))
                         action = $action
                         why = $why.Substring(0, [Math]::Min(300,$why.Length)) }
        }
    }
    return @{rules=$rules; errors=$errors}
}
$script:OrgRuleErrsSeen = @{}
function Find-OrgRule($cands) {
    # đọc file mỗi request (admin sửa rule tác dụng ngay); lỗi self-test
    # báo một lần/boot qua event warn — không spam mỗi card (parity .py)
    $loaded = Get-OrgRules
    foreach ($e in $loaded.errors) {
        if (-not $script:OrgRuleErrsSeen.ContainsKey($e)) {
            $script:OrgRuleErrsSeen[$e] = $true
            Push-Event ([ordered]@{ t = "warn"; msg = "luật công ty lỗi: $e" })
        }
    }
    foreach ($r in $loaded.rules) {
        foreach ($c in $cands) {
            if (Test-RuleGlob $r.glob $c) { return $r }
        }
    }
    return $null
}
function Expand-Path($p) {
    $p = [string]$p
    if ($p.StartsWith("~")) { $p = Join-Path $env:USERPROFILE $p.Substring(1).TrimStart('/','\') }
    return $p
}

# ---------- permissions.json: special-path + forward-compat + deny
# (parity path_guard.py — ph-05) ----------
function Resolve-SpecialPath($raw) {
    # Token/prefix trừu tượng resolve ở executor: "home", "tmp",
    # "workspace", "project-roots" — nhận cả dạng "home/.env".
    $s = ([string]$raw).Trim()
    if (-not $s) { return $s }
    $parts = @($s -split '[/\\]' | Where-Object { $_ -ne "" })
    if (-not $parts.Count) { return $s }
    $base = $null
    switch ($parts[0].ToLower()) {
        "home"           { $base = $env:USERPROFILE }
        "tmp"            { $base = [IO.Path]::GetTempPath().TrimEnd('\', '/') }
        "workspace"      { $base = Join-Path $WorkDir "workspace" }
        "project-roots"  { $base = $WorkDir }
    }
    if (-not $base) { return $s }
    if ($parts.Count -gt 1) {
        return Join-Path $base ($parts[1..($parts.Count - 1)] -join '\')
    }
    return $base
}

function Resolve-PermPath($raw) {
    # mọi so sánh path với entry trong permissions.json phải qua đây —
    # entry 'home/.env' khớp được literal (parity _perm_path py)
    return Expand-Path (Resolve-SpecialPath $raw)
}

$script:PermUnknownWarned = $false
function Get-PermEntries {
    # Forward-compat: access/field lạ (schema tương lai) không crash,
    # không ngầm thành allow — gom vào .unknown, warn đúng một lần.
    $q = Load-Json $PermFp @{ folders = @() }
    $entries = @(); $unknown = @()
    foreach ($f in @($q.folders)) {
        $acc = [string]$f.access; $rawp = ([string]$f.path).Trim()
        $extra = @($f.PSObject.Properties.Name | Where-Object {
            $_ -notin @("path", "access", "note", "granted_at", "by") })
        if (($acc -ne "read" -and $acc -ne "read-write" -and
             $acc -ne "deny") -or -not $rawp -or $extra.Count) {
            $unknown += $f; continue
        }
        $entries += @{ path = Resolve-PermPath $rawp
                       access = $acc; raw = $rawp }
    }
    if ($unknown.Count -and -not $script:PermUnknownWarned) {
        $script:PermUnknownWarned = $true
        Push-Event @{ t = "err"; msg = "permissions.json có $($unknown.Count) quyền không hiểu (schema mới hơn?) — đã bỏ qua, không áp" }
    }
    return @{ entries = $entries; unknown = $unknown }
}

function Test-PermDenied($entries, $p) {
    # deny thắng mọi allow — chỉ so một chiều (p nằm TRONG deny);
    # grant folder cha của deny-path vẫn hợp lệ, deny carve ra ở
    # enforcement (parity perm_denied py)
    try {
        $rpl = Resolve-RealPath ([IO.Path]::GetFullPath([string]$p).TrimEnd('\', '/').ToLower())
    } catch { return $true }
    foreach ($e in $entries) {
        if ($e.access -ne "deny") { continue }
        try {
            $d = Resolve-RealPath ([IO.Path]::GetFullPath([string]$e.path).TrimEnd('\', '/').ToLower())
        } catch { continue }
        if ($rpl -eq $d -or $rpl.StartsWith($d + '\')) { return $true }
    }
    return $false
}

function Test-PermWrite($entries, $p) {
    # parity perm_allows_write py (no-llm-macro ph-01): ghi được khi p
    # nằm trong vùng writable sẵn (workspace/, .devin/skills/, .logs/)
    # hoặc dưới entry access=read-write. deny-entry chặn trước.
    if (Test-PermDenied $entries $p) { return $false }
    try {
        $rpl = Resolve-RealPath ([IO.Path]::GetFullPath([string]$p).TrimEnd('\', '/').ToLower())
        $root = [IO.Path]::GetFullPath($WorkDir).TrimEnd('\', '/').ToLower()
    } catch { return $false }
    foreach ($d in @("workspace", ".devin\skills", ".logs")) {
        $w = Join-Path $root $d
        if ($rpl -eq $w -or $rpl.StartsWith($w + '\')) { return $true }
    }
    foreach ($e in $entries) {
        if ($e.access -ne "read-write") { continue }
        try {
            $g = Resolve-RealPath ([IO.Path]::GetFullPath([string]$e.path).TrimEnd('\', '/').ToLower())
        } catch { continue }
        if ($rpl -eq $g -or $rpl.StartsWith($g + '\')) { return $true }
    }
    return $false
}

# ---------- checkpoint + hoàn tác — trust-harness ph-01 ----------
# parity _checkpoint_* bên .py: đầu mỗi lượt chụp vùng-ghi
# (workspace/ + quyền read-write) vào .trash\checkpoints\<turn>\;
# file không đổi → hardlink ckpt trước (FAT32 → copy). Cuối lượt
# diff → event "checkpoint" → nút Hoàn tác; /api/undo trả bản cũ,
# file tạo-mới về .trash\undo-<ts>. Fail-OPEN — hỏng không chặn chat.
$script:CkptRoot = Join-Path $McDir ".trash\checkpoints"
$script:CkptIndexFp = Join-Path $script:CkptRoot "index.json"
$script:CkptKeep = 20            # giữ N checkpoint gần nhất
$script:CkptMaxBytes = 2GB       # tổng checkpoints ≤ 2GB
$script:CkptFileCap = 50MB       # file lớn hơn → bỏ khỏi snapshot
$script:CkptTurnCap = 500MB      # một checkpoint chụp tối đa
$script:CkptSkipDirs = @(".trash", ".logs", "__pycache__", ".git")
$script:CkptEpochTicks = 116444736000000000  # FILETIME(1970-01-01)
# audit-7 ph-03: cap PER-ROOT ngoài workspace/ (parity CKPT_ROOT_* .py)
# — grant RW folder to từng copy file cá nhân vào .trash + chặn prompt.
$script:CkptRootFiles = if ($env:TROLY_CKPT_ROOT_FILES) { [int]$env:TROLY_CKPT_ROOT_FILES } else { 5000 }
$script:CkptRootBytes = if ($env:TROLY_CKPT_ROOT_BYTES) { [long]$env:TROLY_CKPT_ROOT_BYTES } else { 200MB }
# mt trong manifest = ns-từ-epoch — khớp đơn vị st_mtime_ns của .py
# nên manifest chuyển qua lại giữa hai bridge vẫn diff đúng.
function Get-CkptScope {
    # → roots: workspace\ + folder read-write trong permissions
    # (entry "read" não không ghi được → không chụp). Key path đã
    # Resolve-RealPath (lowercase) — Windows phân biệt hoa-thường không.
    $out = @((Resolve-RealPath ([IO.Path]::GetFullPath($McDir).TrimEnd('\','/').ToLower())))
    try {
        $ws = $out[0]
        foreach ($e in (Get-PermEntries).entries) {
            if ($e.access -ne "read-write") { continue }
            try {
                $p = Resolve-RealPath ([IO.Path]::GetFullPath([string]$e.path).TrimEnd('\','/').ToLower())
            } catch { continue }
            if ($p -eq $ws -or $p.StartsWith($ws + '\')) { continue }
            $out += $p
        }
    } catch {}
    return $out
}
function Get-CkptWalk($root) {
    # → hashtable realpath → @(size, mt_ns) file thường trong MỘT root.
    # Duyệt tay để prune skip-dir + bỏ reparse point (symlink/junction
    # KHÔNG đi theo — parity lstat + S_ISREG của .py).
    $files = @{}
    if (-not (Test-Path -LiteralPath $root -PathType Container)) { return $files }
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($root)
    while ($stack.Count) {
        $dir = $stack.Pop()
        try {
            $items = @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction Stop)
        } catch { continue }
        foreach ($it in $items) {
            if ($it.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            if ($it.PSIsContainer) {
                if ($script:CkptSkipDirs -contains $it.Name) { continue }
                $stack.Push($it.FullName); continue
            }
            $mt = ($it.LastWriteTimeUtc.ToFileTimeUtc() - $script:CkptEpochTicks) * 100
            $files[(Resolve-RealPath ([IO.Path]::GetFullPath($it.FullName).TrimEnd('\','/').ToLower()))] = @([long]$it.Length, [long]$mt)
        }
    }
    return $files
}
function Get-CkptProbe($root) {
    # → @(files, bytes) đếm nhanh — DỪNG SỚM khi vượt cap: chỉ cần biết
    # "quá lớn không" (cảnh báo grant RW + quyết skip root), không walk
    # hết folder triệu file (parity _ckpt_probe .py, audit-7 ph-03).
    $nf = 0L; $nb = 0L
    if (-not (Test-Path -LiteralPath $root -PathType Container)) { return @($nf, $nb) }
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($root)
    while ($stack.Count) {
        $dir = $stack.Pop()
        try {
            $items = @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction Stop)
        } catch { continue }
        foreach ($it in $items) {
            if ($it.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            if ($it.PSIsContainer) {
                if ($script:CkptSkipDirs -contains $it.Name) { continue }
                $stack.Push($it.FullName); continue
            }
            $nf++; $nb += [long]$it.Length
        }
        if ($nf -gt $script:CkptRootFiles -or $nb -gt $script:CkptRootBytes) {
            return @($nf, $nb)
        }
    }
    return @($nf, $nb)
}
function Get-CkptScan {
    # → @($files, $skipped_roots): root ngoài workspace\ vượt cap bị bỏ
    # NGUYÊN CỤM (đếm rẻ trước, không copy — parity _ckpt_scan .py).
    # workspace\ (root đầu) không cap. Chỉ Invoke-CkptBegin gọi —
    # Invoke-CkptEnd quét theo skipped_roots của manifest (diff theo
    # đúng quyết định lúc chụp, không áp cap hiện tại).
    $files = @{}; $skipped = @()
    $roots = @(Get-CkptScope)
    for ($i = 0; $i -lt $roots.Count; $i++) {
        $root = $roots[$i]
        if ($i -gt 0) {
            $st = Get-CkptProbe $root
            if ($st[0] -gt $script:CkptRootFiles -or $st[1] -gt $script:CkptRootBytes) {
                $skipped += [ordered]@{
                    path = $root; est_files = $st[0]; est_bytes = $st[1]
                    why = "folder quá lớn — không có Hoàn tác cho file trong đó" }
                continue
            }
        }
        foreach ($kv in (Get-CkptWalk $root).GetEnumerator()) {
            $files[$kv.Key] = $kv.Value
        }
    }
    return @($files, $skipped)
}
function Get-CkptIndex {
    # entry chuẩn hoá về hashtable (Copy-Props) để caller gán field
    # trực tiếp — PSCustomObject thiếu prop sẽ lỗi khi gán.
    $d = Load-Json $script:CkptIndexFp $null
    $turns = @()
    if ($d -and $d.turns) { foreach ($t in @($d.turns)) { $turns += (Copy-Props $t) } }
    return @{ turns = $turns }
}
function Save-CkptIndex($idx) {
    New-Item -ItemType Directory -Force $script:CkptRoot | Out-Null
    Save-Json $script:CkptIndexFp $idx   # atomic + UTF8-no-BOM
}
function Get-CkptPrevManifest {
    # → @($cdir, $files_hashtable) checkpoint mới nhất — hardlink
    # incremental (parity _ckpt_prev_manifest).
    $idx = Get-CkptIndex
    $turns = @($idx.turns)
    for ($i = $turns.Count - 1; $i -ge 0; $i--) {
        $cdir = Join-Path $script:CkptRoot ([string]$turns[$i].turn)
        $m = Load-Json (Join-Path $cdir "manifest.json") $null
        if ($m -and $m.files) {
            $files = @{}
            foreach ($p in $m.files.PSObject.Properties) { $files[$p.Name] = $p.Value }
            return @($cdir, $files)
        }
    }
    return @($null, @{})
}
function Invoke-CkptPrune {
    # parity _ckpt_prune — FIFO: giữ CkptKeep mới nhất + tổng ≤
    # CkptMaxBytes (không có cap = tự tạo lỗi đầy đĩa).
    $idx = Get-CkptIndex
    $turns = [System.Collections.ArrayList]@($idx.turns)
    $sizes = @{}
    foreach ($t in $turns) {
        $m = Load-Json (Join-Path $script:CkptRoot ([string]$t.turn) "manifest.json") $null
        $s = 0L
        if ($m -and $m.files) {
            foreach ($p in $m.files.PSObject.Properties) { $s += [long]$p.Value.size }
        }
        $sizes[[string]$t.turn] = $s
    }
    $drop = @()
    while (($turns.Count - $drop.Count) -gt $script:CkptKeep -or
           ((@($turns | Where-Object { $drop -notcontains $_ } |
               ForEach-Object { $sizes[[string]$_.turn] }) |
               Measure-Object -Sum).Sum -gt $script:CkptMaxBytes -and
            ($turns.Count - $drop.Count) -gt 1)) {
        $drop += $turns[$drop.Count]
        if ($drop.Count -ge $turns.Count) { break }
    }
    foreach ($t in $drop) {
        Remove-Item -Recurse -Force -LiteralPath `
            (Join-Path $script:CkptRoot ([string]$t.turn)) `
            -ErrorAction SilentlyContinue
        $turns.Remove($t)
    }
    if ($drop.Count) { Save-CkptIndex @{ turns = @($turns) } }
}
function Invoke-CkptBegin($rid) {
    # parity _checkpoint_begin — gọi TRƯỚC forward prompt (đồng bộ,
    # cùng handler). File >cap/cap-turn vượt → vào skipped, không im
    # lặng. Loop đơn luồng nên không cần lock như _ckpt_lock bên .py.
    try {
        $sc = Get-CkptScan; $cur = $sc[0]; $skRoots = $sc[1]
        $cdir = Join-Path $script:CkptRoot ([string]$rid)
        $pv = Get-CkptPrevManifest; $prevDir = $pv[0]; $prevFiles = $pv[1]
        $files = @{}; $skipped = @()
        foreach ($sr in @($skRoots)) {
            Push-Event ([ordered]@{ t = "warn"; msg =
                ("folder " + $(if ($n2 = Split-Path $sr.path -Leaf) { $n2 } else { $sr.path }) +
                 " quá lớn nên lượt này không có Hoàn tác cho file trong đó — " +
                 "thu hẹp quyền hoặc bỏ qua nếu không cần") })
        }
        $total = 0L; $n = 0
        foreach ($kv in $cur.GetEnumerator()) {
            $src = $kv.Key; $size = [long]$kv.Value[0]; $mt = [long]$kv.Value[1]
            if ($size -gt $script:CkptFileCap) {
                $skipped += @{ path = $src; why = "file >50MB — không chụp" }
                continue
            }
            if ($total + $size -gt $script:CkptTurnCap) {
                $skipped += @{ path = $src; why = "checkpoint đầy >500MB" }
                continue
            }
            $ck = "f/$n"; $n++
            $dst = Join-Path $cdir ($ck -replace '/', '\')
            New-Item -ItemType Directory -Force (Split-Path $dst -Parent) | Out-Null
            $linked = $false
            $old = $prevFiles[$src]
            if ($old -and $prevDir -and [long]$old.size -eq $size -and `
                [long]$old.mt -eq $mt) {
                try {
                    New-Item -ItemType HardLink -Path $dst -ErrorAction Stop `
                        -Target (Join-Path $prevDir ([string]$old.ck -replace '/', '\')) | Out-Null
                    $linked = $true
                } catch {}
            }
            if (-not $linked) {
                Copy-Item -LiteralPath $src -Destination $dst -Force
                # parity copy2 — giữ mtime nguồn
                try { (Get-Item -LiteralPath $dst).LastWriteTimeUtc = (Get-Item -LiteralPath $src).LastWriteTimeUtc } catch {}
            }
            $files[$src] = @{ ck = $ck; size = $size; mt = $mt }
            $total += $size
        }
        Save-Json (Join-Path $cdir "manifest.json") ([ordered]@{
            turn = $rid
            ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            files = $files; skipped = $skipped
            skipped_roots = @($skRoots) })
        $idx = Get-CkptIndex
        $idx.turns += [ordered]@{
            turn = $rid; ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            used = $false; changed = @(); created = @(); deleted = @()
            skipped = @($skipped | ForEach-Object { $_.path })
            skipped_roots = @($skRoots | ForEach-Object { $_.path }) }
        Save-CkptIndex $idx
        Invoke-CkptPrune
    } catch {}   # fail-open — checkpoint hỏng không chặn chat
}
function Invoke-CkptEnd($rid) {
    # parity _checkpoint_end — so cây file ↔ manifest <rid> → index +
    # event "checkpoint" (UI chỉ render nút Hoàn tác khi có event).
    try {
        $cdir = Join-Path $script:CkptRoot ([string]$rid)
        $m = Load-Json (Join-Path $cdir "manifest.json") $null
        if (-not $m -or -not $m.files) { return }
        $old = @{}
        foreach ($p in $m.files.PSObject.Properties) { $old[$p.Name] = $p.Value }
        # diff theo đúng quyết định lúc begin (parity .py): chỉ loại
        # root nằm trong skipped_roots của manifest — KHÔNG áp cap lúc
        # end: root skip rồi nhỏ lại báo "created" ma (undo move file
        # thật vào trash), root phình to sau begin mà bỏ khỏi scan là
        # báo "deleted" ma (undo đè bản cũ lên file mới).
        $manSkip = @{}
        foreach ($sr in @($m.skipped_roots)) {
            # manifest chuẩn ghi dict {path,...}; path thuần (bản cũ/
            # sửa tay) vẫn đọc được.
            $rp = if ($sr -is [string]) { $sr } else { [string]$sr.path }
            if ($rp) { $manSkip[$rp] = $true }
        }
        $cur = @{}
        $roots = @(Get-CkptScope)
        for ($i = 0; $i -lt $roots.Count; $i++) {
            if ($i -gt 0 -and $manSkip.ContainsKey($roots[$i])) { continue }
            foreach ($kv in (Get-CkptWalk $roots[$i]).GetEnumerator()) {
                $cur[$kv.Key] = $kv.Value
            }
        }
        $changed = @(); $created = @(); $deleted = @()
        foreach ($kv in $cur.GetEnumerator()) {
            $p = $kv.Key
            if ($old.ContainsKey($p)) {
                if ([long]$old[$p].size -ne [long]$kv.Value[0] -or `
                    [long]$old[$p].mt -ne [long]$kv.Value[1]) { $changed += $p }
            } else { $created += $p }
        }
        foreach ($p in @($old.Keys)) {
            if (-not $cur.ContainsKey($p)) { $deleted += $p }
        }
        $changed = @($changed | Sort-Object)
        $created = @($created | Sort-Object)
        $deleted = @($deleted | Sort-Object)
        $idx = Get-CkptIndex
        foreach ($t in $idx.turns) {
            if ([string]$t.turn -eq [string]$rid) {
                $t.changed = $changed; $t.created = $created
                $t.deleted = $deleted; break
            }
        }
        Save-CkptIndex $idx
        $n = $changed.Count + $created.Count + $deleted.Count
        if ($n) {
            $ev = [ordered]@{
                t = "checkpoint"; turn = $rid; n = $n
                changed = @($changed | Select-Object -First 50)
                created = @($created | Select-Object -First 50)
                deleted = @($deleted | Select-Object -First 50) }
            if ($m.skipped_roots -and @($m.skipped_roots).Count) {
                $ev["partial"] = $true   # UI gắn nhãn Hoàn tác một phần
            }
            Push-Event $ev
        }
    } catch {}   # diff hỏng → chỉ mất nút Hoàn tác, không chặn chat
}
function Invoke-CkptUndo($turn) {
    # parity _checkpoint_undo — trả @($body, $status). File sửa/xoá
    # → trả bản cũ; file tạo-mới → move vào .trash\undo-<ts>\.
    $cdir = Join-Path $script:CkptRoot ([string]$turn)
    $m = Load-Json (Join-Path $cdir "manifest.json") $null
    if (-not $m) { return @(@{ err = "không thấy checkpoint của việc đó" }, 404) }
    $idx = Get-CkptIndex
    $ent = $null
    foreach ($t in $idx.turns) {
        if ([string]$t.turn -eq [string]$turn) { $ent = $t; break }
    }
    if ($null -eq $ent) {
        return @(@{ err = "checkpoint đã bị dọn (quá 20 việc gần nhất)" }, 404)
    }
    if ($ent.used) { return @(@{ err = "việc này đã hoàn tác rồi" }, 409) }
    $ent.used = $true                  # đánh dấu trước — undo 2 lần
    Save-CkptIndex $idx                # không trả đè file sửa tay
    $restored = @(); $removedNew = @(); $failed = @()
    $undir = Join-Path $McDir (".trash\undo-" + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds())
    $old = @{}
    foreach ($p in $m.files.PSObject.Properties) { $old[$p.Name] = $p.Value }
    foreach ($p in (@($ent.changed) + @($ent.deleted))) {
        $src = Join-Path $cdir ([string]$old[$p].ck -replace '/', '\')
        try {
            $par = Split-Path $p -Parent
            if ($par) { New-Item -ItemType Directory -Force $par -ErrorAction Stop | Out-Null }
            Copy-Item -LiteralPath $src -Destination $p -Force -ErrorAction Stop
            try { (Get-Item -LiteralPath $p).LastWriteTimeUtc = (Get-Item -LiteralPath $src).LastWriteTimeUtc } catch {}
            $restored += $p
        } catch { $failed += $p }
    }
    foreach ($p in @($ent.created)) {
        try {
            New-Item -ItemType Directory -Force $undir -ErrorAction Stop | Out-Null
            $leaf = Split-Path $p -Leaf
            $dst = Join-Path $undir $leaf
            $i = 2
            while (Test-Path -LiteralPath $dst) {
                $dst = Join-Path $undir "$leaf-$i"; $i++
            }
            Move-Item -LiteralPath $p -Destination $dst -ErrorAction Stop
            $removedNew += $p
        } catch { $failed += $p }
    }
    $skipped = @(@($m.skipped) | ForEach-Object { $_.path }) + $failed
    return @(@{ ok = $true; restored = $restored
                removed_new = $removedNew; skipped = $skipped }, 200)
}

# ---------- repeat-suggest (no-llm-macro ph-02) — parity _repeat_*
# bên .py. KHÁC NGUỒN ĐẾM: .py đọc tail chat-history.jsonl (30 ngày),
# ps1 không ghi history file → đếm trên EventStore trong RAM (cửa sổ
# = session hiện tại, restart bridge thì đếm lại từ đầu — spec cho
# phép, stats mất không sao). Dismissed persist .logs\repeat-dismissed
# .json — file chung nên đổi bridge không mất.
$script:RepeatFp = Join-Path $WorkDir ".logs\repeat-dismissed.json"
$script:RepeatMin = 3
$script:RepeatDays = 30

function Get-RepeatKey($text) {
    # parity _repeat_key: lowercase + bỏ quoted/path/số — giữ động từ
    # + skill-name + loại file (normalize quá tay gom hết về 1 key).
    $t = ([string]$text).ToLower() -replace '\s+', ' '
    $t = $t -replace '["''][^"'']*["'']', ' '
    $t = $t -replace '(?:[A-Za-z]:[\\/]|~[\\/]|\.{1,2}[\\/]|/)?[\w.\-]+(?:[\\/][\w.\-]+)+', ' '
    $t = $t -replace '\b\d[\d.,:]*\b', ' '
    return ($t -replace '\s+', ' ').Trim()
}

function Get-RepeatSkillNames {
    # parity _repeat_skill_names — tên skill/command đã có: .devin\
    # skills + skill-packs\*\* + manifest recipes. Prompt gọi lệnh
    # có sẵn không phải việc-lặp-cần-lưu.
    $names = @{}
    try {
        foreach ($d in (Get-ChildItem $SkillsDir -Directory -ErrorAction Stop)) {
            if (-not $d.Name.StartsWith(".")) { $names[$d.Name] = $true }
        }
    } catch {}
    try {
        foreach ($lg in (Get-ChildItem $SkillPacks -Directory -ErrorAction Stop)) {
            foreach ($d in (Get-ChildItem $lg.FullName -Directory -ErrorAction Stop)) {
                $names[$d.Name] = $true
            }
        }
    } catch {}
    $mf = Load-Json (Join-Path $McDir "manifest.json") $null
    if ($mf -and $mf.recipes) {
        foreach ($c in @($mf.recipes)) {
            $cmd = ([string]$c.command).TrimStart('/')
            if ($cmd) { $names[$cmd] = $true }
        }
    }
    return $names
}

function Get-RepeatStats {
    # parity _repeat_stats — → top 3 @{key,count,sample_prompt,kind}.
    # Lọc: dismissed + prompt gọi skill đã có + prompt của chính flow
    # tao-cong-cu (không gợi ý "lưu công cụ lưu công cụ").
    $counts = @{}
    $cutoff = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - ($script:RepeatDays * 86400)
    foreach ($ev in @($script:EventStore)) {
        $ts = $ev["ts"]
        if ($ts -and [long]$ts -lt $cutoff) { continue }
        if ($ev.t -eq "wf_run" -and $ev.wf) {
            $k = "wf:" + [string]$ev.wf
            $sample = if ($ev.title) { [string]$ev.title } else { [string]$ev.wf }
        } elseif ($ev.t -eq "user_msg") {
            $txt = [string]$ev.text
            $low = $txt.ToLower()
            if ($low.Contains("tao-cong-cu") -or $low.Contains("create-tool")) { continue }
            $k = Get-RepeatKey $txt
            $sample = $txt.Trim(); if ($sample.Length -gt 80) { $sample = $sample.Substring(0,80) }
        } else { continue }
        if (-not $k) { continue }
        if (-not $counts.ContainsKey($k)) { $counts[$k] = @(0, $sample) }
        $counts[$k][0] += 1
    }
    $dismissed = @{}
    $d = Load-Json $script:RepeatFp $null
    if ($d) { foreach ($p in $d.PSObject.Properties) { $dismissed[$p.Name] = $true } }
    $skills = Get-RepeatSkillNames
    $out = @()
    foreach ($k in @($counts.Keys)) {
        $n = $counts[$k][0]
        if ($n -lt $script:RepeatMin -or $dismissed.ContainsKey($k)) { continue }
        $toks = @($k -split ' ' | Where-Object { $_ })
        $isSkill = $false
        foreach ($w in @($toks | Select-Object -First 2)) {
            if ($skills.ContainsKey($w.TrimStart('/'))) { $isSkill = $true; break }
        }
        if ($isSkill) { continue }
        $out += @{ key = $k; count = $n; sample_prompt = $counts[$k][1]
                   kind = $(if ($k.StartsWith("wf:")) { "workflow" } else { "prompt" }) }
    }
    $out = @($out | Sort-Object { -$_.count } | Select-Object -First 3)
    return $out
}

function Invoke-RepeatDismiss($key) {
    # parity _repeat_dismiss — cap 200 key, giữ 100 mới nhất.
    $d = @{}
    $cur = Load-Json $script:RepeatFp $null
    if ($cur) { foreach ($p in $cur.PSObject.Properties) { $d[$p.Name] = $true } }
    $d[[string]$key] = $true
    if ($d.Count -gt 200) {
        $keep = @($d.Keys | Select-Object -Last 100)
        $nd = @{}; foreach ($k in $keep) { $nd[$k] = $true }
        $d = $nd
    }
    Save-Json $script:RepeatFp $d
}

function Get-ToolInterp {
    # parity _tool_interp py: bundle portable -> .venv -> he thong
    foreach ($c in @((Join-Path $WorkDir "python\python.exe"),
                     (Join-Path $WorkDir ".venv\Scripts\python.exe"),
                     (Join-Path $WorkDir ".venv\bin\python"))) {
        if (Test-Path $c) { return $c }
    }
    foreach ($c in @("py.exe", "python.exe", "python3.exe", "python3")) {
        $p = Get-Command $c -ErrorAction SilentlyContinue
        if ($p) { return $p.Source }
    }
    return $null
}

# ---------- bots.json + nhập bot từ file (parity _g_bots/_h_bot/
# stage_bot_bundle/confirm_bot_bundle bên chat-bridge.py — audit-6 F5) ----------
function Get-SlugId($s) {
    # slug_id .py: NFKD tách dấu → bỏ ký tự đấu → đ→d → [^a-z0-9]→"-" —
    # id bot đi vào JSON/file nên phải thuần ASCII.
    $t = ([string]$s).Normalize([Text.NormalizationForm]::FormKD)
    $sb = New-Object Text.StringBuilder
    foreach ($c in $t.ToCharArray()) {
        if ([Globalization.CharUnicodeInfo]::GetUnicodeCategory($c) -ne
            [Globalization.UnicodeCategory]::NonSpacingMark) {
            [void]$sb.Append($c)
        }
    }
    $t = $sb.ToString() -replace 'đ','d' -replace 'Đ','D'
    $t = ($t -replace '[^a-zA-Z0-9]+','-').Trim('-').ToLower()
    if ($t) { return $t } else { return "bot" }
}
function Get-RoleTemplates {
    if (-not (Test-Path $RolesDir -PathType Container)) { return @() }
    $out = @()
    foreach ($f in (Get-ChildItem $RolesDir -Filter *.json | Sort-Object Name)) {
        $t = Load-Json $f.FullName $null
        if ($t -and $t.id) { $out += $t }
    }
    return $out
}
function Get-CleanRecipes($raw) {
    # parity _clean_recipes: chuẩn hoá về {command, meaning} + kẹp số
    # lượng/độ dài — bot do agent tạo/import nhồi payload phình bots.json.
    $out = @(); $n = 0
    foreach ($r0 in @($raw)) {
        if ($n -ge 20) { break }
        $r = Copy-Props $r0
        if (-not $r.ContainsKey("command")) { continue }
        $c = [string]$r["command"]; $m = [string]$r["meaning"]
        if ($c.Length -gt 60) { $c = $c.Substring(0,60) }
        if ($m.Length -gt 120) { $m = $m.Substring(0,120) }
        $out += @{ command = $c; meaning = $m }; $n++
    }
    return $out
}
function Write-BotMd($bot) {
    $cfg = Load-Json $ConfigFp @{}
    $lang = "vi"; if ($cfg -and $cfg.language) { $lang = [string]$cfg.language }
    $bh = Copy-Props $bot
    $ins = $bh["instructions"]
    if ($null -ne $ins -and $ins -isnot [string]) {
        $ih = Copy-Props $ins
        $ins = ""
        if ($ih[$lang]) { $ins = [string]$ih[$lang] }
        elseif ($ih["vi"]) { $ins = [string]$ih["vi"] }
    }
    if ($null -eq $ins) { $ins = "" }
    New-Item -ItemType Directory -Force -Path $McDir | Out-Null
    [IO.File]::WriteAllText($BotMdFp,
        ("# Trợ lý đang làm việc: " + [string]$bh["name"] + " (" +
         [string]$bh["role"] + ")`n`n" + $ins +
         "`n`n_Mọi luật an toàn trong AGENTS.md đứng trên file này._`n"),
        [Text.UTF8Encoding]::new($false))
}
function Enable-Bot($bot) {
    # parity activate_bot: cài skill còn thiếu + ghi bot.md + gộp recipes
    # vào manifest. Trả list tên skill không cài được (để báo học viên).
    $cfg = Load-Json $ConfigFp @{}
    $lang = "vi"; if ($cfg -and $cfg.language) { $lang = [string]$cfg.language }
    $smh = Copy-Props (Load-Json (Join-Path $SkillPacks "skill-map.json") @{})
    $bh = Copy-Props $bot
    $missing = @()
    New-Item -ItemType Directory -Force -Path $SkillsDir | Out-Null
    foreach ($s0 in @($bh["skills"])) {
        if ($null -eq $s0) { continue }
        $s = [string]$s0
        if ($lang -eq "en") {
            if (-not $smh.ContainsKey($s)) { $missing += $s; continue }
            $name = [string]$smh[$s]
        } else { $name = $s }
        # Tên skill đi thẳng vào đường dẫn — "..", "/", "\" coi như không
        # cài được, tuyệt đối không join (bots.json là đầu vào không tin).
        if (-not $SkillNameRe.IsMatch($name)) { $missing += $name; continue }
        $dst = Join-Path $SkillsDir $name
        $src = Join-Path $SkillPacks "$lang\$name"
        if (Test-Path $dst -PathType Container) { continue }
        if (Test-Path $src -PathType Container) {
            Copy-Item $src $dst -Recurse
        } else { $missing += $name }
    }
    Write-BotMd $bot
    $mf = Join-Path $McDir "manifest.json"
    $mh = Copy-Props (Load-Json $mf @{})
    $rec = @(); if ($mh["recipes"]) { $rec = @($mh["recipes"]) }
    $have = @{}
    foreach ($r0 in $rec) {
        $rh = Copy-Props $r0
        if ($rh["command"]) { $have[[string]$rh["command"]] = $true }
    }
    foreach ($r0 in @($bh["recipes"])) {
        $rh = Copy-Props $r0
        if ($rh["command"] -and -not $have.ContainsKey([string]$rh["command"])) {
            $rec += $r0
        }
    }
    $mh["recipes"] = $rec
    Save-Json $mf $mh
    return $missing
}
function Disable-Bot {
    try { Remove-Item $BotMdFp -Force -ErrorAction Stop } catch {}
}
function Merge-CommunityPack {
    # parity _merge_community_pack: merge skill-packs\community vào
    # .devin\skills — CHỈ THÊM, không đè skill tự tạo; recipes cộng đồng
    # append vào manifest theo command chưa có. Idempotent. Trả số thêm.
    $com = Join-Path $SkillPacks "community"
    if (-not (Test-Path $com -PathType Container)) { return 0 }
    $added = 0
    foreach ($d in @(Get-ChildItem $com -Directory)) {
        $dst = Join-Path $SkillsDir $d.Name
        if (-not (Test-Path $dst)) {
            Copy-Item $d.FullName $dst -Recurse; $added++
        }
    }
    $rec = Load-Json (Join-Path $SkillPacks "recipes\community.json") @{}
    if ($rec -and $rec.recipes) {
        $mf = Join-Path $McDir "manifest.json"
        try {
            $mh = Copy-Props (Load-Json $mf @{})
            $have = @{}
            foreach ($r0 in @($mh["recipes"])) {
                $rh = Copy-Props $r0
                if ($rh["command"]) { $have[[string]$rh["command"]] = $true }
            }
            $new = @($rec.recipes | Where-Object {
                $_.command -and -not $have.ContainsKey([string]$_.command) })
            if ($new.Count -gt 0) {
                $cur = @(); if ($mh["recipes"]) { $cur = @($mh["recipes"]) }
                $mh["recipes"] = $cur + $new
                Save-Json $mf $mh
            }
        } catch {}
    }
    return $added
}
function Stage-BotBundle($b64) {
    # parity stage_bot_bundle: bung zip base64 vào temp → @{preview}/@{err}.
    # Chỉ nhận bot.json / README.txt / skills/<tên>/... — chống zip-slip.
    Add-Type -AssemblyName System.IO.Compression
    try {
        $raw = [Convert]::FromBase64String([string]$b64)
        $ms = New-Object IO.MemoryStream (,$raw)
        $zf = New-Object IO.Compression.ZipArchive($ms, [IO.Compression.ZipArchiveMode]::Read)
    } catch {
        return @{ err = "file không đọc được — có phải file trợ lý (.zip) không?" }
    }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("troly-bot-" + [guid]::NewGuid().ToString("N").Substring(0,8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $skills = @(); $bot = $null; $total = 0; $err = $null
    try {
        foreach ($m in $zf.Entries) {
            $parts = @($m.FullName -replace '\\','/' -split '/' |
                       Where-Object { $_ -ne '' -and $_ -ne '.' })
            if (-not $m.Name -or $parts.Count -eq 0 -or
                $parts -contains '..' -or $parts[0] -eq '__MACOSX') { continue }
            $total += $m.Length
            if ($total -gt 64MB) {   # zip bomb — 8MB nén bung ra rất lớn
                $err = "file bung ra quá lớn — không nhập được"; break
            }
            $rel = $parts -join '/'
            if ($rel -eq 'bot.json') {
                try {
                    $rd = New-Object IO.StreamReader($m.Open(), [Text.Encoding]::UTF8)
                    $bot = ($rd.ReadToEnd() | ConvertFrom-Json)
                    $rd.Close()
                } catch { $err = "bot.json trong file hỏng — file này không dùng được"; break }
            } elseif ($rel -eq 'README.txt' -or
                      ($parts[0] -eq 'skills' -and $parts.Count -gt 1)) {
                $dst = Join-Path $tmp ($parts -join '\')
                New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
                $src = $m.Open(); $fs = [IO.File]::Create($dst)
                $src.CopyTo($fs); $fs.Close(); $src.Close()
                if ($parts[0] -eq 'skills' -and $parts.Count -ge 3) {
                    $skills += $parts[1]   # skills/<dir>/<file> — dir là tên skill
                }
            }
        }
    } finally { $zf.Dispose(); $ms.Dispose() }
    if ($err) {
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
        return @{ err = $err }
    }
    if (-not $bot -or -not $bot.name) {
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
        return @{ err = "file này thiếu bot.json — không phải file trợ lý" }
    }
    # preview không xác nhận thì stage nằm mãi trong RAM + temp — giữ tối
    # đa 10 stage, đuổi cái cũ nhất kèm dọn temp (parity .py)
    while ($script:ImportStages.Count -ge 10) {
        $oldKey = @($script:ImportStages.Keys)[0]
        Remove-Item $script:ImportStages[$oldKey].dir -Recurse -Force `
            -ErrorAction SilentlyContinue
        $script:ImportStages.Remove($oldKey)
    }
    $sid = Get-CsHex 6
    $bundled = @($skills | Sort-Object -Unique)
    $script:ImportStages[$sid] = @{ dir = $tmp; bot = $bot; skills = $bundled }
    return @{ ok = $true; preview = @{
        stage = $sid; name = $bot.name; avatar = $bot.avatar
        role = $bot.role; instructions = $bot.instructions
        skills = @($bot.skills | Where-Object { $null -ne $_ })
        needs = @($bot.needs | Where-Object { $null -ne $_ })
        bundled = $bundled } }
}
function Confirm-BotBundle($sid) {
    # parity confirm_bot_bundle: cài skill kèm zip (không đè) + thêm bot
    # vào bots.json. KHÔNG tự activate. Trả $null khi ok / chuỗi lỗi.
    if (-not $script:ImportStages.Contains($sid)) {
        return "hết hạn rồi — nhập lại file nhé"
    }
    $st = $script:ImportStages[$sid]
    $script:ImportStages.Remove($sid)
    try {
        New-Item -ItemType Directory -Force -Path $SkillsDir | Out-Null
        foreach ($s in @($st.skills)) {
            if (-not $SkillNameRe.IsMatch([string]$s)) { continue }
            $src = Join-Path $st.dir "skills\$s"
            $dst = Join-Path $SkillsDir $s
            if ((Test-Path $src -PathType Container) -and
                -not (Test-Path $dst)) { Copy-Item $src $dst -Recurse }
        }
        # chỉ giữ đúng field schema + kẹp độ dài — id do file gửi bị bỏ
        $raw = Copy-Props $st.bot
        $skl = @()
        foreach ($s0 in @($raw["skills"])) {
            if ($null -eq $s0) { continue }
            $s = [string]$s0
            if ($SkillNameRe.IsMatch($s)) { $skl += $s }
        }
        $nd = @()
        foreach ($n0 in @($raw["needs"])) {
            if ($null -eq $n0) { continue }
            $nn = [string]$n0
            if ($nn.Length -gt 40) { $nn = $nn.Substring(0,40) }
            $nd += $nn
        }
        $ins = $raw["instructions"]
        if ($ins -is [string]) {
            if ($ins.Length -gt 2000) { $ins = $ins.Substring(0,2000) }
        } elseif ($ins) {
            # dict {vi,en} cũng phải kẹp — trước chỉ str bị cắt, dict trôi
            # → bot.md khổng lồ nhồi prompt mỗi phiên (parity .py)
            $ih = Copy-Props $ins; $ins2 = @{}
            foreach ($k in @("vi","en")) {
                if ($ih[$k]) {
                    $v = [string]$ih[$k]
                    if ($v.Length -gt 2000) { $v = $v.Substring(0,2000) }
                    $ins2[$k] = $v
                }
            }
            $ins = $ins2
        } else { $ins = "" }
        $name = ([string]$raw["name"]).Trim()
        if ($name.Length -gt 60) { $name = $name.Substring(0,60) }
        $av = [string]$raw["avatar"]; if ($av.Length -gt 8) { $av = $av.Substring(0,8) }
        $role = ([string]$raw["role"]).Trim()
        if ($role.Length -gt 40) { $role = $role.Substring(0,40) }
        $bot = @{ name = $name; avatar = $av; role = $role; skills = $skl
                  needs = $nd; recipes = (Get-CleanRecipes $raw["recipes"])
                  instructions = $ins; triggers = @() }
        $bh = Copy-Props (Load-Json $BotsFp @{ active = $null; bots = @() })
        if (-not $bh["bots"]) { $bh["bots"] = @() }
        $bid = Get-SlugId $name; $base = $bid; $n = 2
        while (@($bh["bots"]) | Where-Object { $_.id -eq $bid }) {
            $bid = "$base-$n"; $n++
        }
        $bot["id"] = $bid
        $bh["bots"] = @($bh["bots"]) + $bot
        Save-Json $BotsFp $bh
        return $null
    } finally {
        Remove-Item $st.dir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
function Start-BrainInstall($preset) {
    # parity _brain_install: spawn install-brain.ps1 (bản Windows của
    # install-brain.py — máy học viên thường không có Python). Script tự
    # ghi .devin\install-brain.json nên poll sống qua restart bridge.
    if ($null -ne $script:InstallProc -and -not $script:InstallProc.HasExited) {
        return   # đang cài rồi — POST lặp là no-op
    }
    $logdir = Join-Path $WorkDir ".logs"
    New-Item -ItemType Directory -Force -Path $logdir | Out-Null
    $args0 = '-NoProfile -ExecutionPolicy Bypass -File "' +
        (Join-Path $PSScriptRoot "install-brain.ps1") + '" "' +
        $preset.id + '" "' + $WorkDir + '"'
    $script:InstallProc = Start-Process "powershell.exe" -ArgumentList $args0 `
        -WorkingDirectory $WorkDir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logdir "install-brain.log") `
        -RedirectStandardError (Join-Path $logdir "install-brain.err.log")
}
function Start-BrainLogin($preset) {
    # parity _brain_login nhánh Windows: mở cửa sổ cmd chạy CLI não —
    # OAuth chỉ hoàn tất trong terminal thật. Chích PATH dir chứa não
    # vào lệnh vì cmd mới không thừa hưởng PATH đã augment.
    Add-BrainPath
    $term = [string]$preset.terminal
    if (-not $term) { $term = [string]$preset.cmd }
    try { $term = (Get-Command $term -ErrorAction Stop).Source } catch {}
    $termdir = Split-Path $term -Parent
    $setp = ""
    if ($termdir) { $setp = 'set "PATH=' + $termdir + ';%PATH%" && ' }
    Start-Process "cmd.exe" -ArgumentList `
        ('/c start "" cmd /k ' + $setp + '"' + $term + '"')
}
function Test-Probe($probe) {
    # probe phải khớp schema cố định (parity validate_probe bên .py):
    # probe tuỳ ý = oracle đọc file ngoài sandbox / kênh exfil creds.
    # Chặn 2 đầu — upsert /api/connections từ chối + Run-Probe kiểm lại.
    if (-not $probe -or -not $probe.type) { return $false }
    $t = [string]$probe.type
    if ($t -eq "http") {
        try { $u = [uri]([string]$probe.url) } catch { return $false }
        $h = $u.Host
        return ($u.Scheme -eq "http" -or $u.Scheme -eq "https") -and `
            ($h -eq "localhost" -or $h -eq "127.0.0.1" -or $h -eq "::1" -or $h.EndsWith(".localhost"))
    }
    if ($t -eq "tabs") {
        return ($probe.url_contains -is [string]) -and ([string]$probe.url_contains).Length -le 120
    }
    if ($t -eq "path") {
        # chỉ probe dưới ~ và KHÔNG đụng .devin — nếu không thành oracle
        # tồn-tại-file cho secrets.local.json & cả
        $p = [IO.Path]::GetFullPath((Expand-Path ([string]$probe.path)))
        $home2 = [IO.Path]::GetFullPath($env:USERPROFILE)
        $dev = [IO.Path]::GetFullPath((Join-Path $WorkDir ".devin"))
        return $p.StartsWith($home2 + [IO.Path]::DirectorySeparatorChar) -and `
            -not ($p -eq $dev -or $p.StartsWith($dev + [IO.Path]::DirectorySeparatorChar)) -and `
            -not (Test-SensitivePath $p)
    }
    if ($t -eq "mcp") {
        return ($probe.name -is [string]) -and ([string]$probe.name).Length -le 40
    }
    return ($t -eq "wp" -or $t -eq "zalo-oa")
}

function Run-Probe($probe) {
    # msg hiện thẳng dưới tên app trong panel Cài đặt của học viên —
    # viết bằng lời thường, không thuật ngữ (token/MCP/extension…)
    if (-not $probe) { return @{ ok = $false; msg = "chưa cài — cứ nhờ trợ lý trong chat, nó làm giúp" } }
    if (-not (Test-Probe $probe)) {
        return @{ ok = $false; msg = "kiểu kết nối lạ — nhờ trợ lý xem" }
    }
    try {
        if ($probe.type -eq "http") {
            # CHỈ đính mã kết nối khi probe chính 2 bridge — đính cho URL
            # loopback khác là rò token sang server local lạ (parity .py;
            # cùng lý do BRIDGE_PORTS trong bridge-token.js)
            $hdr = @{}
            try {
                if (([uri]$probe.url).Port -in @(7682, 7684)) {
                    $hdr["X-Bridge-Token"] = $BridgeToken
                }
            } catch {}
            $d = Invoke-RestMethod -Uri $probe.url -TimeoutSec 4 -Headers $hdr
            if (-not $probe.expect_key) {
                $ok = $true
            } else {
                $v = $d.($probe.expect_key)
                $ok = ("$v" -eq "$($probe.expect_val)")
            }
            return @{ ok = $ok; msg = $(if ($ok) { "đang hoạt động" } else { "chưa nối — mở trình duyệt rồi bật tiện ích Trợ Lý AI" }) }
        }
        if ($probe.type -eq "tabs") {
            # Có trang web đang mở khớp URL — vd: đã mở Zalo/Outlook trong browser
            $d = Invoke-RestMethod -Uri "http://127.0.0.1:7684/api/browser" -Method Post `
                 -ContentType "application/json" -Headers @{ "X-Bridge-Token" = $BridgeToken } `
                 -Body '{"action":"tabs"}' -TimeoutSec 6
            if (-not $d.ok) {
                # lời giải thích thật của ext-bridge (chưa pair / timeout /
                # mất nối) thay vì chung chung "mở Chrome/Edge" — F-020:
                # trinh-duyet đã nối mà app khác bảo "chưa nối" là Lan bối rối
                return @{ ok = $false; msg = $(if ($d.err) { [string]$d.err } else { "trình duyệt chưa nối — mở trình duyệt có cài tiện ích Trợ Lý AI lên trước" }) }
            }
            $needle = ([string]$probe.url_contains).ToLower()
            $ok = ($needle.Length -gt 0) -and [bool](@($d.tabs) | Where-Object { ([string]$_.url).ToLower().Contains($needle) } | Select-Object -First 1)
            return @{ ok = $ok; msg = $(if ($ok) { "đang mở sẵn — nhờ được ngay" } else { "chưa mở — bấm nút Mở trang rồi đăng nhập" }) }
        }
        if ($probe.type -eq "zalo-oa") {
            $creds = Load-Json (Join-Path $WorkDir ".devin\secrets.local.json") @{}
            $tok = [string]($creds."zalo-oa".access_token)
            if (-not $tok) {
                return @{ ok = $false; msg = "chưa có mã kết nối — nhờ trợ lý trong chat cài giúp" }
            }
            try {
                $d = Invoke-RestMethod -Uri "https://openapi.zalo.me/v2.0/oa/getoa" -Headers @{ access_token = $tok } -TimeoutSec 8
                $ok = ($d.error -eq 0)
            } catch { $ok = $false }
            return @{ ok = $ok; msg = $(if ($ok) { "đang kết nối" } else { "mã kết nối sai hoặc hết hạn — nhờ trợ lý làm mới giúp" }) }
        }
        if ($probe.type -eq "path") {
            $ok = Test-Path (Expand-Path $probe.path)
            return @{ ok = $ok; msg = $(if ($ok) { "thấy folder" } else { "không thấy folder này" }) }
        }
        if ($probe.type -eq "mcp") {
            $cfg = Join-Path $WorkDir ".devin\mcp_config.local.json"
            $j = Load-Json $cfg @{}
            $servers = if ($j.mcpServers) { $j.mcpServers } elseif ($j.servers) { $j.servers } else { @{} }
            $ok = $null -ne $servers.($probe.name)
            return @{ ok = $ok; msg = $(if ($ok) { "đã cài sẵn" } else { "chưa cài — nhờ trợ lý trong chat cài giúp" }) }
        }
        if ($probe.type -eq "wp") {
            # WordPress REST: đọc credentials từ secrets.local.json (gitignored)
            $creds = Load-Json (Join-Path $WorkDir ".devin\secrets.local.json") @{}
            $wp = $creds.wordpress
            if (-not $wp -or -not $wp.url -or -not $wp.user -or -not $wp.app_password) {
                return @{ ok = $false; msg = "chưa có thông tin đăng nhập — nhờ trợ lý cài giúp" }
            }
            $wpu = ([string]$wp.url).TrimEnd('/')
            if (-not $wpu.StartsWith('https://')) {
                # Basic auth qua http = gửi mật khẩu plaintext — parity chat-bridge.py
                return @{ ok = $false; msg = "địa chỉ site phải bắt đầu bằng https:// — nhờ trợ lý sửa giúp" }
            }
            $pw = ([string]$wp.app_password) -replace ' ', ''
            $auth = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("$($wp.user):$pw"))
            try {
                Invoke-RestMethod -Uri ($wpu + "/wp-json/wp/v2/users/me") -Headers @{ Authorization = "Basic $auth" } -TimeoutSec 8 | Out-Null
                return @{ ok = $true; msg = "đang kết nối" }
            } catch {
                return @{ ok = $false; msg = "sai thông tin đăng nhập, hoặc không vào được site" }
            }
        }
    } catch {
        return @{ ok = $false; msg = "có lỗi khi kiểm tra — nhờ trợ lý xem giúp" }
    }
    return @{ ok = $false; msg = "kiểu kết nối lạ — nhờ trợ lý xem" }
}

# ---------- HTTP server ----------
function Send-Json($ctx, $obj, [int]$code = 200) {
    $body = [System.Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 20 -Compress))
    $res = $ctx.Response
    $res.StatusCode = $code
    $res.ContentType = "application/json; charset=utf-8"
    $origin = $ctx.Request.Headers["Origin"]
    if (Test-LocalOrigin $origin) {
        $res.Headers.Add("Access-Control-Allow-Origin", $origin)
        $res.Headers.Add("Vary", "Origin")
    }
    $res.Headers.Add("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
    $res.Headers.Add("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
    $res.ContentLength64 = $body.Length
    $res.OutputStream.Write($body, 0, $body.Length)
    $res.OutputStream.Close()
}

# parity ph-06 — restart semantics: file .turn-state.json nói lượt
# cuối còn "running" khi bridge chết → việc dở dang (KHÔNG auto-retry);
# quyết định duyệt cuối nằm trong lượt chết → "có thể đã qua một phần".
$tsState = Load-Json $TurnFp $null
if ($tsState -and $tsState.state -eq "running") {
    Push-Event ([ordered]@{ t = "err"; msg = "trợ lý vừa khởi động lại — việc trước đó có thể chưa xong, nhờ lại giúp mình" })
    $lastAllow = $null
    try {
        if (Test-Path $ConsentFp) {
            foreach ($ln in @((Get-Content $ConsentFp -Tail 60))) {
                try {
                    $r = $ln | ConvertFrom-Json
                    if ([string]$r.result -like "allow:*" -and
                        [int64]$r.decided -ge [int64]$tsState.ts) { $lastAllow = $r }
                } catch {}
            }
        }
    } catch {}
    if ($null -ne $lastAllow) {
        $sm = [string]$lastAllow.summary
        if ($sm.Length -gt 80) { $sm = $sm.Substring(0,80) }
        Push-Event ([ordered]@{ t = "interrupted"
            msg = "việc «$sm» vừa được bạn duyệt — có thể đã chạy một phần trước khi mình dừng. Kiểm tra kết quả trước khi nhờ lại nhé."
            source = ([string]$lastAllow.source) })
    }
}

Start-Brain

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
try { $listener.Start() } catch {
    Write-Host "Không mở được cổng $Port — có chương trình nào đang giữ nó rồi."
    exit 1
}
# Chống slow-drip: loop đơn luồng nên một client rỏ header/body từng
# giọt là nghẽn cả bridge (parity với settimeout(45) bên chat-bridge.py —
# ở đây timeout ngắn hơn vì ps1 không có long-poll nào cần giữ request).
$listener.TimeoutManager.HeaderWait = [timespan]::FromSeconds(15)
$listener.TimeoutManager.EntityBody = [timespan]::FromSeconds(30)
$listener.TimeoutManager.RequestQueue = [timespan]::FromSeconds(30)
$listener.TimeoutManager.IdleConnection = [timespan]::FromSeconds(60)
Write-Host "chat-bridge: http://localhost:$Port  (cwd=$WorkDir)"

# Loop tự tỉnh ~1s (audit-7 ph-06): BeginGetContext + WaitOne thay
# blocking GetContext — watchdog/expire tick đều đặn kể cả khi KHÔNG có
# request nào (portal tab đóng/freeze trước đây để lượt kẹt treo vĩnh
# viễn). Vẫn đơn luồng: chỉ main loop đụng $script:* — không race.
$TickMs = 1000
$pendingAsync = $null   # BeginGetContext treo giữ xuyên vòng — bắt
                        # buộc EndGetContext trước khi Begin cái khác
try {
    while ($listener.IsListening) {
        if ($null -eq $pendingAsync) {
            $pendingAsync = $listener.BeginGetContext($null, $null)
        }
        $ctx = $null
        if ($pendingAsync.AsyncWaitHandle.WaitOne($TickMs)) {
            try { $ctx = $listener.EndGetContext($pendingAsync) } catch { break }
            $pendingAsync = $null
        }
        # $ctx = $null → nhịp trống: chỉ tick watchdog/expire rồi continue.
        Drain-Queue
        # Watchdog lượt treo (parity _turn_watchdog bên .py): não sống nhưng
        # không trả done/err quá $TurnTimeout → PromptBusy kẹt 409 vĩnh viễn.
        # Loop tự tỉnh ~1s nên gỡ được cả khi portal không poll; Push-Event
        # err tự clear PromptBusy.
        if ($script:PromptBusy -and $script:PromptSince -and
            ((Get-Date) - $script:PromptSince).TotalSeconds -gt $TurnTimeout) {
            Push-Event ([ordered]@{ t = "err"; msg = "trợ lý bị kẹt quá lâu — mình đang khởi động lại não" })
            Stop-Brain
            $script:AcpDead = $true   # prompt tiếp theo đi đường Start-Brain self-heal
        }
        # Não rớt giữa chừng ngoài watchdog (đường non-sandbox không có
        # EOF detection) → card lỗi đã dịch (parity _reader EOF bên .py).
        if (-not $script:AcpDead -and $script:SessionId -and
            -not (Test-BrainAlive)) {
            $script:AcpDead = $true
            Push-BrainErrCard
        }
        # Card quá TTL tự đóng (parity _perm_sweeper bên .py — loop tự
        # tỉnh ~1s thay cho "mỗi request một nhịp"). Expire → pop +
        # perm_expired cho UI + lỗi JSON-RPC cho não + audit "expired".
        $nowS = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $expired = @()
        foreach ($k in @($script:PermPending.Keys)) {
            $r = $script:PermPending[$k]
            if ($nowS - $r.ts -gt $PermTtl) {
                $script:PermPending.Remove($k); $expired += ,@("perm", $k, $r)
            }
        }
        foreach ($k in @($script:LocalPending.Keys)) {
            $r = $script:LocalPending[$k]
            if ($nowS - $r.ts -gt $PermTtl) {
                $script:LocalPending.Remove($k); $expired += ,@("local", $k, $r)
            }
        }
        foreach ($e in $expired) {
            Write-ConsentAudit $e[1] $e[0] $e[2].title "expired" $e[2].ts "expired" $e[2].bind $e[2].source $e[2].grant
            Push-Event ([ordered]@{ t = "perm_expired"; id = $e[1] })
            if ($e[0] -eq "perm") {
                try {
                    if (-not $script:AcpDead -and (Test-BrainAlive)) {
                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $e[1]
                            error = @{ code = -32800
                                       message = "hết giờ chờ học viên duyệt" } })
                    }
                } catch {}
            }
        }
        if ($null -eq $ctx) { continue }   # nhịp trống — không request
        try {
            $path = $ctx.Request.Url.AbsolutePath
            $origin = $ctx.Request.Headers["Origin"]
            if ($null -ne $origin -and -not (Test-LocalOrigin $origin)) {
                Send-Json $ctx @{ err = "origin không được phép" } 403
                continue
            }
            if ($ctx.Request.HttpMethod -eq "OPTIONS") {
                $ctx.Response.StatusCode = 204
                if (Test-LocalOrigin $origin) {
                    $ctx.Response.Headers.Add("Access-Control-Allow-Origin", $origin)
                    $ctx.Response.Headers.Add("Vary", "Origin")
                }
                $ctx.Response.Headers.Add("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
                $ctx.Response.Headers.Add("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
                $ctx.Response.OutputStream.Close()
                continue
            }
            # Mọi endpoint trừ /api/health phải có mã kết nối — process
            # local lạ không ra lệnh được cho trợ lý nữa.
            if (-not ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/health") -and
                -not (Test-Authed $ctx.Request)) {
                Send-Json $ctx @{ err = "thiếu hoặc sai mã kết nối" } 401
                continue
            }
            # body quá lớn → chặn trước khi đọc (save-page cho tới 8MB vì
            # trang clone nhúng ảnh base64; mọi POST khác 1MB)
            if ($ctx.Request.HttpMethod -eq "POST") {
                $cap = if ($path -eq "/api/save-page" -or
                           $path -eq "/api/bot-import") { 8000000 }
                       elseif ($path -eq "/api/upload-paste") { 15000000 }
                       else { 1000000 }
                if ($ctx.Request.ContentLength64 -gt $cap) {
                    Send-Json $ctx @{ err = "body quá lớn" } 413
                    continue
                }
            }
            if ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/health") {
                Send-Json $ctx @{ ok = $true; brain = (Get-Brain).id; version = (Get-AppVersion); extVersion = (Get-ExtVersion) }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/brain") {
                $cur = Get-Brain
                Add-BrainPath   # não vừa cài lén trong DATA\node phải thấy được
                $pres = @()
                foreach ($p in $BrainPresets) {
                    $inst = $true
                    foreach ($r in $p.requires) {
                        if (-not (Get-Command $r -ErrorAction SilentlyContinue)) { $inst = $false }
                    }
                    $pres += [ordered]@{
                        id = $p.id; label = $p.label; desc = $p.desc
                        cost = $p.cost
                        cmd_display = ("$($p.cmd) $($p.args -join ' ')").Trim()
                        installed = $inst
                        quirks = $p.quirks
                    }
                }
                Send-Json $ctx @{
                    current = @{ id = $cur.id; label = $cur.label; cmd = $cur.cmd; args = @($cur.args); terminal = $cur.terminal; quirks = $cur.quirks }
                    presets = $pres
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/poll") {
                $since = 0
                [void][int]::TryParse($ctx.Request.QueryString["since"], [ref]$since)
                $total = $script:EventBase + $script:EventStore.Count
                # reset: cursor client trỏ ngoài vùng event còn giữ —
                # thường là bridge vừa restart → replay toàn bộ cho client dựng lại
                $reset = ($since -lt 0) -or ($since -lt $script:EventBase) -or ($since -gt $total)
                if ($reset) {
                    $evs = @($script:EventStore)
                    # parity .py — kèm id perm còn sống để UI phân biệt
                    # card replay-thật vs card đã hết hạn trước restart.
                    Send-Json $ctx @{ events = $evs; next = $total; reset = $true
                                      perm_pending = @($script:PermPending.Keys) + @($script:LocalPending.Keys) }
                } else {
                    $idx = $since - $script:EventBase
                    $evs = @($script:EventStore.GetRange($idx, $script:EventStore.Count - $idx))
                    Send-Json $ctx @{ events = $evs; next = $total; reset = $false }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/permissions") {
                $q = Load-Json $PermFp @{ folders = @() }
                if (-not $q.PSObject.Properties["folders"]) { $q | Add-Member -NotePropertyName folders -NotePropertyValue @() }
                # forward-compat: entry lạ trả nguyên + key "unknown" báo
                # mục chưa áp (parity _g_permissions py)
                $unk = (Get-PermEntries).unknown
                if ($unk.Count) { $q | Add-Member -NotePropertyName unknown -NotePropertyValue @($unk) -Force }
                Send-Json $ctx $q
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/connections") {
                $k = Load-Json $ConnFp @{ apps = @() }
                if (-not $k.PSObject.Properties["apps"]) { $k | Add-Member -NotePropertyName apps -NotePropertyValue @() }
                Send-Json $ctx $k
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/config") {
                Send-Json $ctx (Load-Json $ConfigFp @{})
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/check-path") {
                # onboarding hỏi "folder này có tồn tại không" trước khi thêm —
                # POST /api/permissions tạo card nên không dùng để kiểm được.
                # Chỉ trả isdir, không lộ metadata; vẫn đòi token.
                $p0 = Expand-Path ([string]$ctx.Request.QueryString["path"]).Trim()
                # parity .py: path nhạy cảm → false luôn (oracle dò file);
                # deny-entry cũng ẩn
                Send-Json $ctx @{ ok = $true; isdir = ($p0 -and
                    -not (Test-SensitivePath $p0) -and
                    -not (Test-PermDenied (Get-PermEntries).entries $p0) -and
                    (Test-Path $p0 -PathType Container)) }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/count-glob") {
                # parity .py — verify workflow hỏi số file khớp glob;
                # trả SỐ không trả tên. Pattern chỉ trong dir (không ../).
                $d0 = Expand-Path ([string]$ctx.Request.QueryString["path"]).Trim()
                $pat = [string]$ctx.Request.QueryString["pattern"]
                if (-not $pat) { $pat = "*" }
                if ($pat.Length -gt 100) { $pat = $pat.Substring(0,100) }
                # comma-list = tổng các pattern (dedup bằng hash), sub=1 → đệ quy
                $pats = @($pat.Split(",") | Where-Object { $_ })
                if ($pats.Count -eq 0) { $pats = @("*") }
                if (@($pats | Where-Object { $_ -match '\.\.|/|\\' }).Count) { $pats = @("*") }
                $sub = [string]$ctx.Request.QueryString["sub"] -eq "1"
                $fresh = 0
                [int]::TryParse([string]$ctx.Request.QueryString["fresh"], [ref]$fresh) | Out-Null
                $cut = if ($fresh -gt 0) { (Get-Date).AddMinutes(-$fresh) } else { $null }
                $hits = @{}
                if ($d0 -and -not (Test-SensitivePath $d0) -and
                    (Test-Path $d0 -PathType Container)) {
                    foreach ($p in $pats) {
                        $opt = @{ Path = $d0; Filter = $p; Force = $true
                                  File = $true; ErrorAction = "SilentlyContinue" }
                        if ($sub) { $opt.Recurse = $true }
                        foreach ($f in (Get-ChildItem @opt | Select-Object -First 2001)) {
                            if ($cut -and $f.LastWriteTime -lt $cut) { continue }
                            $hits[$f.FullName] = 1
                            if ($hits.Count -gt 2000) { break }
                        }
                        if ($hits.Count -gt 2000) { break }
                    }
                }
                $cnt = $hits.Count
                Send-Json $ctx @{ ok = $true; count = [Math]::Min($cnt,2000);
                                  capped = ($cnt -gt 2000) }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/skill-verify") {
                # parity _g_skill_verify — đọc khối `verify:` trong
                # frontmatter SKILL.md (`.devin` bị serve chặn dotfile →
                # đi qua bridge). name lạ → 404; ký tự lạ → 400.
                $nm = ([string]$ctx.Request.QueryString["name"]).Trim()
                if ($nm -notmatch '^[a-z0-9-]{1,64}$') {
                    Send-Json $ctx @{ err = "tên skill không hợp lệ" } 400
                } else {
                    $sfp = Join-Path $SkillsDir "$nm\SKILL.md"
                    if (-not (Test-Path $sfp)) {
                        Send-Json $ctx @{ err = "không có skill đó" } 404
                    } else {
                        $items = @()
                        $inFm = $false; $inV = $false; $cur = $null
                        foreach ($ln in (Get-Content $sfp -Encoding UTF8 -TotalCount 120)) {
                            $t = $ln.Trim()
                            if ($t -eq "---") {
                                if ($inFm) { break }
                                $inFm = $true; continue
                            }
                            if (-not $inFm) { continue }
                            if ($ln.Length -and $ln[0] -ne ' ' -and $ln[0] -ne "`t") {
                                $inV = ($t -eq "verify:"); continue
                            }
                            if ($inV) {
                                if ($t.StartsWith("- ")) {
                                    if ($cur) { $items += $cur }
                                    $cur = @{}
                                    $t = $t.Substring(2)
                                }
                                if ($cur -and $t -match '^([A-Za-z_]+)\s*:\s*(.*)$' -and
                                    -not $t.StartsWith("#")) {
                                    $cur[$Matches[1]] = $Matches[2].Trim().Trim('"' + "'")
                                }
                            }
                        }
                        if ($cur) { $items += $cur }
                        Send-Json $ctx @{ ok = $true; name = $nm; verify = @($items) }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/prompt") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                # Typed-yes (parity _h_prompt bên .py — consent-harden ph-06):
                # "đồng ý"/"gửi đi" trong chat tính như bấm nút — CHỈ khi
                # đúng MỘT card đang mở còn hạn. Đứng TRƯỚC check não: card
                # gate nội bộ vẫn trả lời được khi não chết. "ok"/"ừ"…
                # KHÔNG BAO GIỜ tính là duyệt → nudge bắt bấm nút.
                $utext0 = [string]$body.text
                $ny = ConvertTo-YesFold $utext0
                $typedDone = $false
                # Đòi Origin trình duyệt y nút bấm — agent có token cũng
                # gọi được /api/prompt; thiếu check thì não TỰ GÕ "đồng ý"
                # duyệt thẻ của chính nó (parity .py).
                if (($script:TypedYes -contains $ny -or $script:TypedAmbig -contains $ny) -and
                    (Test-LocalOrigin $ctx.Request.Headers["Origin"])) {
                    $now2 = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
                    $live = @()
                    foreach ($k in @($script:PermPending.Keys)) {
                        if ($now2 - $script:PermPending[$k].ts -le $PermTtl) {
                            $live += ,@($k, $script:PermPending[$k], "perm")
                        }
                    }
                    foreach ($k in @($script:LocalPending.Keys)) {
                        if ($now2 - $script:LocalPending[$k].ts -le $PermTtl) {
                            $live += ,@($k, $script:LocalPending[$k], "local")
                        }
                    }
                    if ($live.Count -eq 1) {
                        $rid = [string]$live[0][0]; $rec = $live[0][1]; $kind = $live[0][2]
                        $ut = $utext0; if ($ut.Length -gt 4000) { $ut = $ut.Substring(0,4000) }
                        Push-Event ([ordered]@{ t = "user_msg"; text = $ut
                                    ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() })
                        # Chỉ nhận option kind allow* ưu tiên once —
                        # KHÔNG fallback opts[0] (có thể là nút TỪ CHỐI —
                        # parity .py; audit-7 vá latent bug pick always).
                        $pick = if ($kind -eq "perm") {
                            Pick-AllowOption @($rec.opts) -NoFallback
                        } else { "ok" }
                        if ($script:TypedYes -contains $ny -and $null -ne $pick) {
                            if ($kind -eq "perm") {
                                $script:PermPending.Remove($rid)
                                Write-ConsentAudit $rid "perm" $rec.title "typed-yes" $rec.ts ("allow:" + $pick) $rec.bind $rec.source $rec.grant
                                try {
                                    if (-not $script:AcpDead -and (Test-BrainAlive)) {
                                        Send-Acp ([ordered]@{ jsonrpc = "2.0"; id = $rid
                                            result = @{ outcome = @{ outcome = "selected"; optionId = $pick } } })
                                    }
                                } catch {}
                            } else {
                                $script:LocalPending.Remove($rid)
                                Write-ConsentAudit $rid "local" $rec.title "typed-yes" $rec.ts "allow:ok" $rec.bind $rec.source $rec.grant
                                $failed = $null
                                try { & $rec.apply } catch { $failed = "$($_.Exception.Message)" }
                                if ($failed) {
                                    if ($failed.Length -gt 120) { $failed = $failed.Substring(0, 120) }
                                    Send-Json $ctx @{ err = "làm không được — $failed" } 500
                                    continue
                                }
                            }
                            Push-Event ([ordered]@{ t = "perm_done"; id = $rid })
                        } else {
                            Push-Event ([ordered]@{ t = "warn"; msg = "gõ chữ chưa chắc là đồng ý — bấm nút trong thẻ giúp mình nhé" })
                        }
                        Send-Json $ctx @{ ok = $true }
                        $typedDone = $true
                    }
                }
                if ($typedDone) { continue }
                if ($script:AcpDead -or -not (Test-BrainAlive)) {
                    # não chết (process rớt hoặc chưa cài) → thử bật lại một lần
                    Start-Brain
                    Send-Json $ctx @{ err = "đang khởi động lại trợ lý — gửi lại sau vài giây" } 503
                } elseif (-not $script:SessionId) {
                    Send-Json $ctx @{ err = "chưa có session" } 503
                } elseif ($script:PromptBusy) {
                    # loop single-threaded nên cờ này không cần lock — chỉ
                    # được set bởi chính handler này, clear ở Push-Event
                    Send-Json $ctx @{ err = "trợ lý đang xử lý câu trước" } 409
                } else {
                    try {
                        $script:PromptBusy = $true
                        $script:PromptSince = Get-Date
                        $script:RunId += 1   # parity .py — đếm lượt thật cho beacon
                        # parity ph-06 — task.source + grant của lượt mới;
                        # lạ/rỗng → user/$null (không forward giá trị rác).
                        $src = [string]$body.source
                        $script:TaskSource = if ($script:TaskSources -contains $src) { $src } else { "user" }
                        $script:TaskGrant = if ($body.grant -is [System.Collections.IDictionary] -or $body.grant -is [pscustomobject]) { $body.grant } else { $null }
                        try { Save-Json $TurnFp @{ state = "running"
                            run_id = $script:RunId
                            ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() } } catch {}
                        # Lời học viên cũng là event — replay đủ hai chiều
                        # (parity user_msg bên .py). Cắt 4000 như .py.
                        $utext = [string]$body.text
                        if ($utext.Length -gt 4000) { $utext = $utext.Substring(0,4000) }
                        $um = [ordered]@{ t = "user_msg"; text = $utext
                            ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }
                        if ($script:TaskSource -ne "user") { $um.source = $script:TaskSource }
                        Push-Event $um
                        Invoke-CkptBegin $script:RunId   # trust-harness
                        # ph-01: chụp vùng-ghi trước forward (parity .py)
                        Call-Acp "session/prompt" @{
                            sessionId = $script:SessionId
                            prompt = @(@{ type = "text"; text = $body.text })
                        } | Out-Null
                        Send-Json $ctx @{ ok = $true }
                    } catch {
                        $script:PromptBusy = $false   # gửi hỏng → không kẹt busy
                        Send-Json $ctx @{ err = "trợ lý đã dừng — chạy lại file start" } 503
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/cancel") {
                # Nút "Dừng" trong chat — parity .py: notification
                # session/cancel chuẩn ACP (không id). Không có lượt → ok
                # idempotent, nút bấm dư không hại.
                if (-not $script:AcpDead -and $script:SessionId -and $script:PromptBusy) {
                    try { Send-Acp ([ordered]@{ jsonrpc = "2.0"; method = "session/cancel"; params = @{ sessionId = $script:SessionId } }) } catch {}
                }
                Send-Json $ctx @{ ok = $true }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/undo") {
                # Nút "Hoàn tác" (trust-harness ph-01 — parity _h_undo):
                # trả file về checkpoint của lượt ?turn=N. 409 khi lượt
                # đang chạy — undo giữa chừng trả đè file não đang ghi.
                if ($script:PromptBusy) {
                    Send-Json $ctx @{ err = "trợ lý đang xử lý — hoàn tác sau nhé" } 409
                } else {
                    $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                    try { $ubody = $reader.ReadToEnd() | ConvertFrom-Json } catch { $ubody = $null }
                    $turn = 0
                    $tq = $ctx.Request.QueryString["turn"]
                    if (-not [int]::TryParse([string]$tq, [ref]$turn)) {
                        if (-not [int]::TryParse([string]$ubody.turn, [ref]$turn)) {
                            Send-Json $ctx @{ err = "turn không hợp lệ" } 400
                            $turn = $null
                        }
                    }
                    if ($null -ne $turn) {
                        $ur = Invoke-CkptUndo $turn
                        if ($ur[1] -eq 200) {
                            Push-Event ([ordered]@{ t = "undone"; turn = $turn
                                n = @($ur[0].restored).Count + @($ur[0].removed_new).Count
                                skipped = @($ur[0].skipped).Count })
                        }
                        Send-Json $ctx $ur[0] $ur[1]
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/new-task") {
                # Nút "Việc mới" — parity _h_new_task bên .py. PromptBusy
                # đóng vai prompt_lock: giữ busy suốt session/new để prompt
                # không chen vào session cũ; Push-Event ready tự mở busy.
                if ($script:PromptBusy) {
                    Send-Json $ctx @{ err = "trợ lý đang xử lý câu trước" } 409
                } else {
                    $script:PromptBusy = $true
                    $script:RunId += 1
                    $script:TaskGrants.Clear()   # ph-04 — "tác vụ" kết
                                               # thúc khi hội thoại kết thúc
                    $ok = $false
                    try {
                        # "cleared" phải đi TRƯỚC khi PromptBusy mở (ready
                        # tự mở busy): tin chen vào sau luôn nằm sau ranh
                        # giới — parity _h_new_task bên .py.
                        if ($script:AcpDead -or -not (Test-BrainAlive)) {
                            Push-Event ([ordered]@{ t = "cleared" })
                            Start-Brain      # não chết → spawn mới luôn
                        } else {
                            # Đường nhẹ: session/new thứ hai trên process
                            # đang sống; não trả sessionId → đổi session.
                            $mid = Call-Acp "session/new" @{ cwd = $WorkDir; mcpServers = @() }
                            $r = Wait-AcpReply $mid 30
                            if ($r -and $r.result -and $r.result.sessionId) {
                                $script:SessionId = [string]$r.result.sessionId
                                Push-Event ([ordered]@{ t = "cleared" })
                                # ready TAY — Drain-Queue chỉ tự bắn ready
                                # khi SessionId rỗng (đường spawn lần đầu)
                                Push-Event ([ordered]@{ t = "ready"; sessionId = $script:SessionId })
                            } else {
                                Push-Event ([ordered]@{ t = "cleared" })
                                Start-Brain
                            }
                        }
                        $ok = (-not $script:AcpDead) -and [bool]$script:SessionId
                    } catch { $ok = $false }
                    if (-not $ok) {
                        $script:PromptBusy = $false   # không ready nào tới → mở tay
                        Send-Json $ctx @{ err = "chưa mở được việc mới — thử lại sau vài giây" } 503
                    } else {
                        Send-Json $ctx @{ ok = $true }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/standing") {
                # parity _g_standing — portal Cài đặt xem rule "đừng hỏi"
                Send-Json $ctx @{ rules = @(Get-StandingRules) }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/standing") {
                # parity _h_standing_delete — xoá theo index hoặc
                # site+action; xoá quyền tự-làm = giảm quyền, không card.
                $rules = @(Get-StandingRules)
                $gone = @()
                if ($null -ne $body.index -and "$($body.index)" -match '^\d+$' -and
                    [int]$body.index -lt $rules.Count) {
                    $gone = @($rules[[int]$body.index])
                    $rules = @($rules | Where-Object { $_ -ne $rules[[int]$body.index] })
                } else {
                    $site = [string]$body.site; $act = [string]$body.action
                    $gone = @($rules | Where-Object {
                        [string]$_.site -eq $site -and [string]$_.action -eq $act })
                    $rules = @($rules | Where-Object {
                        -not ([string]$_.site -eq $site -and [string]$_.action -eq $act) })
                }
                if (-not $gone.Count) {
                    Send-Json $ctx @{ err = "không thấy rule" } 404
                } else {
                    Save-StandingRules $rules
                    Send-Json $ctx @{ ok = $true; left = $rules.Count }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/habit/save") {
                # parity _h_habit_save — ghi habit {op,target_label,host}
                # vào workspace/<tool>/walkthrough.json; sanitize cứng,
                # KHÔNG text nội dung.
                $tool = [string]$body.tool
                if ($tool -notmatch '^tool-[a-z0-9][a-z0-9-]{0,60}$') {
                    Send-Json $ctx @{ err = "tool không hợp lệ" } 400
                } else {
                    $fp = Join-Path $WorkDir "workspace\$tool\walkthrough.json"
                    if (-not (Test-Path $fp)) {
                        Send-Json $ctx @{ err = "tool không hợp lệ" } 400
                    } else {
                        $ops = @("query","snapshot","click","tclick","type",
                                 "tinsert","paste","key","scroll","wait","goto",
                                 "open","select","t-select","act")
                        $steps = @()
                        foreach ($st in @($body.steps | Select-Object -First 40)) {
                            $op = [string]$st.op
                            if ($ops -notcontains $op) { continue }
                            $lb = [string]$st.target_label
                            if ($lb.Length -gt 80) { $lb = $lb.Substring(0,80) }
                            $ho = [string]$st.host
                            if ($ho.Length -gt 120) { $ho = $ho.Substring(0,120) }
                            $steps += [ordered]@{ op = $op
                                target_label = $lb; host = $ho }
                        }
                        if (-not $steps.Count) {
                            Send-Json $ctx @{ err = "không có bước hợp lệ" } 400
                        } else {
                            $wt = Load-Json $fp $null
                            if ($null -eq $wt) {
                                Send-Json $ctx @{ err = "walkthrough đọc không được" } 500
                            } else {
                                $oldH = $wt.habit
                                $fc = 0; $ret = $false
                                if ($oldH) {
                                    $fc = [int]$oldH.fail_count
                                    $ret = [bool]$oldH.retired
                                }
                                $wt | Add-Member -Force -NotePropertyName habit `
                                    -NotePropertyValue ([ordered]@{
                                        steps = $steps; fail_count = $fc
                                        retired = $ret
                                        saved_at = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() })
                                Save-Json $fp $wt
                                Send-Json $ctx @{ ok = $true; steps = $steps.Count }
                            }
                        }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/habit/fail") {
                # parity _h_habit_fail — bước habit lệch trang thật →
                # đếm; >=3 → retired trong walkthrough + manifest.
                $tool = [string]$body.tool
                $fp = Join-Path $WorkDir "workspace\$tool\walkthrough.json"
                if ($tool -notmatch '^tool-[a-z0-9][a-z0-9-]{0,60}$' -or
                    -not (Test-Path $fp)) {
                    Send-Json $ctx @{ err = "tool không hợp lệ" } 400
                } else {
                    $wt = Load-Json $fp $null
                    if ($null -eq $wt) {
                        Send-Json $ctx @{ err = "walkthrough đọc không được" } 500
                    } else {
                        if (-not $wt.habit) {
                            $wt | Add-Member -Force -NotePropertyName habit `
                                -NotePropertyValue ([ordered]@{ steps = @(); fail_count = 0 })
                        }
                        $wt.habit.fail_count = [int]$wt.habit.fail_count + 1
                        $retired = ($wt.habit.fail_count -ge 3)
                        if ($retired) {
                            $wt.habit | Add-Member -Force -NotePropertyName retired `
                                -NotePropertyValue $true
                            $mfp = Join-Path $WorkDir "workspace\manifest.json"
                            $m = Load-Json $mfp $null
                            if ($m -and $m.lessons) {
                                foreach ($l in $m.lessons) {
                                    if ($l.folder -eq $tool) {
                                        $l | Add-Member -Force -NotePropertyName retired `
                                            -NotePropertyValue $true
                                    }
                                }
                                Save-Json $mfp $m
                            }
                        }
                        Save-Json $fp $wt
                        Send-Json $ctx @{ ok = $true
                            fail_count = $wt.habit.fail_count
                            retired = $retired }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/skills") {
                # Slash-menu trong chat — parity _g_skills: tên folder
                # skill + mô tả ngắn từ frontmatter SKILL.md. ph-04:
                # kèm origin + skill bị managed_only cách ly (disabled).
                $sk = @()
                $origins = @{}
                try { $origins = Load-Json (Join-Path $WorkDir ".devin\skill-origins.json") @{} } catch {}
                $managed = $false
                try { $managed = [bool](Load-Json (Join-Path $WorkDir ".devin\managed-mode.json") @{}).managed_only } catch {}
                $getDesc = {
                    param($sfp)
                    foreach ($ln in (Get-Content $sfp -Encoding UTF8 -TotalCount 30)) {
                        if ($ln.Trim() -match '^description:\s*(.+)$') {
                            $d = $Matches[1].Trim().Trim('"' + "'")
                            if ($d.Length -gt 120) { $d = $d.Substring(0,120) }
                            return $d
                        }
                    }
                    return ""
                }
                if (Test-Path $SkillsDir) {
                    foreach ($d in (Get-ChildItem $SkillsDir -Directory | Sort-Object Name)) {
                        $sfp = Join-Path $d.FullName "SKILL.md"
                        if (-not (Test-Path $sfp)) { continue }
                        $og = "user"
                        if ($origins.PSObject.Properties.Name -contains $d.Name -and $origins.($d.Name).origin) {
                            $og = [string]$origins.($d.Name).origin
                        } else {
                            # base = có trong skill-packs (repo-shipped)
                            $pk = Join-Path $WorkDir ".devin\skill-packs"
                            if (Test-Path $pk) {
                                foreach ($pd in (Get-ChildItem $pk -Directory)) {
                                    if (Test-Path (Join-Path $pd.FullName $d.Name)) { $og = "base"; break }
                                }
                            }
                        }
                        $sk += @{ name = $d.Name; desc = (& $getDesc $sfp); origin = $og }
                    }
                }
                if ($managed) {
                    $off = Join-Path $WorkDir ".devin\skills-off"
                    if (Test-Path $off) {
                        foreach ($d in (Get-ChildItem $off -Directory | Sort-Object Name)) {
                            $sfp = Join-Path $d.FullName "SKILL.md"
                            if (-not (Test-Path $sfp)) { continue }
                            $sk += @{ name = $d.Name; desc = (& $getDesc $sfp)
                                      origin = "user"; disabled = $true
                                      reason = "công ty đang quản lý máy — skill tự cài tạm tắt" }
                        }
                    }
                }
                Send-Json $ctx @{ ok = $true; skills = $sk }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/repeat-suggest") {
                # parity _g_repeat_suggest — top việc lặp → chip
                # "Lưu thành công cụ" trên portal. Đếm lazy, không IO
                # nóng (ps1 đếm trên EventStore RAM — xem Get-RepeatStats).
                Send-Json $ctx @{ suggest = @(Get-RepeatStats) }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/repeat-dismiss") {
                # parity _h_repeat_dismiss — "Để sau" → key vào
                # .logs\repeat-dismissed.json. OPEN_OK: chỉ ghi file
                # trong .logs, không đụng file người dùng.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $key = [string]$body.key
                if ($key.Length -gt 200) { $key = $key.Substring(0,200) }
                if (-not $key) {
                    Send-Json $ctx @{ err = "thiếu key" } 400
                } else {
                    Invoke-RepeatDismiss $key
                    Send-Json $ctx @{ ok = $true }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/skills-sync") {
                # parity _h_skills_sync — nạp skill cộng đồng mới sau
                # update release; chỉ thêm, không đè.
                Send-Json $ctx @{ ok = $true; added = Merge-CommunityPack }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/grants") {
                # parity _g_grants — chip "⚡ Đang cho phép tự động":
                # học viên phải NHÌN THẤY mình đang cho phép gì.
                $now3 = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
                $gl = @()
                foreach ($k in @($script:TaskGrants.Keys)) {
                    $e = $script:TaskGrants[$k]
                    if ($e -gt $now3) { $gl += @{ key = $k; left = [int]($e - $now3) } }
                }
                Send-Json $ctx @{ ok = $true; grants = @($gl) }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/grants/revoke") {
                # parity _h_grants_revoke — nút "Thu hồi": xoá hết grant
                # ngay. OPEN_OK: thu hồi quyền không thể làm hại.
                $n = $script:TaskGrants.Count
                $script:TaskGrants.Clear()
                try { Write-ConsentAudit 0 "local" "thu hồi quyền tác vụ" `
                    "button" 0 ("grant_revoke:" + $n) $null $script:TaskSource $null } catch {}
                Send-Json $ctx @{ ok = $true; revoked = $n }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/doctor") {
                # parity _g_doctor — checklist nằm trong tools/doctor.py
                # (logic một chỗ, ps1 gọi qua subprocess). Lang theo
                # workspace/config.json để portal en nhận nhãn en.
                $lang = "vi"
                try { $lang = [string](Load-Json $ConfigFp @{}).language } catch {}
                if ($lang -notin @("vi","en")) { $lang = "vi" }
                $py = $null
                foreach ($c in @("python","py")) {
                    if (Get-Command $c -ErrorAction SilentlyContinue) { $py = $c; break }
                }
                if (-not $py) {
                    Send-Json $ctx @{ err = "chưa có Python — cài theo hướng dẫn trong SETUP" } 503
                } else {
                    $pargs = @()
                    if ($py -eq "py") { $pargs += "-3" }
                    $pargs += @((Join-Path $WorkDir "tools\doctor.py"),
                                "--lang", $lang, "--json", $WorkDir)
                    $out = ""
                    try {
                        $psi3 = New-Object System.Diagnostics.ProcessStartInfo
                        $psi3.FileName = $py
                        $psi3.Arguments = ($pargs | ForEach-Object { '"' + $_ + '"' }) -join " "
                        $psi3.WorkingDirectory = $WorkDir
                        $psi3.RedirectStandardOutput = $true
                        $psi3.RedirectStandardError = $true
                        $psi3.UseShellExecute = $false
                        $psi3.CreateNoWindow = $true
                        $p3 = [System.Diagnostics.Process]::Start($psi3)
                        if ($p3.WaitForExit(30000)) {
                            $out = $p3.StandardOutput.ReadToEnd()
                        } else { try { $p3.Kill() } catch {} }
                    } catch {}
                    $d = $null
                    try { $d = $out | ConvertFrom-Json } catch {}
                    if ($d -and $d.checks) {
                        Send-Json $ctx @{ checks = @($d.checks) }
                    } else {
                        Send-Json $ctx @{ err = "doctor không chạy được" } 500
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/pick-folder") {
                # probe — ps1 chỉ chạy trên Windows, WinForms luôn sẵn
                Send-Json $ctx @{ ok = $true; supported = $true }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/pick-folder") {
                # parity _h_pick_folder — FolderBrowserDialog qua powershell
                # -STA (bắt buộc cho WinForms; host có thể đang MTA). Loop
                # đơn luồng nên dialog tạm chặn request khác — chấp nhận
                # được, dialog mở vài giây; timeout 120s giết hộp treo.
                $psi2 = New-Object System.Diagnostics.ProcessStartInfo
                $psi2.FileName = "powershell"
                $psi2.Arguments = '-NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms;' +
                    '$d=New-Object System.Windows.Forms.FolderBrowserDialog;' +
                    "$d.Description='Chọn folder trợ lý được đọc';" +
                    '$d.ShowNewFolderButton=$false;' +
                    '$f=New-Object System.Windows.Forms.Form;$f.TopMost=$true;' +
                    "if(`$d.ShowDialog(`$f) -eq 'OK'){`$d.SelectedPath}" + '"'
                $psi2.RedirectStandardOutput = $true
                $psi2.UseShellExecute = $false
                $psi2.CreateNoWindow = $true
                $out = ""
                try {
                    $p2 = [System.Diagnostics.Process]::Start($psi2)
                    if ($p2.WaitForExit(120000)) {
                        $out = ([string]$p2.StandardOutput.ReadToEnd()).Trim()
                    } else { try { $p2.Kill() } catch {} }
                } catch {}
                if (-not $out) {
                    Send-Json $ctx @{ ok = $true; cancelled = $true }
                } elseif (-not (Test-Path $out -PathType Container)) {
                    Send-Json $ctx @{ ok = $false; err = "không phải folder" }
                } else {
                    $home2 = $env:USERPROFILE
                    if ($out -eq $home2 -or $out.StartsWith($home2 + "")) {
                        $out = "~" + $out.Substring($home2.Length)
                    }
                    Send-Json $ctx @{ ok = $true; path = $out.TrimEnd('/','') }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/reveal") {
                # parity _h_reveal — explorer /select, = chọn sẵn item,
                # KHÔNG bao giờ thực thi file (parity `open -R` macOS).
                # Guard y check-path: chỉ dưới ~, không .devin, không nhạy.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $p = ""
                try { $p = [IO.Path]::GetFullPath((Expand-Path ([string]$body.path))) } catch {}
                $home2 = [IO.Path]::GetFullPath($env:USERPROFILE)
                $dev = Join-Path $WorkDir ".devin"
                if (-not $p -or
                    -not ($p.StartsWith($home2 + "") -or $p.StartsWith($home2 + "/")) -or
                    $p -eq $dev -or $p.StartsWith($dev + "") -or
                    (Test-SensitivePath $p)) {
                    Send-Json $ctx @{ ok = $false; err = "path này không mở được" }
                } elseif (-not (Test-Path $p)) {
                    Send-Json $ctx @{ ok = $false; err = "chưa thấy path này" }
                } else {
                    # explorer trả exit 1 kể cả khi thành công → không check rc
                    if (Test-Path $p -PathType Leaf) {
                        Start-Process explorer -ArgumentList "/select,`"$p`""
                    } else {
                        Start-Process explorer -ArgumentList "`"$p`""
                    }
                    Send-Json $ctx @{ ok = $true }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/upload-paste") {
                # parity _h_upload_paste — ảnh dán vào chat → workspace                # inbox\paste-<ts>.<ext>; tên server tự đặt; mime whitelist.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $raw = [string]$body.data
                $mime = [string]$body.mime
                if ($raw.StartsWith("data:") -and $raw.Contains(",")) {
                    $mime = ($raw.Split(',')[0]).Substring(5).Split(';')[0].ToLower()
                    $raw = $raw.Substring($raw.IndexOf(',') + 1)
                } elseif (-not $mime) { $mime = "image/png" }
                $ext = @{ "image/png" = "png"; "image/jpeg" = "jpg"
                          "image/gif" = "gif"; "image/webp" = "webp"
                          "image/bmp" = "bmp" }[$mime.ToLower()]
                if (-not $ext) {
                    Send-Json $ctx @{ err = "chỉ nhận ảnh (png/jpg/gif/webp)" } 400
                } else {
                    $blob = $null
                    try { $blob = [Convert]::FromBase64String($raw) } catch {}
                    if (-not $blob -or $blob.Length -gt 10MB) {
                        Send-Json $ctx @{ err = "ảnh lỗi hoặc quá lớn (tối đa 10MB)" } 413
                    } else {
                        $inbox = Join-Path $McDir "inbox"
                        New-Item -ItemType Directory -Force -Path $inbox | Out-Null
                        $name = "paste-{0}.{1}" -f [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(), $ext
                        try {
                            [IO.File]::WriteAllBytes((Join-Path $inbox $name), $blob)
                            Send-Json $ctx @{ ok = $true; path = "workspace/inbox/$name" }
                        } catch {
                            Send-Json $ctx @{ err = "không ghi được file" } 500
                        }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/support-bundle") {
                # parity _h_support_bundle — zip .logs (bỏ chat-history* +
                # file >5MB) + config đã lọc key → Desktop; đích CỐ ĐỊNH.
                $title = "Gói nhật ký lỗi thành file zip trên Desktop? (nhật ký có thể chứa tên file bạn đã xử lý — chỉ gửi cho người bạn tin)"
                $applySb = {
                    $logsDir = Join-Path $WorkDir ".logs"
                    $home2 = $env:USERPROFILE
                    $dest = $home2
                    foreach ($c in @("Desktop", "OneDrive\Desktop", "Downloads")) {
                        $d2 = Join-Path $home2 $c
                        if (Test-Path $d2 -PathType Container) { $dest = $d2; break }
                    }
                    $stage = Join-Path $env:TEMP ("troly-logs-" + [guid]::NewGuid().ToString("N").Substring(0,8))
                    New-Item -ItemType Directory -Force -Path $stage | Out-Null
                    foreach ($f in (Get-ChildItem $logsDir -File -ErrorAction SilentlyContinue)) {
                        if ($f.Name -like "chat-history*") { continue }
                        if ($f.Length -le 5MB) { Copy-Item $f.FullName $stage }
                    }
                    $cfg = Copy-Props (Load-Json $ConfigFp @{})
                    $safe = @{}
                    foreach ($k in @("language","learner_name","terminal")) {
                        if ($cfg.ContainsKey($k)) { $safe[$k] = $cfg[$k] }
                    }
                    [IO.File]::WriteAllText((Join-Path $stage "config.json"),
                        ($safe | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
                    $zf = Join-Path $dest ("troly-logs-" + (Get-Date -Format "yyyyMMdd-HHmm") + ".zip")
                    try { Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zf -Force } catch {}
                    Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
                    if (Test-Path $zf) {
                        try { Start-Process explorer -ArgumentList "/select,`"$zf`"" } catch {}
                        Push-Event ([ordered]@{ t = "warn"; msg = "đã gói nhật ký xong — file nằm ở $zf" })
                    }
                }.GetNewClosure()
                $rid = New-Gate $title $applySb
                Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để gói nhật ký" } 202
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/config") {
                # parity _h_config — whitelist `terminal` + `language`.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $patch = @{}
                if ($body.PSObject.Properties["terminal"]) { $patch["terminal"] = [bool]$body.terminal }
                if ($body.PSObject.Properties["language"] -and
                    ([string]$body.language) -in @("vi","en")) {
                    $patch["language"] = [string]$body.language
                }
                if (-not $patch.Count) {
                    Send-Json $ctx @{ err = "không có key nào được phép" } 400
                } else {
                    $cfg = Copy-Props (Load-Json $ConfigFp @{})
                    foreach ($k in $patch.Keys) { $cfg[$k] = $patch[$k] }
                    Save-Json $ConfigFp $cfg
                    # terminal:true → bật chat-terminal.ps1 ngay (khỏi
                    # restart); false → giết ttyd đang giữ cổng 7681 +
                    # process chat-terminal giám sát nếu có.
                    if ($patch.ContainsKey("terminal")) {
                        if ($patch["terminal"]) {
                            $termPs = Join-Path $WorkDir "tools\chat-terminal.ps1"
                            if (Test-Path $termPs) {
                                try { Start-Process powershell -ArgumentList @('-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',"`"$termPs`"") -WindowStyle Hidden } catch {}
                            }
                        } else {
                            try {
                                Get-CimInstance Win32_Process -Filter "Name like 'powershell%'" -ErrorAction SilentlyContinue |
                                    Where-Object { $_.CommandLine -match 'chat-terminal\.ps1' } |
                                    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
                                Get-NetTCPConnection -LocalPort 7681 -State Listen -ErrorAction SilentlyContinue |
                                    ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
                            } catch {}
                        }
                    }
                    Send-Json $ctx @{ ok = $true }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/brain") {
                # Đổi não: {"id": <preset>} hoặc lệnh tự nhập {"cmd","args","terminal"}.
                # cmd chỉ cho phép tên lệnh trần (không path) — trang local bị
                # nhiễm vẫn không trỏ được vào script lạ trên máy.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $bid = ([string]$body.id).Trim()
                $preset = $BrainPresets | Where-Object { $_.id -eq $bid } | Select-Object -First 1
                if ($preset) {
                    $b = [ordered]@{ id = $preset.id; label = $preset.label; cmd = $preset.cmd; args = @($preset.args); terminal = $preset.terminal }
                    $requires = @($preset.requires)
                } else {
                    $cmd = ([string]$body.cmd).Trim()
                    if ($cmd -notmatch '^[A-Za-z0-9_.-]+$') {
                        Send-Json $ctx @{ err = "lệnh não không hợp lệ — chỉ nhận tên lệnh" } 400
                        continue
                    }
                    # Interpreter/exec helper không được làm "não" tự nhập —
                    # args của chúng là code-exec trần (python -c, find -exec)
                    if (Test-BrainDenied $cmd) {
                        Send-Json $ctx @{ err = "lệnh này chạy code tuỳ ý — không dùng làm não được" } 400
                        continue
                    }
                    $bArgs = @()
                    if ($body.args) {
                        $bArgs = @($body.args | Select-Object -First 20 | ForEach-Object {
                            $a = [string]$_
                            if ($a.Length -gt 200) { $a = $a.Substring(0, 200) }
                            $a
                        })
                    }
                    $label = if ($body.label) { [string]$body.label } else { $cmd }
                    if ($label.Length -gt 60) { $label = $label.Substring(0, 60) }
                    $term = if ($body.terminal) { [string]$body.terminal } else { $cmd }
                    if ($term.Length -gt 60) { $term = $term.Substring(0, 60) }
                    if ($term -notmatch '^[A-Za-z0-9_.-]+$') { $term = $cmd }
                    if (Test-BrainDenied $term) {
                        Send-Json $ctx @{ err = "lệnh terminal này chạy code tuỳ ý — không dùng được" } 400
                        continue
                    }
                    $b = [ordered]@{ id = $(if ($bid) { $bid } else { "custom" }); label = $label; cmd = $cmd; args = $bArgs; terminal = $term }
                    $requires = @($cmd)
                }
                Add-BrainPath   # vừa cài xong → resolve được não mới
                $missing = @($requires | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
                if ($missing.Count -gt 0) {
                    Send-Json $ctx @{ err = "chưa cài trên máy: $($missing -join ', ')"; missing = $missing } 404
                } else {
                    # Mọi đổi não đều qua card — kể cả preset: agent cũng
                    # gọi được endpoint này nên preset đổi thẳng = agent tự
                    # kill session/spam spawn/ghi brain.json qua cửa vòng
                    # (parity .py — audit-3 M5)
                    $title = "Đổi não sang $($preset.label)?"
                    if (-not $preset) {
                        $disp = "$cmd $($bArgs -join ' ')"
                        if ($disp.Length -gt 80) { $disp = $disp.Substring(0, 80) }
                        $title = "Chạy lệnh tùy ý `"$disp`" làm não?"
                    }
                    $rid = New-Gate $title ({
                        # quirks/advisor ghi tay ngoài form preset — giữ
                        # lại khi đổi não (parity _apply của _h_brain py)
                        $curB = Copy-Props (Load-Json $BrainFp @{})
                        foreach ($keep in @("advisor", "quirks")) {
                            if ($null -ne $curB[$keep]) { $b[$keep] = $curB[$keep] }
                        }
                        Save-Json $BrainFp $b
                        Start-Brain
                    }.GetNewClosure())
                    Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để đổi não" } 202
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/respond") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                # id PHẢI đang pending cho cả hai đường — __cancel__ chỉ miễn
                # check optionId, không miễn check id (chặn bơm id rác).
                # Chỉ Remove khi hợp lệ — request optionId lạ không được giết
                # card (kẻ xấu sẽ DoS được nút bấm của học viên).
                $key = [string]$body.id
                $oid = [string]$body.optionId
                # Card nội bộ (consent gate): phải kèm Origin trình duyệt —
                # chỉ pop khi đủ điều kiện (request rác không DoS được nút
                # xác nhận của học viên). Check trước PermPending.
                $lrec = $script:LocalPending[$key]
                if ($null -ne $lrec) {
                    $lage = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $lrec.ts
                    if ($lage -gt $PermTtl) {
                        $script:LocalPending.Remove($key)
                        Send-Json $ctx @{ err = "yêu cầu không còn hiệu lực" } 404
                    } elseif ($oid -ne "ok" -and $oid -ne "__cancel__") {
                        Send-Json $ctx @{ err = "lựa chọn không hợp lệ" } 400
                    } elseif (-not (Test-LocalOrigin $ctx.Request.Headers["Origin"])) {
                        Send-Json $ctx @{ err = "thiếu Origin trình duyệt" } 403
                    } else {
                        $script:LocalPending.Remove($key)   # one-shot sau check
                        Write-ConsentAudit $key "local" $lrec.title "button" `
                            $lrec.ts ($(if ($oid -eq "ok") { "allow:ok" } else { "deny" })) $lrec.bind
                        $failed = $null
                        if ($oid -eq "ok") {
                            try { & $lrec.apply } catch { $failed = "$($_.Exception.Message)" }
                        }
                        if ($failed) {
                            if ($failed.Length -gt 120) { $failed = $failed.Substring(0, 120) }
                            Send-Json $ctx @{ err = "làm không được — $failed" } 500
                        } else {
                            Send-Json $ctx @{ ok = $true }
                        }
                    }
                    continue
                }
                $rec = $script:PermPending[$key]
                $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $(if ($rec) { $rec.ts } else { 0 })
                if ($null -eq $rec -or $age -gt $PermTtl) {
                    Send-Json $ctx @{ err = "yêu cầu không còn hiệu lực" } 404
                } elseif (-not (Test-LocalOrigin $ctx.Request.Headers["Origin"])) {
                    # Card não (ACP): id do chính não tự khai + nó có sẵn
                    # token → phải đòi Origin trình duyệt y như card nội
                    # bộ, kẻo não/script nhiễm tự duyệt tool call của mình
                    Send-Json $ctx @{ err = "thiếu Origin trình duyệt" } 403
                } elseif ($body.optionId -ne "__cancel__" -and
                          $rec.options -notcontains [string]$body.optionId) {
                    Send-Json $ctx @{ err = "lựa chọn không hợp lệ" } 400
                } else {
                    $script:PermPending.Remove($key)     # one-shot, không replay
                    $granted = $false
                    $sendOid = [string]$body.optionId
                    if ($oid -eq "__task_grant__") {
                        # ph-04 — ghi grant memory ~15' rồi trả allow_once
                        # thật (não không biết optionId ảo); KHÔNG đụng
                        # exec-allowlist.json (audit-3 M1). CHỈ ghi khi
                        # card có option allow* thật — kẻo grant "ma"
                        # auto-duyệt lượt sau trong khi lượt này bị từ chối.
                        # -NoFallback giữ đúng guard "chỉ allow* thật".
                        $pick = Pick-AllowOption @($rec.opts) -NoFallback
                        if ($null -ne $pick) {
                            $gk = if ($rec.grant_key) { $rec.grant_key } `
                                  else { Get-GrantKey @{} $rec.title }
                            $script:TaskGrants[$gk] =
                                [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + $GrantTtl
                            $sendOid = $pick
                            $granted = $true
                        } elseif ($rec.opts.Count -gt 0) {
                            $sendOid = [string]$rec.opts[0].optionId   # từ chối lượt này
                        } else {
                            $sendOid = $null   # card rỗng → báo não hủy
                        }
                    }
                    Write-ConsentAudit $key "perm" $rec.title "button" $rec.ts `
                        ($(if ($oid -eq "__cancel__") { "deny" }
                           elseif ($granted) { "allow:grant15" }
                           else { "allow:" + $oid })) `
                        $rec.bind $rec.source $rec.grant
                    if ($body.optionId -ne "__cancel__" -and $body.remember) {
                        Add-StandingRule $rec
                    }
                    if ($body.optionId -eq "__cancel__") {
                        # học viên từ chối / card không có nút nào → báo cancel cho agent
                        $payload = [ordered]@{
                            jsonrpc = "2.0"; id = $body.id
                            error = @{ code = -32800; message = "học viên không đồng ý" }
                        }
                    } elseif ($null -eq $sendOid) {
                        $payload = [ordered]@{
                            jsonrpc = "2.0"; id = $body.id
                            error = @{ code = -32602; message = "không có option duyệt" }
                        }
                    } else {
                        $payload = [ordered]@{
                            jsonrpc = "2.0"; id = $body.id
                            result = @{ outcome = @{ outcome = "selected"; optionId = $sendOid } }
                        }
                    }
                    try { if (-not $script:AcpDead -and (Test-BrainAlive)) { Send-Acp $payload } } catch {}
                    Push-Event ([ordered]@{ t = "perm_done"; id = $body.id })
                    Send-Json $ctx @{ ok = $true }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/delete-lesson") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $folder = [string]$body.folder
                if ($folder -notmatch '^[a-zA-Z0-9_-]+$') {
                    Send-Json $ctx @{ err = "tên folder lạ" } 400
                } else {
                    $course = (Resolve-Path (Join-Path $WorkDir "workspace")).Path
                    $target = Join-Path $course $folder
                    if ((Test-Path $target -PathType Container) -and
                        ((Resolve-Path $target).Path.StartsWith($course + [IO.Path]::DirectorySeparatorChar))) {
                        $rid = New-Gate "Xoá bài học $folder? (vào thùng rác — khôi phục được)" ({
                            # không xoá hẳn — move vào .trash/ để khôi phục
                            # được; tên kèm timestamp + hex tránh đụng tên
                            $trash = Join-Path $course ".trash"
                            New-Item -ItemType Directory -Force -Path $trash | Out-Null
                            $dst = Join-Path $trash ($folder + "-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + ([guid]::NewGuid().ToString("N").Substring(0,6)))
                            Move-Item $target $dst
                            $mf = Join-Path $course "manifest.json"
                            try {
                                $m = Get-Content $mf -Raw -Encoding UTF8 | ConvertFrom-Json
                                $m.lessons = @($m.lessons | Where-Object { $_.folder -ne $folder })
                                Save-Json $mf $m
                            } catch {}
                        }.GetNewClosure())
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để xoá (bài giữ trong thùng rác)" } 202
                    } else {
                        Send-Json $ctx @{ err = "không thấy folder bài" } 404
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/save-page") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $rel = ([string]$body.file).Trim().TrimStart("/")
                $html = [string]$body.html
                $course = (Resolve-Path (Join-Path $WorkDir "workspace")).Path
                $target = [IO.Path]::GetFullPath((Join-Path $WorkDir $rel))
                if (-not $rel.StartsWith("workspace/") -or $rel.Contains("..") -or
                    $rel.Contains("\") -or
                    -not $target.StartsWith($course + [IO.Path]::DirectorySeparatorChar) -or
                    $target -notmatch '\.html?$') {
                    Send-Json $ctx @{ err = "chỉ lưu file .html trong workspace/" } 400
                } elseif (-not $html) {
                    Send-Json $ctx @{ err = "trang trống" } 400
                } else {
                    # GetFullPath chỉ lexical — junction/symlink dưới
                    # workspace\ lách containment (audit-5 F3; bản .py
                    # dùng realpath nên không lỗi). Check từng segment
                    # kể cả leaf: ReparsePoint → từ chối. Segment chưa
                    # tồn tại (subdir mới) → Get-Item trả $null → bỏ qua.
                    $rp = $course; $reparse = $false
                    $segs = $rel -split '/'
                    foreach ($seg in $segs[1..($segs.Count-1)]) {
                        $rp = Join-Path $rp $seg
                        $it = Get-Item $rp -Force -ErrorAction SilentlyContinue
                        if ($it -and ($it.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                            $reparse = $true; break
                        }
                    }
                    if ($reparse) {
                        Send-Json $ctx @{ err = "không lưu qua link/junction" } 400
                        continue
                    }
                    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
                    # backup trước khi ghi đè — học viên sửa hỏng còn về được
                    if (Test-Path $target) { Copy-Item $target "$target.bak" -Force }
                    # UTF-8 KHÔNG BOM — Set-Content mặc định ghi BOM, viewer đọc
                    # file trực tiếp sẽ thấy ký tự lạ đầu trang
                    [IO.File]::WriteAllText($target, $html, (New-Object System.Text.UTF8Encoding $false))
                    Send-Json $ctx @{ ok = $true }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/permissions") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $lv = [string]$body.access
                # Batch {"paths":[...]} = MỘT card — onboarding thêm nhiều
                # folder không spam card (parity chat-bridge.py)
                $raw = @()
                if ($body.paths) { $raw = @($body.paths) } else { $raw = @($body.path) }
                if ($raw.Count -gt 20) {
                    Send-Json $ctx @{ err = "quá nhiều folder một lần" } 400
                    continue
                }
                $paths = @(); $bad = @(); $sensitive = $null; $rwbad = $null
                $pdenied = $null; $entries = (Get-PermEntries).entries
                foreach ($r0 in $raw) {
                    $p0 = Resolve-PermPath ([string]$r0).Trim()
                    if (-not $p0 -or -not (Test-Path $p0 -PathType Container)) {
                        $bad += [string]$r0; continue
                    }
                    if (Test-SensitivePath $p0) { $sensitive = $p0; break }
                    if (Test-PermDenied $entries $p0) { $pdenied = $p0; break }
                    if ($lv -eq "read-write" -and -not (Test-RwGrantOk $p0)) { $rwbad = $p0; break }
                    $paths += $p0
                }
                if ($lv -ne "read" -and $lv -ne "read-write") {
                    Send-Json $ctx @{ err = "access phải là read hoặc read-write" } 400
                } elseif ($sensitive) {
                    Send-Json $ctx @{ err = "folder chứa dữ liệu nhạy cảm — không cấp quyền được: $sensitive" } 400
                } elseif ($pdenied) {
                    Send-Json $ctx @{ err = "folder nằm trong vùng đã bị cấm (deny) — cấm thắng mọi cho phép: $pdenied" } 400
                } elseif ($rwbad) {
                    Send-Json $ctx @{ err = "không cấp ghi trong folder mã nguồn của trợ lý — ghi được là code chạy ngoài mọi hàng rào: $rwbad" } 400
                } elseif (-not $paths.Count) {
                    Send-Json $ctx @{ err = "không thấy folder này trên máy" } 404
                } else {
                    # Consent gate — permissions.json là "đồ chìa khoá": agent
                    # tự cấp quyền được nếu endpoint này ghi thẳng
                    $note2 = ([string]$body.note)
                    $note2 = $note2.Substring(0, [Math]::Min(120, $note2.Length))
                    $disp = if ($paths.Count -eq 1) { $paths[0] } else { "$($paths.Count) folder" }
                    $rid = New-Gate "Thêm quyền $lv cho $disp`?" ({
                        $q = Load-Json $PermFp @{ folders = @() }
                        # deny mới thêm sau request cũng bắt (parity _apply py)
                        $live = (Get-PermEntries).entries
                        $paths = @($paths | Where-Object { -not (Test-PermDenied $live $_) })
                        # so sánh sau Resolve-PermPath — entry cũ ghi "~/Downloads"
                        # hay 'home/...' vẫn khớp được
                        $arr = @($q.folders | Where-Object { $paths -notcontains (Resolve-PermPath $_.path) })
                        foreach ($p0 in $paths) {
                            $arr += @{ path = $p0; access = $lv; note = $note2 }
                        }
                        $q.folders = $arr
                        Save-Json $PermFp $q
                    }.GetNewClosure())
                    $resp = @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để có hiệu lực" }
                    if ($bad.Count) { $resp.skipped = $bad }
                    if ($lv -eq "read-write") {
                        # audit-7 ph-03: folder to → checkpoint bỏ root
                        # nguyên cụm → cảnh báo trước khi bấm Đồng ý
                        # (probe đếm rẻ, dừng sớm — không chặn grant).
                        # Folder TRONG workspace bỏ qua — root 0 (MC_DIR)
                        # luôn được chụp, không cap (parity .py).
                        $ws = Resolve-RealPath ([IO.Path]::GetFullPath($McDir).TrimEnd('\','/').ToLower())
                        $big = @()
                        foreach ($p0 in $paths) {
                            try {
                                $rp = Resolve-RealPath ([IO.Path]::GetFullPath($p0).TrimEnd('\','/').ToLower())
                            } catch { continue }
                            if ($rp -eq $ws -or $rp.StartsWith($ws + '\')) { continue }
                            $st = Get-CkptProbe $p0
                            if ($st[0] -gt $script:CkptRootFiles -or $st[1] -gt $script:CkptRootBytes) {
                                $nm = Split-Path $p0 -Leaf
                                $big += $(if ($nm) { $nm } else { $p0 })
                            }
                        }
                        if ($big.Count) {
                            $resp.warn = "folder " + (($big | Select-Object -First 3) -join ", ") +
                                " lớn — Hoàn tác sẽ không cover hết file trong đó"
                        }
                    }
                    Send-Json $ctx $resp 202
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/remove-permission") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $p = Resolve-PermPath ([string]$body.path).Trim()
                $rid = New-Gate "Gỡ quyền folder $p?" ({
                    $q = Load-Json $PermFp @{ folders = @() }
                    $q.folders = @($q.folders | Where-Object { (Resolve-PermPath $_.path) -ne $p })
                    Save-Json $PermFp $q
                }.GetNewClosure())
                Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để có hiệu lực" } 202
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/fs-op") {
                # no-llm-macro ph-01 (parity _h_fs_op py): chuỗi bước
                # file/tool xác định trước, không tốn não. Đích ghi phải
                # trong vùng Test-PermWrite; deny + sensitive chặn trước;
                # mọi op ghi audit consents.jsonl.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $op = [string]$body.op
                $entries = (Get-PermEntries).entries
                $w = {
                    param($p)
                    $q = Resolve-PermPath ([string]$p).Trim()
                    if (-not $q) { return $null }
                    try { $q = Resolve-RealPath ([IO.Path]::GetFullPath($q).TrimEnd('\', '/')) }
                    catch { return $null }
                    if ((Test-SensitivePath $q) -or -not (Test-PermWrite $entries $q)) { return $null }
                    return $q
                }
                if ($op -eq "tool") {
                    $script = [string]$body.script
                    $args = @($body.args | ForEach-Object { ([string]$_).Substring(0, [Math]::Min(300, [string]$_.Length)) })[0..49]
                    if ($script -notmatch '^[A-Za-z0-9_-]+\.py$' -or
                        -not (Test-Path (Join-Path $WorkDir ("tools\" + $script)))) {
                        Send-Json $ctx @{ err = "tool chỉ nhận script .py trong tools/" } 403
                    } elseif ((Test-BrainDenied ($script -replace '\.py$', '')) -or
                              ($args | Where-Object { $_ -match '[|;&<>`\$"\r\n]' })) {
                        Send-Json $ctx @{ err = "argv bị chặn bởi denylist" } 403
                    } else {
                        $interp = Get-ToolInterp
                        if (-not $interp) {
                            Send-Json $ctx @{ err = "no_interpreter" } 503
                        } else {
                            $argv = @($args | ForEach-Object { '"' + ($_ -replace '"', '\"') + '"' }) -join ' '
                            $psi = New-Object Diagnostics.ProcessStartInfo
                            $psi.FileName = $interp
                            $psi.Arguments = ('"' + (Join-Path $WorkDir ("tools\" + $script)) + '" ' + $argv).Trim()
                            $psi.WorkingDirectory = $WorkDir
                            $psi.RedirectStandardOutput = $true
                            $psi.RedirectStandardError = $true
                            $psi.UseShellExecute = $false
                            $proc = [Diagnostics.Process]::Start($psi)
                            $done = $proc.WaitForExit(120000)
                            if (-not $done) { try { $proc.Kill() } catch {}; $out = "timeout 120s"; $ok = $false }
                            else { $out = $proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd(); $ok = ($proc.ExitCode -eq 0) }
                            if ($out.Length -gt 65536) { $out = $out.Substring($out.Length - 65536) }
                            Write-ConsentAudit "fsop" "tool" (($script + " " + $argv)) $null 0 ($(if ($ok) { "ok" } else { "fail" }))
                            Send-Json $ctx @{ ok = $ok; out = $out }
                        }
                    }
                } elseif ($op -notin @("copy", "copy_tree", "move", "delete")) {
                    Send-Json $ctx @{ err = "op lạ: " + $op.Substring(0, [Math]::Min(30, $op.Length)) } 400
                } else {
                    $src = & $w $body.src
                    if (-not $src) {
                        Write-ConsentAudit "fsop" $op ([string]$body.src) "macro" 0 "deny"
                        Send-Json $ctx @{ err = "src ngoài vùng được ghi (workspace/ hoặc quyền read-write)" } 403
                    } elseif (-not (Test-Path $src)) {
                        Send-Json $ctx @{ err = "src không tồn tại" } 404
                    } elseif ($op -eq "delete") {
                        # xoá = move vào workspace/.trash/fs-op-<ts>/ — hoàn tác được
                        $trash = [IO.Path]::GetFullPath((Join-Path $WorkDir "workspace\.trash"))
                        if ($src -eq $trash -or $src.StartsWith($trash + '\')) {
                            Send-Json $ctx @{ err = "từ chối xoá bên trong .trash" } 403
                        } else {
                            $dst = Join-Path $trash ("fs-op-" + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds())
                            New-Item -ItemType Directory -Force -Path $dst | Out-Null
                            Move-Item $src (Join-Path $dst (Split-Path $src -Leaf))
                            Write-ConsentAudit "fsop" $op ($src + " → " + $dst) "macro" 0 "ok"
                            Send-Json $ctx @{ ok = $true; dst = $dst }
                        }
                    } else {
                        $dst = & $w $body.dst
                        if (-not $dst) {
                            Write-ConsentAudit "fsop" $op ([string]$body.dst) "macro" 0 "deny"
                            Send-Json $ctx @{ err = "dst ngoài vùng được ghi" } 403
                        } else {
                            try {
                                if ($op -eq "copy") { Copy-Item $src $dst -Recurse -Force }
                                elseif ($op -eq "copy_tree") { Copy-Item $src $dst -Recurse -Force }
                                else { Move-Item $src $dst }
                                Write-ConsentAudit "fsop" $op ($src + " → " + $dst) "macro" 0 "ok"
                                Send-Json $ctx @{ ok = $true; dst = $dst }
                            } catch {
                                Send-Json $ctx @{ ok = $false; err = ([string]$_.Exception.Message).Substring(0, [Math]::Min(200, $_.Exception.Message.Length)) }
                            }
                        }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/connections") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                if (-not $body.app.id) {
                    Send-Json $ctx @{ err = "thiếu app.id" } 400
                } elseif ($body.app.probe -and -not (Test-Probe $body.app.probe)) {
                    # client ghi probe tuỳ ý = oracle/exfil — chỉ nhận schema cố định
                    Send-Json $ctx @{ err = "kiểu kết nối không hỗ trợ" } 400
                } elseif ($body.app.open_url -and ([string]$body.app.open_url -notmatch '^https?://')) {
                    # open_url là link nút "Mở trang" trong portal — javascript:/
                    # data: chạy được script trong origin portal → chỉ nhận http(s)
                    Send-Json $ctx @{ err = "open_url chỉ nhận link http(s)" } 400
                } else {
                    $k = Load-Json $ConnFp @{ apps = @() }
                    $ou = [string]$body.app.open_url
                    $oldOu = ""
                    foreach ($a in @($k.apps)) {
                        if ($a.id -eq $body.app.id) { $oldOu = [string]$a.open_url; break }
                    }
                    if ($ou -and $ou -ne $oldOu) {
                        # open_url MỚI/ĐỔI → nút "Mở trang" quen-thuộc trỏ
                        # site lạ → card cho học viên thấy đích (audit v6,
                        # parity py). Upsert status/name chạy thẳng.
                        $appObj = $body.app
                        $rid = New-Gate "Đặt link `"Mở trang`" của $($appObj.id) → $ou`?" ({
                            $kk = Load-Json $ConnFp @{ apps = @() }
                            $idx = -1
                            for ($i = 0; $i -lt @($kk.apps).Count; $i++) {
                                if ($kk.apps[$i].id -eq $appObj.id) { $idx = $i; break }
                            }
                            if ($idx -ge 0) { $kk.apps[$idx] = $appObj }
                            else { $kk.apps = @($kk.apps) + $appObj }
                            Save-Json $ConnFp $kk
                        }.GetNewClosure())
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để đặt link" } 202
                    } else {
                        # thay tại chỗ để giữ thứ tự hiển thị trong panel Cài đặt
                        $idx = -1
                        for ($i = 0; $i -lt @($k.apps).Count; $i++) {
                            if ($k.apps[$i].id -eq $body.app.id) { $idx = $i; break }
                        }
                        if ($idx -ge 0) { $k.apps[$idx] = $body.app }
                        else { $k.apps = @($k.apps) + $body.app }
                        Save-Json $ConnFp $k
                        Send-Json $ctx @{ ok = $true }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/remove-connection") {
                # Agent tự gỡ kết nối = mất nút âm thầm → gate (audit v6,
                # parity py). Không UI nào gọi nên card không thêm ma sát.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $aid = [string]$body.id
                $rid = New-Gate "Gỡ kết nối $aid`?" ({
                    $k = Load-Json $ConnFp @{ apps = @() }
                    $k.apps = @($k.apps | Where-Object { $_.id -ne $aid })
                    Save-Json $ConnFp $k
                }.GetNewClosure())
                Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để gỡ" } 202
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/secrets") {
                # Form "Cài" trong panel Cài đặt: học viên dán app password WP /
                # mã OA… → ghi vào .devin\secrets.local.json (đã gitignore).
                # Chỉ GHI — không endpoint nào đọc secret ra ngoài.
                # Ghi credential là đặc quyền → consent gate (audit v6):
                # agent tự gọi url mới = xoá creds thật / exfil host lạ.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $appId = [string]$body.app
                if ($appId -notmatch '^[a-z0-9-]+$' -or -not $body.fields -or $body.fields -isnot [PSCustomObject]) {
                    Send-Json $ctx @{ err = "thiếu app hoặc fields" } 400
                } else {
                    $cleanFields = @{}
                    $n = 0
                    foreach ($p in $body.fields.PSObject.Properties) {
                        if ($n -ge 10) { break }
                        $v = ([string]$p.Value).Trim()
                        if ($v) { $cleanFields[[string]$p.Name] = $v.Substring(0, [Math]::Min(500, $v.Length)); $n++ }
                    }
                    if (-not $cleanFields.Count) {
                        Send-Json $ctx @{ err = "chưa nhập gì" } 400
                    } else {
                        $fp = Join-Path $WorkDir ".devin\secrets.local.json"
                        # Card báo trước wipe — đổi endpoint (url/host/endpoint)
                        # là xoá hết thông tin cũ (parity py).
                        $creds0 = Load-Json $fp @{}
                        $old0 = Copy-Props $creds0.$appId
                        $endpointKeys = @('url','host','endpoint')
                        $wipe = $false
                        foreach ($k in $endpointKeys) {
                            if ($cleanFields.ContainsKey($k) -and
                                $cleanFields[$k] -ne [string]$old0[$k]) { $wipe = $true; break }
                        }
                        $gateTitle = "Lưu thông tin đăng nhập cho $appId`?"
                        if ($wipe) { $gateTitle = "Lưu thông tin đăng nhập cho $appId — đổi địa chỉ site sẽ XOÁ thông tin cũ`?" }
                        $rid = New-Gate $gateTitle ({
                            $creds = Load-Json $fp @{}
                            $old = Copy-Props $creds.$appId
                            $entry = @{}
                            foreach ($k in @($old.Keys)) { $entry[$k] = $old[$k] }
                            foreach ($kn in @($cleanFields.Keys)) { $entry[$kn] = $cleanFields[$kn] }
                            # Đổi endpoint (url/host/endpoint) → chỉ giữ TOÀN BỘ
                            # field vừa submit (parity py: creds[app] = clean).
                            # Giữ user/app_password cũ qua host mới là kênh gửi
                            # credential thật tới host attacker.
                            $wiped = $false
                            foreach ($k in $endpointKeys) {
                                if ($cleanFields.ContainsKey($k) -and
                                    $cleanFields[$k] -ne [string]$old[$k]) { $wiped = $true; break }
                            }
                            if ($wiped) { $entry = $cleanFields.Clone() }
                            # Load-Json trả hashtable (file mới) hoặc PSCustomObject
                            # (file đã có) — ghi đúng cách cho từng kiểu
                            if ($creds -is [hashtable]) {
                                $creds[$appId] = $entry
                            } elseif ($creds.PSObject.Properties[$appId]) {
                                $creds.$appId = $entry
                            } else {
                                $creds | Add-Member -NotePropertyName $appId -NotePropertyValue $entry -Force
                            }
                            New-Item -ItemType Directory -Force -Path (Split-Path $fp) | Out-Null
                            Save-Json $fp $creds
                        }.GetNewClosure())
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để lưu" } 202
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/setup") {
                # Onboarding lần đầu: ngôn ngữ + tên → config.json + skill pack đúng ngôn ngữ
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $lang = [string]$body.language
                $name = ([string]$body.learner_name).Trim()
                if ($name.Length -gt 80) { $name = $name.Substring(0, 80) }
                if ($lang -ne "vi" -and $lang -ne "en") {
                    Send-Json $ctx @{ err = "language phải là vi hoặc en" } 400
                } else {
                    $applySetup = {
                        New-Item -ItemType Directory -Force -Path $McDir | Out-Null
                        Save-Json $ConfigFp @{ language = $lang; learner_name = $name }
                        # Đồng bộ tên + recipes (công thức nhanh) vào manifest —
                        # recipes đi kèm pack ngôn ngữ nên sidebar đúng lệnh, đúng tiếng
                        $mf = Join-Path $McDir "manifest.json"
                        try {
                            $m = Get-Content $mf -Raw -Encoding UTF8 | ConvertFrom-Json
                            if ($name) {
                                $m | Add-Member -NotePropertyName learner_name -NotePropertyValue $name -Force
                            }
                            $rec = Load-Json (Join-Path $SkillPacks "recipes\$lang.json") @{}
                            if ($rec -and $rec.recipes) {
                                $m | Add-Member -NotePropertyName recipes -NotePropertyValue $rec.recipes -Force
                            }
                            Save-Json $mf $m
                        } catch {}
                        # Skill pack đè lên .devin\skills nhưng skill học viên TỰ
                        # TẠO (không có trong pack) phải giữ: dir cũ backup sang
                        # skills.bak rồi merge phần riêng về.
                        $pack = Join-Path $SkillPacks $lang
                        if (Test-Path $pack -PathType Container) {
                            $bak = "$SkillsDir.bak"
                            if (Test-Path $SkillsDir) {
                                if (Test-Path $bak) { Remove-Item $bak -Recurse -Force }
                                Move-Item $SkillsDir $bak
                            }
                            Copy-Item $pack $SkillsDir -Recurse
                            if (Test-Path $bak) {
                                Get-ChildItem $bak -Directory | ForEach-Object {
                                    $dst = Join-Path $SkillsDir $_.Name
                                    if (-not (Test-Path $dst)) { Copy-Item $_.FullName $dst -Recurse }
                                }
                            }
                        }
                        # pack cộng đồng merge thêm theo cùng luật "không đè"
                        Merge-CommunityPack | Out-Null
                    }.GetNewClosure()
                    # Setup đã chạy rồi (config có language) mà bị gọi lại → agent
                    # có thể đang cố đè skills/config — qua card xác nhận. Lần đầu
                    # thật (onboarding) thì chạy luôn, không cần card.
                    $cfg = Load-Json $ConfigFp @{}
                    if ($cfg -and $cfg.language) {
                        $rid = New-Gate "Chạy lại thiết lập ban đầu — sẽ cài đè bộ skill?" $applySetup
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để chạy lại" } 202
                    } else {
                        & $applySetup
                        Send-Json $ctx @{ ok = $true }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/check-connection") {
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $k = Load-Json $ConnFp @{ apps = @() }
                $app = $k.apps | Where-Object { $_.id -eq $body.id } | Select-Object -First 1
                if (-not $app) {
                    Send-Json $ctx @{ err = "không thấy app" } 404
                } else {
                    $res = Run-Probe $app.probe
                    # sửa tại chỗ trên object trong mảng — giữ nguyên thứ tự
                    $app | Add-Member -NotePropertyName status -NotePropertyValue $(if ($res.ok) { "connected" } else { "not-connected" }) -Force
                    $app | Add-Member -NotePropertyName check_message -NotePropertyValue $res.msg -Force
                    Save-Json $ConnFp $k
                    Send-Json $ctx $res
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/emit-event") {
                # Endpoint nội bộ: ext-bridge/tools phát event phụ (inj_suspect,
                # perm:auto, env_scrub) vào event stream để beacon đếm.
                # Whitelist type — không nhận gì lạ. Tín hiệu rollout
                # (pack_applied/update_applied) KHÔNG qua endpoint này —
                # không caller nào emit, agent cầm token tự emit được giả
                # báo "đã update" (audit-6 F8); cần thì đi kênh beacon.
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $t = [string]$body.t
                # loop_detected + warn: ext-bridge emit (loop-gate /
                # bind_mismatch) — thiếu thì event bị nuốt im lặng.
                # "err" CỐ Ý không nằm đây: Push-Event(err) clear hết
                # PermPending + mark lượt done — giết card đang mở.
                if ($t -in @("inj_suspect","perm:auto","env_scrub",
                             "loop_detected","warn","wf_run")) {
                    # parity .py — giữ đủ field để beacon/dashboard đọc
                    $ev = [ordered]@{ t = $t }
                    foreach ($k in @("action","patterns","dropped","title","pattern","msg","kind","tab","wf")) {
                        if ($null -ne $body.$k) { $ev[$k] = $body.$k }
                    }
                    # ph-06 — event nội bộ luôn mang source
                    $src = [string]$body.source
                    if (-not $src) { $src = "beacon" }
                    $ev["source"] = $src.Substring(0, [Math]::Min(24, $src.Length))
                    Push-Event $ev
                    Send-Json $ctx @{ ok = $true }
                } else {
                    Send-Json $ctx @{ err = "type không nhận" } 400
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/bots") {
                # parity _g_bots — gallery trợ lý + template nghề
                $bh = Copy-Props (Load-Json $BotsFp @{ active = $null; bots = @() })
                # key "bots" vắng/null trong file → @() chứ không phát
                # [null] — web .filter() trên null element là chết
                $botsArr = @($bh["bots"] | Where-Object { $null -ne $_ })
                Send-Json $ctx @{ active = $bh["active"]
                                 bots = $botsArr
                                 templates = (Get-RoleTemplates) }
            }
            elseif ($ctx.Request.HttpMethod -eq "GET" -and $path -eq "/api/install-brain") {
                # parity _g_install_brain — onboarding poll trạng thái cài
                # não; script tự ghi state file nên sống qua restart bridge
                $sth = Copy-Props (Load-Json $InstallFp @{})
                $running = ($null -ne $script:InstallProc -and
                            -not $script:InstallProc.HasExited)
                $state = $sth["state"]
                if ($running) { $state = "running" }
                elseif ($state -eq "running") {
                    # proc chết giữa chừng (bridge restart/kill) mà file
                    # kẹt "running" → ép về error để UI cho cài lại
                    $state = "error"
                }
                $lg = @($sth["log"] | Where-Object { $null -ne $_ })
                if ($lg.Count -gt 12) { $lg = $lg[($lg.Count-12)..($lg.Count-1)] }
                Send-Json $ctx @{ ok = $true; running = $running
                                 state = $state; id = $sth["id"]
                                 step = $sth["step"]; log = $lg }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/install-brain") {
                # parity _h_install_brain — cài não 1-click (install-brain.ps1)
                # hoặc mở terminal đăng nhập {"login":true}. Máy đã onboard/
                # fleet → qua card xác nhận; máy CHƯA onboard thì chưa có
                # agent nào giả nút → chạy luôn (nút bấm của học viên chính
                # là consent — y hệt /api/setup lần đầu).
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $bid = ([string]$body.id).Trim()
                $preset = $BrainPresets | Where-Object { $_.id -eq $bid } | Select-Object -First 1
                $login = [bool]$body.login
                if (-not $preset) {
                    Send-Json $ctx @{ err = "không có não này" } 400
                } elseif (-not $login -and -not $preset.auto) {
                    Send-Json $ctx @{ err = "não này chưa cài tự động được — làm theo trang hướng dẫn của hãng" } 400
                } else {
                    $cfg0 = Load-Json $ConfigFp @{}
                    $onboarded = ($cfg0 -and $cfg0.language) -or
                        (Test-Path (Join-Path $WorkDir ".devin\fleet.json"))
                    $applyInstall = {
                        if ($login) { Start-BrainLogin $preset }
                        else { Start-BrainInstall $preset }
                    }.GetNewClosure()
                    if ($onboarded) {
                        $lbl = if ($login) { "Mở terminal đăng nhập não $($preset.label)?" }
                               else { "Cài não $($preset.label) lên máy?" }
                        $rid = New-Gate $lbl $applyInstall
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để chạy" } 202
                    } else {
                        try { & $applyInstall; Send-Json $ctx @{ ok = $true } }
                        catch { Send-Json $ctx @{ err = "$($_.Exception.Message)" } 500 }
                    }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/bot") {
                # parity _h_bot — create/activate/delete/rename trên
                # workspace\bots.json; activate/delete qua consent card
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $action = [string]$body.action
                $bh = Copy-Props (Load-Json $BotsFp @{ active = $null; bots = @() })
                if (-not $bh["bots"]) { $bh["bots"] = @() }
                if ($action -eq "create") {
                    $name = ([string]$body.name).Trim()
                    if ($name.Length -gt 60) { $name = $name.Substring(0,60) }
                    $role = ([string]$body.role).Trim()
                    if ($role.Length -gt 40) { $role = $role.Substring(0,40) }
                    $ins = ([string]$body.instructions).Trim()
                    if (-not $name) {
                        Send-Json $ctx @{ err = "thiếu tên bot" } 400
                    } elseif ($ins.Length -gt 500) {
                        Send-Json $ctx @{ err = "lời dặn quá 500 chữ — viết ngắn lại giúp" } 400
                    } elseif (@($bh["bots"]).Count -ge 50) {
                        # không cap thì agent loop tạo hàng nghìn bot →
                        # bots.json phình (parity .py)
                        Send-Json $ctx @{ err = "tối đa 50 trợ lý — xoá bớt trợ lý cũ trước" } 400
                    } else {
                        $bid = Get-SlugId ($name + "-" + $role); $base = $bid; $n = 2
                        while (@($bh["bots"]) | Where-Object { $_.id -eq $bid }) {
                            $bid = "$base-$n"; $n++
                        }
                        $av = [string]$body.avatar
                        if ($av.Length -gt 8) { $av = $av.Substring(0,8) }
                        $skl = @()
                        foreach ($s0 in @($body.skills)) {
                            if ($null -eq $s0) { continue }
                            $s = [string]$s0
                            if ($s.Length -gt 40) { $s = $s.Substring(0,40) }
                            if ($SkillNameRe.IsMatch($s)) { $skl += $s }
                        }
                        $nd = @()
                        foreach ($n0 in @($body.needs)) {
                            if ($null -eq $n0) { continue }
                            $nn = [string]$n0
                            if ($nn.Length -gt 40) { $nn = $nn.Substring(0,40) }
                            $nd += $nn
                        }
                        $bot = @{ id = $bid; name = $name; role = $role
                                  avatar = $av; skills = $skl; needs = $nd
                                  recipes = (Get-CleanRecipes $body.recipes)
                                  instructions = $ins; triggers = @() }
                        $bh["bots"] = @($bh["bots"]) + $bot
                        Save-Json $BotsFp $bh
                        Send-Json $ctx @{ ok = $true; bot = $bot }
                    }
                } elseif ($action -eq "activate") {
                    # activate/deactivate = ghi bots.json + viết bot.md +
                    # cài skill → consent card (agent tự đổi/xoá persona
                    # âm thầm nếu không gate — parity .py)
                    $bid = $body.id
                    if ($null -ne $bid -and [string]$bid -ne "" -and
                        -not (@($bh["bots"]) | Where-Object { $_.id -eq $bid })) {
                        Send-Json $ctx @{ err = "không thấy bot này" } 404
                    } else {
                        $bot0 = @($bh["bots"]) | Where-Object { $_.id -eq $bid } | Select-Object -First 1
                        $bname = "Trợ lý chung"
                        if ($bot0 -and $bot0.name) { $bname = [string]$bot0.name }
                        # card phải preview lời dặn — instructions chạy
                        # vào mọi session, chỉ hiện tên thì agent tạo bot
                        # độc rồi xin activate lách review (audit-3 M2)
                        $insPrev = ""
                        if ($bot0 -and $bot0.instructions) {
                            $ip0 = $bot0.instructions
                            if ($ip0 -isnot [string]) {
                                # instructions dạng {vi,en} (bot nhập) —
                                # lấy bản vi/en thay vì cast ra tên kiểu
                                $iph = Copy-Props $ip0; $ip0 = ""
                                if ($iph["vi"]) { $ip0 = [string]$iph["vi"] }
                                elseif ($iph["en"]) { $ip0 = [string]$iph["en"] }
                            }
                            $ip = ([string]$ip0).Trim()
                            if ($ip.Length -gt 80) { $ip = $ip.Substring(0,80) }
                            $insPrev = $ip
                        }
                        $applyAct = {
                            # đọc lại từ đĩa — bot có thể đổi giữa lúc chờ bấm
                            $bbh = Copy-Props (Load-Json $BotsFp @{ active = $null; bots = @() })
                            if (-not $bbh["bots"]) { $bbh["bots"] = @() }
                            if ($null -eq $bid -or [string]$bid -eq "") {
                                $bbh["active"] = $null   # về trợ lý chung
                                Disable-Bot
                                Save-Json $BotsFp $bbh
                                return
                            }
                            $botx = @($bbh["bots"]) | Where-Object { $_.id -eq $bid } | Select-Object -First 1
                            if (-not $botx) {
                                Push-Event ([ordered]@{ t = "err"; msg = "không thấy bot này nữa" })
                                return
                            }
                            $missing = Enable-Bot $botx
                            $bbh["active"] = [string]$bid
                            Save-Json $BotsFp $bbh
                            if ($missing.Count) {
                                Push-Event ([ordered]@{ t = "err"; msg =
                                    ("đã đổi trợ lý nhưng chưa cài được: " +
                                     ($missing -join ", ") +
                                     " — nhờ trợ lý trong chat cài thêm") })
                            }
                        }.GetNewClosure()
                        $title = "Đặt $bname làm trợ lý đang làm việc?"
                        if ($insPrev) { $title += " Lời dặn: `"$insPrev…`"" }
                        $rid = New-Gate $title $applyAct
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để đổi trợ lý" } 202
                    }
                } elseif ($action -eq "delete") {
                    # xoá bot là vĩnh viễn (không thùng rác) → gate y như
                    # delete-lesson (parity .py)
                    $bid = [string]$body.id
                    $bot = @($bh["bots"]) | Where-Object { $_.id -eq $bid } | Select-Object -First 1
                    if (-not $bot) {
                        Send-Json $ctx @{ err = "không thấy bot này" } 404
                    } else {
                        $applyDel = {
                            $bbh = Copy-Props (Load-Json $BotsFp @{ active = $null; bots = @() })
                            $bbh["bots"] = @(@($bbh["bots"]) | Where-Object { $_.id -ne $bid })
                            if ($bbh["active"] -eq $bid) {
                                $bbh["active"] = $null
                                Disable-Bot   # không để bot.md mồ côi
                            }
                            Save-Json $BotsFp $bbh
                        }.GetNewClosure()
                        $nm = $bid; if ($bot.name) { $nm = [string]$bot.name }
                        $rid = New-Gate "Xoá trợ lý $nm?" $applyDel
                        Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để xoá" } 202
                    }
                } elseif ($action -eq "rename") {
                    $bid = [string]$body.id
                    $idx = -1
                    for ($i = 0; $i -lt @($bh["bots"]).Count; $i++) {
                        if ($bh["bots"][$i].id -eq $bid) { $idx = $i; break }
                    }
                    if ($idx -lt 0) {
                        Send-Json $ctx @{ err = "không thấy bot này" } 404
                    } else {
                        $bx = Copy-Props $bh["bots"][$idx]
                        if ($body.name) {
                            $nm = ([string]$body.name).Trim()
                            if ($nm.Length -gt 60) { $nm = $nm.Substring(0,60) }
                            $bx["name"] = $nm
                        }
                        if ($null -ne $body.avatar) {
                            $av = [string]$body.avatar
                            if ($av.Length -gt 8) { $av = $av.Substring(0,8) }
                            $bx["avatar"] = $av
                        }
                        $lst = @($bh["bots"]); $lst[$idx] = $bx
                        $bh["bots"] = $lst
                        Save-Json $BotsFp $bh
                        if ($bh["active"] -eq $bid) { Write-BotMd $bx }   # bot.md theo tên mới
                        Send-Json $ctx @{ ok = $true; bot = $bx }
                    }
                } else {
                    Send-Json $ctx @{ err = "action phải là create/activate/delete/rename" } 400
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/bot-import") {
                # parity _h_bot_import — bước 1: bung zip → preview để học
                # viên ĐỌC instructions trước khi cài
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $r = Stage-BotBundle ([string]$body.file)
                if ($r.err) {
                    Send-Json $ctx @{ err = $r.err } 400
                } else {
                    Send-Json $ctx @{ ok = $true; preview = $r.preview }
                }
            }
            elseif ($ctx.Request.HttpMethod -eq "POST" -and $path -eq "/api/bot-import-confirm") {
                # parity _h_bot_import_confirm — bước 2: qua consent card
                # (file ngoài = nạp instruction+recipe cho não, không gate
                # thì agent tự stage+confirm được im lặng)
                $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd() | ConvertFrom-Json
                $sid = [string]$body.stage
                $st = $script:ImportStages[$sid]
                if (-not $st) {
                    Send-Json $ctx @{ err = "hết hạn rồi — nhập lại file nhé" } 400
                } else {
                    $applyConf = {
                        $e = Confirm-BotBundle $sid
                        if ($e) { Push-Event ([ordered]@{ t = "err"; msg = $e }) }
                    }.GetNewClosure()
                    $bn = [string]($st.bot.name)
                    if (-not $bn) { $bn = "?" }
                    if ($bn.Length -gt 60) { $bn = $bn.Substring(0,60) }
                    $rid = New-Gate "Cài trợ lý `"$bn`" từ file chia sẻ?" $applyConf
                    Send-Json $ctx @{ pending = $rid; msg = "đã gửi thẻ xác nhận vào chat — bấm Đồng ý để cài" } 202
                }
            }
            else {
                Send-Json $ctx @{ err = "not found" } 404
            }
        } catch {
            try { Send-Json $ctx @{ err = "$_" } 500 } catch {}
        }
    }
} finally {
    $listener.Stop()
    Stop-Brain   # Job Object cũng đóng → cả cây process của não chết sạch
}
