# vmgate.ps1 — GATE retire-ps1 ph-01 trên VM win11-test (chạy ADMIN).
# Kéo code mới từ host (10.0.2.2:8799 = http.server trên repo mac),
# setup troly-agent, chạy chat-bridge.py trong cwd RIÊNG C:\Windows\Temp\tb
# (cô lập khỏi app thật: không đụng brain.json/.logs/token của nó),
# verify pong:troly-agent. Xong in PASS/FAIL.
$base = "http://10.0.2.2:8799"
$log = "C:\Windows\Temp\vmgate.log"
"" | Set-Content $log -Encoding UTF8
function L($m) { $line = "vmgate: $m"; $line | Add-Content $log -Encoding UTF8; Write-Host $line }
function Bail($m) { L "FAIL $m"; throw "__bail__" }
try {
    # --- app dir từ process chat-bridge.ps1 đang chạy ---
    $p = Get-CimInstance Win32_Process |
         Where-Object { $_.CommandLine -match "chat-bridge\.ps1" } |
         Select-Object -First 1
    if (-not $p) { Bail "khong thay process chat-bridge.ps1" }
    $m = [regex]::Match($p.CommandLine, '([A-Za-z]:[^"]*?tools)\\chat-bridge\.ps1')
    if (-not $m.Success) { Bail "khong parse duoc app dir: $($p.CommandLine)" }
    $app = Split-Path $m.Groups[1].Value
    L "app=$app"

    # --- kéo code mới ---
    Invoke-WebRequest "$base/tools/agent_spawn.py" -OutFile "$app\tools\agent_spawn.py"
    Invoke-WebRequest "$base/tools/chat-bridge.py" -OutFile "$app\tools\chat-bridge.py"
    Invoke-WebRequest "$base/tests/fakebrain.py" -OutFile "C:\Windows\Temp\fakebrain.py"
    if (-not (Test-Path "$app\python\python.exe")) { Bail "khong co python\python.exe" }
    L "files ok"

    # --- setup user hạn chế (idempotent) ---
    powershell -NoProfile -ExecutionPolicy Bypass -File "$app\tools\setup-agent-user.ps1" | Out-Null
    $cred = "$app\.devin\agent-user.cred"
    L "setup done; cred=$(Test-Path $cred)"

    icacls C:\Windows\Temp\fakebrain.py /grant "troly-agent:(RX)" /Q | Out-Null

    # --- fakebrain.exe = python.exe đổi tên (cmd_deny chặn 'python') ---
    Get-Process fakebrain -EA SilentlyContinue | Stop-Process -Force
    $fb = "C:\Windows\Temp\fb"
    if (Test-Path $fb) { cmd /c "rmdir /s /q `"$fb`"" }
    New-Item $fb -ItemType Directory | Out-Null
    Copy-Item "$app\python\*" $fb -Recurse -Force
    Rename-Item "$fb\python.exe" "fakebrain.exe"
    icacls $fb /grant "troly-agent:(OI)(CI)RX" /T /Q | Out-Null
    L "fakebrain.exe ok"

    # --- cwd riêng cho test bridge ---
    $tb = "C:\Windows\Temp\tb"
    if (Test-Path $tb) { cmd /c "rmdir /s /q `"$tb`"" }
    New-Item "$tb\.devin" -ItemType Directory -Force | Out-Null
    Copy-Item $cred "$tb\.devin\agent-user.cred" -Force
    icacls $tb /grant "troly-agent:(OI)(CI)RX" /T /Q | Out-Null
    @{ id = "fake"; cmd = "fakebrain"; args = @("C:\Windows\Temp\fakebrain.py") } |
        ConvertTo-Json -Compress | Set-Content "$tb\brain.json" -Encoding UTF8

    # --- spawn chat-bridge.py :7699 cwd=$tb ---
    Get-NetTCPConnection -LocalPort 7699 -State Listen -EA SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
    Start-Sleep -Milliseconds 500
    $env:PATH = "$fb;$app\python;" + $env:PATH
    $bp = Start-Process "$app\python\python.exe" -PassThru -WindowStyle Hidden `
          -WorkingDirectory $tb -RedirectStandardOutput C:\Windows\Temp\br.out `
          -RedirectStandardError C:\Windows\Temp\br.err `
          -ArgumentList "$app\tools\chat-bridge.py","7699","$tb"
    L "bridge pid=$($bp.Id)"

    $tok = $null
    for ($i = 0; $i -lt 40 -and -not $tok; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Path "$tb\.devin\bridge.token") {
            $tok = (Get-Content "$tb\.devin\bridge.token" -Raw).Trim()
        }
    }
    if (-not $tok) { Bail "bridge khong sinh token" }

    $ready = $false
    for ($i = 0; $i -lt 90 -and -not $ready; $i++) {
        try {
            $h = Invoke-RestMethod "http://127.0.0.1:7699/api/health" -TimeoutSec 2
            if ($h.ok) {
                $ev = (Invoke-RestMethod "http://127.0.0.1:7699/api/poll?since=0&token=$tok" -TimeoutSec 2).events
                if ($ev | Where-Object { $_.t -eq "ready" }) { $ready = $true }
            }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) {
        L "bridge chua ready"
        if (Test-Path C:\Windows\Temp\br.out) { Get-Content C:\Windows\Temp\br.out -Tail 25 | ForEach-Object { L "OUT $_" } }
        if (Test-Path C:\Windows\Temp\br.err) { Get-Content C:\Windows\Temp\br.err -Tail 25 | ForEach-Object { L "ERR $_" } }
        Bail "khong ready"
    }
    L "ready ok"

    $evs = (Invoke-RestMethod "http://127.0.0.1:7699/api/poll?since=0&token=$tok" -TimeoutSec 5).events
    if ($evs | Where-Object { $_.t -eq "err" -and $_.msg -match "sandbox" }) {
        Bail "bridge degrade ve spawn thuong (co event err sandbox)"
    }

    Invoke-RestMethod "http://127.0.0.1:7699/api/prompt?token=$tok" -Method Post `
        -ContentType "application/json" -Body '{"text":"hi"}' -TimeoutSec 5 | Out-Null
    $done = $false; $pong = $false
    for ($i = 0; $i -lt 60 -and -not $done; $i++) {
        $evs = (Invoke-RestMethod "http://127.0.0.1:7699/api/poll?since=0&token=$tok" -TimeoutSec 3).events
        foreach ($e in $evs) {
            if ($e.t -eq "text" -and $e.text -match "^pong:") { $pong = $e.text; $done = $true }
            if ($e.t -eq "done") { $done = $true }
        }
        if (-not $done) { Start-Sleep -Milliseconds 500 }
    }
    if (-not $pong) {
        ($evs | Select-Object -Last 15) | ForEach-Object { L ("EV " + ($_ | ConvertTo-Json -Compress -Depth 5)) }
        Bail "khong thay pong (events o tren)"
    }
    if ($pong -ne "pong:troly-agent") { Bail "pong sai user: $pong" }
    L "PONG = $pong"

    # --- kill bridge → cây não phải chết (Job Object) ---
    Stop-Process -Id $bp.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep 2
    if (Get-Process fakebrain -ErrorAction SilentlyContinue) {
        Bail "fakebrain con mo coi sau khi bridge chet"
    }
    L "khong process mo coi"
    L "PASS — sandbox ctypes OK tren VM"
} catch {
    if ("$_" -ne "__bail__") { L "FAIL exception: $_" }
}
