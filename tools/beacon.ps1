# beacon.ps1 — bản Windows của tools/beacon.py (parity — đọc docstring
# file .py cho đầy đủ luồng pairing/backoff; contract snapshot giống hệt).
# Chỉ chạy khi có .devin\fleet.json; spawn bởi start.bat.
param([string]$WorkDir = "")
$ErrorActionPreference = "Stop"
if (-not $WorkDir) { $WorkDir = (Resolve-Path "$PSScriptRoot\..").Path }
$Devin   = Join-Path $WorkDir ".devin"
$FLEET_FP  = Join-Path $Devin "fleet.json"
$MID_FP    = Join-Path $Devin "machine.id"
$MKEY_FP   = Join-Path $Devin "machine.key"
$CURSOR_FP = Join-Path $Devin "beacon.cursor"
$INBOX_FP  = Join-Path $Devin "fleet-inbox.json"
$LIC_FP    = Join-Path $Devin "license.json"
$PACKV_FP  = Join-Path $Devin "pack-version"
$BANKV_FP  = Join-Path $Devin "bank-version"
$SKILLS_DIR = Join-Path $Devin "skills"
$TOKEN_FP  = Join-Path $Devin "bridge.token"
$BRIDGE    = "http://127.0.0.1:7682"
$BEACON_VER = 1
# ?? là syntax PS7 — PowerShell 5.1 mặc định Windows parse lỗi nguyên
# file; dùng if/else tường minh.
$INTERVAL = if ($env:TROLY_BEACON_INTERVAL) { [int]$env:TROLY_BEACON_INTERVAL } else { 900 }
$PAIR_RETRY = if ($env:TROLY_PAIR_RETRY) { [int]$env:TROLY_PAIR_RETRY } else { 300 }   # chờ admin duyệt
$FAIL_SLEEPS = @(300, 900, 1800)      # backoff quay vòng 5'→15'→30'

function Read-File($fp) {
    if (Test-Path $fp) { return (Get-Content $fp -Raw -Encoding UTF8).Trim() }
    return ""
}
function Write-600($fp, $text) {
    # Windows không có chmod — file nằm trong profile user là đủ ranh
    # giới (parity .py ghi 0600); DPAPI user nếu cần cứng hơn là việc sau
    [IO.File]::WriteAllText($fp, $text)
}
function JLoad($fp) {
    try { return Get-Content $fp -Raw -Encoding UTF8 | ConvertFrom-Json }
    catch { return $null }
}
function Bridge-Get($path, $token) {
    return Invoke-RestMethod -Uri ($BRIDGE + $path) -TimeoutSec 4 `
        -Headers @{ "X-Bridge-Token" = $token }
}
function Collector-Post($path, $key, $payload, $base) {
    # trả @{code=..; obj=..} — HTTPError vẫn cần body (revoke/pending…)
    try {
        $r = Invoke-WebRequest -Uri ($base + $path) -Method Post `
            -TimeoutSec 5 -ContentType "application/json" `
            -Headers @{ "X-Beacon-Key" = $key } `
            -Body ($payload | ConvertTo-Json -Depth 8 -Compress)
        return @{ code = [int]$r.StatusCode
                  obj  = ($r.Content | ConvertFrom-Json) }
    } catch {
        $resp = $_.Exception.Response
        if ($resp) {
            $code = [int]$resp.StatusCode
            try {
                $sr = New-Object IO.StreamReader($resp.GetResponseStream())
                return @{ code = $code
                          obj  = ($sr.ReadToEnd() | ConvertFrom-Json) }
            } catch { return @{ code = $code; obj = $null } }
        }
        throw   # lỗi mạng thật → caller xếp backoff
    }
}
function Machine-Id {
    $mid = Read-File $MID_FP
    if (-not $mid) {
        # GetBytes static chỉ có .NET 7+ — PS 5.1 dùng instance Create().
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            $b = New-Object byte[] 16; $rng.GetBytes($b)
            $mid = ([BitConverter]::ToString($b)).Replace("-", "").ToLower()
        } finally { $rng.Dispose() }
        Write-600 $MID_FP $mid
    }
    return $mid
}
function Skills-Inventory {
    # danh mục skill trên máy — CHỈ metadata (id + name + desc từ
    # front-matter SKILL.md), không gửi nội dung (parity beacon.py)
    $out = @()
    if (-not (Test-Path $SKILLS_DIR)) { return $out }
    foreach ($d in Get-ChildItem $SKILLS_DIR -Directory |
              Sort-Object Name | Select-Object -First 60) {
        $name = ""; $desc = ""
        $f = Join-Path $d.FullName "SKILL.md"
        if (Test-Path $f) {
            $head = (Get-Content $f -Raw -Encoding UTF8) `
                    -replace "(?s).{4000}$", ""
            if ($head -match "(?m)^name:\s*(.+)$") {
                $name = $Matches[1].Trim().Substring(
                    0, [Math]::Min(80, $Matches[1].Trim().Length))
            }
            if ($head -match "(?m)^description:\s*(.+)$") {
                $desc = $Matches[1].Trim().Substring(
                    0, [Math]::Min(200, $Matches[1].Trim().Length))
            }
        }
        $out += @{ id = $d.Name; name = $name; desc = $desc }
    }
    return $out
}
function Harvest-Skills {
    # gom NỘI DUNG .devin/skills gửi về kho org — chỉ khi collector trả
    # harvest:true (admin đã xin). Giới hạn giữ body < BODY_CAP (1MB)
    $skills = [ordered]@{}; $total = 0
    if (-not (Test-Path $SKILLS_DIR)) { return $skills }
    foreach ($d in Get-ChildItem $SKILLS_DIR -Directory |
              Sort-Object Name | Select-Object -First 60) {
        if ($d.Name -match "[/\\]") { continue }
        $files = [ordered]@{}
        foreach ($fi in Get-ChildItem $d.FullName -File |
                 Sort-Object Name | Select-Object -First 20) {
            # cùng lưới bad-path phía collector (y beacon.py) — 1 tên
            # xấu làm lint reject cả body, cờ harvest kẹt mãi
            if ($fi.Name.StartsWith(".") -or $fi.Length -gt 200000 `
                    -or $fi.Name.Contains("\") `
                    -or ($fi.Name -split '/') -contains '..' `
                    -or $fi.Name -match '^[A-Za-z]:') {
                continue
            }
            $files[$fi.Name] = Get-Content $fi.FullName -Raw -Encoding UTF8
        }
        if ($files.Count -gt 0) {
            $sz = 0
            foreach ($c in $files.Values) { $sz += $c.Length }
            if ($total + $sz -gt 800000) { continue }  # hết chỗ BODY_CAP
            $total += $sz
            $skills[$d.Name] = $files
        }
    }
    return $skills
}
function Collect-Snapshot {
    # giống beacon.py: bridge chết vẫn trả snapshot tối thiểu
    $token = Read-File $TOKEN_FP
    $snap = [ordered]@{ bridge_up = $false
                        skills = @(Skills-Inventory) }
    $counts = @{}
    try {
        $health = Bridge-Get "/api/health" $token
        $snap.bridge_up = [bool]$health.ok
        $snap.health = $health
        foreach ($kv in @{ brain = "/api/brain"; config = "/api/config"
                           bots = "/api/bots"; perms = "/api/permissions"
                           conns = "/api/connections" }.GetEnumerator()) {
            try { $snap[$kv.Key] = Bridge-Get $kv.Value $token } catch {}
        }
        $cur = [int]((Read-File $CURSOR_FP) -replace "\D", "" -replace "^$", "0")
        $poll = Bridge-Get "/api/poll?since=$cur&wait=0" $token
        if (-not $poll.reset) {
            foreach ($e in $poll.events) {
                $t = "$($e.t)"; if (-not $t) { $t = "?" }
                $counts[$t] = $(if ($null -ne $counts[$t]) { $counts[$t] } else { 0 }) + 1
            }
        }
        Write-600 $CURSOR_FP "$($poll.next)"
    } catch {}
    return @{ snap = $snap; counts = $counts }
}

$fleet = JLoad $FLEET_FP
if (-not $fleet -or -not $fleet.collector -or -not $fleet.beacon_secret) {
    Write-Host "beacon: khong co .devin/fleet.json (hoac thieu truong) - ngu"
    exit 0
}
$base = $fleet.collector.TrimEnd("/")
$mid = Machine-Id
$fails = 0
$toolFail = @{}   # update/apply-pack không đá được (thiếu python…) → báo ngược
while ($true) {
    $nap = $INTERVAL
    try {
        $mkey = Read-File $MKEY_FP
        if (-not $mkey) {
            $os = "$([Environment]::OSVersion.Platform) " +
                  "$([Environment]::OSVersion.Version)"
            $r = Collector-Post "/api/pair" $fleet.beacon_secret @{
                machine_id = $mid; hostname = $env:COMPUTERNAME; os = $os
                org = $fleet.org; license = (JLoad $LIC_FP)
            } $base
            if ($r.code -eq 200 -and $r.obj) {
                if ($r.obj.status -eq "approved" -and $r.obj.machine_key) {
                    Write-600 $MKEY_FP $r.obj.machine_key
                    Write-Host "beacon: admin da duyet - vao fleet"
                    $fails = 0
                } elseif ($r.obj.status -eq "revoked") {
                    Write-Host "beacon: may dang bi thu hoi - cho admin"
                } else {
                    Write-Host "beacon: cho admin duyet tren dashboard"
                    $nap = $PAIR_RETRY     # pending: thăm dò nhanh hơn
                }
            } else { $fails++ }
        } else {
            $got = Collect-Snapshot
            # máy không tự vá được → báo trong snapshot (collector lưu
            # snapshot_json nguyên trạng, dashboard thấy badge thay vì
            # tưởng máy đang update — audit-6 F11)
            if ($toolFail.Count) {
                $got.snap["tool_fail"] = ($toolFail.GetEnumerator() |
                    ForEach-Object { "$($_.Key):$($_.Value)" }) -join ", "
            }
            $os = "$([Environment]::OSVersion.Platform) " +
                  "$([Environment]::OSVersion.Version)"
            $payload = [ordered]@{
                beacon_ver = $BEACON_VER; machine_id = $mid
                hostname = $env:COMPUTERNAME; os = $os
                version = (Read-File (Join-Path $WorkDir "VERSION"))
                pack_version = ((Read-File $PACKV_FP) -replace "^$", $null)
                bank_version = ((Read-File $BANKV_FP) -replace "^$", $null)
                org = $fleet.org; ts = [int][DateTimeOffset]::Now.ToUnixTimeSeconds()
                license = (JLoad $LIC_FP); counts = $got.counts
                snapshot = $got.snap
            }
            $r = Collector-Post "/api/beacon" $mkey $payload $base
            if ($r.code -eq 200) {
                $fails = 0
                if ($r.obj -and $r.obj.harvest) {
                    # admin bấm "Gom công thức" — upload nội dung
                    # .devin/skills về kho org (chỉ lúc này mới gửi chữ)
                    try {
                        Collector-Post "/api/skills" $mkey `
                            @{ skills = (Harvest-Skills) } $base | Out-Null
                    } catch {}
                }
                if ($r.obj -and ($r.obj.update -or $r.obj.pack `
                        -or $r.obj.bank)) {
                    $inbox = @{ ts = $payload.ts }
                    if ($r.obj.update) { $inbox.update = $r.obj.update }
                    if ($r.obj.pack)   { $inbox.pack   = $r.obj.pack }
                    if ($r.obj.bank)   { $inbox.bank   = $r.obj.bank }
                    Write-600 $INBOX_FP ($inbox | ConvertTo-Json -Depth 8)
                    # đá update/apply-pack chạy nền — resolve python.exe
                    # của bundle portable trước (không phụ thuộc PATH cha),
                    # fallback `python` trong PATH (source/frozen tự check
                    # lúc boot).
                    $PyExe = Join-Path $WorkDir "python\python.exe"
                    if (-not (Test-Path $PyExe)) { $PyExe = "python" }
                    foreach ($t in @("update", "apply-pack")) {
                        try {
                            Start-Process -WindowStyle Hidden $PyExe `
                                -ArgumentList "`"$PSScriptRoot\$t.py`"", "`"$WorkDir`"" `
                                -WorkingDirectory $WorkDir
                            [void]$toolFail.Remove($t)
                        } catch {
                            # máy fleet không-Python nhận hint nhưng không
                            # áp được — không nuốt: snapshot sau báo ngược
                            $toolFail[$t] = "no-python"
                        }
                    }
                }
                if ($r.obj -and $r.obj.status -eq "revoked") {
                    Remove-Item $MKEY_FP -ErrorAction SilentlyContinue
                }
            } elseif ($r.code -in 401, 403) {
                if (($r.obj -and $r.obj.status -eq "revoked") `
                        -or $r.code -eq 403) {
                    Remove-Item $MKEY_FP -ErrorAction SilentlyContinue
                }
                $fails++
            } else { $fails++ }
        }
    } catch {
        $fails++
        Write-Host "beacon: loi vong lap — $($_.Exception.Message)"
    }
    if ($fails -gt 0) {
        Start-Sleep -Seconds $FAIL_SLEEPS[($fails - 1) % $FAIL_SLEEPS.Count]
    } else {
        Start-Sleep -Seconds $nap
    }
}
