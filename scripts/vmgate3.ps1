# vmgate3.ps1 — GATE win-firstclass trên VM win11-test (chạy ADMIN).
# Kéo code mới từ host (10.0.2.2:8799 = http.server trên repo mac),
# boot start.bat thật trên C:\TroLyAI, verify shortcut/autostart/tray/
# uninstall entry, toggle autostart qua /api/config, rồi uninstall và
# kiểm không sót integration. In PASS/FAIL.
$base = "http://10.0.2.2:8799"
$log = "C:\Windows\Temp\vmgate3.log"
"" | Set-Content $log -Encoding UTF8
function L($m) { $line = "vmgate3: $m"; $line | Add-Content $log -Encoding UTF8; Write-Host $line }
function Bail($m) { L "FAIL $m"; throw "__bail__" }
function Stop-AppProcesses($app) {
    Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -and
            $_.CommandLine.IndexOf($app, [StringComparison]::OrdinalIgnoreCase) -ge 0 } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }
    Get-Process ttyd,fakebrain -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
}
try {
    $app = "C:\TroLyAI"
    if (-not (Test-Path "$app\tools\chat-bridge.py")) { Bail "khong co $app" }
    if (-not (Test-Path "$app\python\pythonw.exe")) { Bail "khong co pythonw.exe" }

    foreach ($f in @("start.bat", "tools/win_integrate.py", "tools/tray.py",
                     "tools/uninstall.py", "tools/chat-bridge.py",
                     "web/troly.ico")) {
        Invoke-WebRequest "$base/$f" -OutFile "$app\$f" -UseBasicParsing
    }
    L "files ok"

    # Dọn instance cũ trước khi boot thật.
    Stop-AppProcesses $app
    foreach ($port in 7682, 7684, 8080, 7681) {
        Get-NetTCPConnection -LocalPort $port -State Listen -EA SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
    }
    Start-Sleep 1

    # Bắt đầu sạch integration cũ nếu có — test đo đúng thứ ensure tạo ra.
    $programs = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
    $menu = Join-Path $programs "Trợ Lý AI"
    $startupLnk = Join-Path $programs "Startup\Trợ Lý AI.lnk"
    $desktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Trợ Lý AI.lnk"
    Remove-Item $startupLnk,$desktopLnk -Force -EA SilentlyContinue
    if (Test-Path $menu) { cmd /c "rmdir /s /q `"$menu`"" }
    reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\TroLyAI" /f 2>$null | Out-Null

    # --- boot start.bat thật ---
    $bp = Start-Process "cmd.exe" -PassThru -WindowStyle Hidden `
          -WorkingDirectory $app -ArgumentList "/c","$app\start.bat"
    L "start.bat pid=$($bp.Id)"

    $ok = $false
    for ($i = 0; $i -lt 90 -and -not $ok; $i++) {
        try {
            if ((Invoke-RestMethod "http://127.0.0.1:7682/api/health" -TimeoutSec 2).ok) { $ok = $true }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ok) { Bail "bridge :7682 khong len" }
    L "bridge :7682 OK"

    # --- shortcut + autostart + uninstall entry ---
    $menuLnk = Join-Path $menu "Trợ Lý AI.lnk"
    $unLnk = Join-Path $menu "Gỡ Trợ Lý AI.lnk"
    foreach ($fp in @($menuLnk, $desktopLnk, $startupLnk, $unLnk)) {
        if (-not (Test-Path $fp)) { Bail "thieu shortcut $fp" }
    }
    L "shortcut Start Menu/Desktop/Startup/Go cai OK"
    $reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\TroLyAI" -EA SilentlyContinue
    if (-not $reg) { Bail "thieu Uninstall registry key" }
    if ($reg.DisplayName -ne "Trợ Lý AI") { Bail "DisplayName sai: $($reg.DisplayName)" }
    if (-not $reg.UninstallString -or $reg.UninstallString -notmatch "uninstall\.py") {
        Bail "UninstallString sai: $($reg.UninstallString)"
    }
    L "Uninstall registry OK"

    # --- tray process + portal token ---
    $tray = $null
    for ($i = 0; $i -lt 30 -and -not $tray; $i++) {
        $tray = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
            Where-Object { $_.CommandLine -match "tools\\tray\.py" } |
            Select-Object -First 1
        if (-not $tray) { Start-Sleep -Milliseconds 300 }
    }
    if (-not $tray) { Bail "khong thay tray.py pythonw chay" }
    L "tray.py process OK pid=$($tray.ProcessId)"

    if (-not (Test-Path "$app\.devin\bridge.token")) { Bail "khong co bridge.token" }
    $tok = (Get-Content "$app\.devin\bridge.token" -Raw).Trim()
    try {
        $resp = Invoke-WebRequest "http://127.0.0.1:8080/web/?t=$tok" -TimeoutSec 5 -UseBasicParsing
        if ($resp.StatusCode -ne 200) { Bail "portal status $($resp.StatusCode)" }
    } catch { Bail "portal token fail: $_" }
    L "portal 127.0.0.1 + token OK"

    # --- autostart toggle qua /api/config ---
    $headers = @{ "X-Bridge-Token" = $tok }
    Invoke-RestMethod "http://127.0.0.1:7682/api/config" -Method Post `
        -Headers $headers -ContentType "application/json" `
        -Body '{"autostart":false}' -TimeoutSec 8 | Out-Null
    Start-Sleep -Milliseconds 700
    if (Test-Path $startupLnk) { Bail "autostart off nhung Startup lnk con" }
    & "$app\python\python.exe" "$app\tools\win_integrate.py" ensure | Out-Null
    if (Test-Path $startupLnk) { Bail "ensure tu tao lai Startup lnk du user da tat" }
    L "autostart off + ensure ton trong config OK"

    Invoke-RestMethod "http://127.0.0.1:7682/api/config" -Method Post `
        -Headers $headers -ContentType "application/json" `
        -Body '{"autostart":true}' -TimeoutSec 8 | Out-Null
    Start-Sleep -Milliseconds 700
    if (-not (Test-Path $startupLnk)) { Bail "autostart on nhung Startup lnk khong co" }
    L "autostart on recreate OK"

    # --- uninstall keep-data: process sạch + integration sạch + data còn ---
    $up = Start-Process "$app\python\python.exe" -PassThru -WindowStyle Hidden `
          -WorkingDirectory $app `
          -ArgumentList "$app\tools\uninstall.py","--yes"
    if (-not $up.WaitForExit(15000)) {
        Stop-Process -Id $up.Id -Force -EA SilentlyContinue
        Bail "uninstall.py khong thoat sau 15s"
    }
    # cmd delayed-delete cố tình chờ vài giây trước khi rmdir — đợi nó
    # xong hẳn thay vì báo sót process giả.
    $left = $null
    for ($i = 0; $i -lt 30; $i++) {
        $left = Get-CimInstance Win32_Process |
            Where-Object { $_.CommandLine -and
                $_.CommandLine.IndexOf($app, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
                $_.ProcessId -ne $PID }
        if (-not $left) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($left) {
        L ("left=" + (($left | ForEach-Object { "$($_.ProcessId):$($_.CommandLine)" }) -join " ; "))
        Bail "con process app sau uninstall"
    }
    foreach ($fp in @($menuLnk, $desktopLnk, $startupLnk, $unLnk)) {
        if (Test-Path $fp) { Bail "shortcut con sot $fp" }
    }
    if (Test-Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\TroLyAI") {
        Bail "Uninstall key con sot"
    }
    if (-not (Test-Path "$app\workspace")) { Bail "workspace bi xoa trong keep-data mode" }
    if (-not (Test-Path "$app\.devin")) { Bail ".devin bi xoa trong keep-data mode" }
    if (Test-Path "$app\tools\chat-bridge.py") { Bail "tools chua bi xoa trong keep-data mode" }
    L "uninstall keep-data OK"
    L "PASS win-firstclass — shortcut/autostart/tray/uninstall tren VM"
} catch {
    if ("$_" -ne "__bail__") { L "FAIL exception: $_" }
}
