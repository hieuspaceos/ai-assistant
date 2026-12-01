# vmgate2.ps1 — GATE retire-ps1 ph-02 trên VM win11-test (chạy ADMIN).
# Kéo code mới từ host, boot start.bat thật trên C:\TroLyAI, verify:
# bridge 7682, portal 8080 (127.0.0.1 + localhost/[::1]), não dưới
# troly-agent, không còn powershell parity .ps1. In PASS/FAIL.
$base = "http://10.0.2.2:8799"
$log = "C:\Windows\Temp\vmgate2.log"
"" | Set-Content $log -Encoding UTF8
function L($m) { $line = "vmgate2: $m"; $line | Add-Content $log -Encoding UTF8; Write-Host $line }
function Bail($m) { L "FAIL $m"; throw "__bail__" }
try {
    $app = "C:\TroLyAI"
    if (-not (Test-Path "$app\tools\chat-bridge.py")) { Bail "khong co $app" }
    if (-not (Test-Path "$app\python\pythonw.exe")) { Bail "khong co pythonw.exe" }

    # --- kéo code mới ---
    foreach ($f in @("start.bat", "tools/read-brain.py",
                     "tools/chat-terminal.py", "tools/serve.py",
                     "tools/chat-bridge.py", "tools/agent_spawn.py",
                     "tools/cmd_deny.py")) {
        Invoke-WebRequest "$base/$f" -OutFile "$app\$f"
    }
    Invoke-WebRequest "$base/tests/fakebrain.py" -OutFile "C:\Windows\Temp\fakebrain.py"
    L "files ok"

    # --- fakebrain.exe = não (cmd_deny chặn python) ---
    $fb = "C:\Windows\Temp\fb"
    if (-not (Test-Path "$fb\fakebrain.exe")) { Bail "thieu $fb\fakebrain.exe - chay vmgate.ps1 (ph-01) truoc" }
    icacls C:\Windows\Temp\fakebrain.py /grant "troly-agent:(RX)" /Q | Out-Null
    icacls $app /grant "troly-agent:(OI)(CI)RX" /T /Q | Out-Null
    @{ id = "fake"; cmd = "fakebrain"; args = @("C:\Windows\Temp\fakebrain.py") } |
        ConvertTo-Json -Compress | Set-Content "$app\brain.json" -Encoding UTF8

    # --- giết instance portable đang chạy (prod 7682/7684/8080) ---
    # Listener http.sys (chat-bridge.ps1/serve.ps1 dùng HttpListener) hiện
    # OwningProcess=4 (System) → Stop-Process 4 im lặng fail → phải giết
    # theo tên+cmdline ngoài kill theo port.
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -match "tools\\(chat-bridge|chat-terminal|beacon|serve|read-brain|term-gate)\.ps1" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }
    Get-CimInstance Win32_Process |
        Where-Object { ($_.Name -eq "python.exe" -or $_.Name -eq "pythonw.exe") -and
                       $_.CommandLine -match "chat-bridge\.py|serve\.py|ext-bridge\.py|beacon\.py|chat-terminal\.py" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }
    foreach ($port in 7682, 7684, 8080, 7681, 7699) {
        Get-NetTCPConnection -LocalPort $port -State Listen -EA SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
    }
    Get-Process fakebrain, ttyd -EA SilentlyContinue | Stop-Process -Force
    Start-Sleep 1
    L "da giet instance cu"

    # --- boot start.bat thật ---
    $env:PATH = "$fb;" + $env:PATH
    $bp = Start-Process "cmd.exe" -PassThru -WindowStyle Hidden `
          -WorkingDirectory $app -ArgumentList "/c","$app\start.bat"
    L "start.bat pid=$($bp.Id)"

    # --- bridge :7682 ---
    $ok = $false
    for ($i = 0; $i -lt 90 -and -not $ok; $i++) {
        try {
            if ((Invoke-RestMethod "http://127.0.0.1:7682/api/health" -TimeoutSec 2).ok) { $ok = $true }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ok) { Bail "bridge :7682 khong len" }
    L "bridge :7682 OK"

    # --- portal :8080 cả IPv4 + IPv6 localhost ---
    try { Invoke-WebRequest "http://127.0.0.1:8080/web/" -TimeoutSec 5 -UseBasicParsing | Out-Null; L "portal 127.0.0.1 OK" }
    catch { Bail "portal 127.0.0.1:8080 fail: $_" }
    try { Invoke-WebRequest "http://localhost:8080/web/" -TimeoutSec 5 -UseBasicParsing | Out-Null; L "portal localhost OK" }
    catch { Bail "portal localhost:8080 fail (::1?): $_" }

    # --- não dưới troly-agent ---
    Start-Sleep 3
    $fp = Get-CimInstance Win32_Process -Filter "Name='fakebrain.exe'" | Select-Object -First 1
    if (-not $fp) { Bail "khong thay fakebrain.exe - nao khong spawn" }
    $owner = (Invoke-CimMethod -InputObject $fp -MethodName GetOwner).User
    if ($owner -ne "troly-agent") { Bail "fakebrain chay duoi '$owner' khong phai troly-agent" }
    L "nao duoi troly-agent OK (pid=$($fp.ProcessId))"

    # --- không còn powershell parity ---
    $ps = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -match "tools\\(read-brain|chat-bridge|chat-terminal|beacon|serve)\.ps1" }
    if ($ps) { Bail "con powershell parity: $(($ps | ForEach-Object { $_.CommandLine }) -join ' ; ')" }
    L "khong con ps1 parity"

    # --- cửa sổ process tồn tại (pythonw nền) ---
    foreach ($pat in "chat-bridge.py", "serve.py", "ext-bridge.py") {
        $q = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
            Where-Object { $_.CommandLine -match [regex]::Escape($pat) }
        if (-not $q) { Bail "khong thay $pat chay nen" }
    }
    L "3 process nen (bridge/serve/ext) OK"
    L "PASS ph-02 — start.bat full %PY% tren VM"
} catch {
    if ("$_" -ne "__bail__") { L "FAIL exception: $_" }
}
