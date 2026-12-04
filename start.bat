@echo off
rem ============================================================
rem  TRO LY AI - mo khoa hoc cua ban
rem  Double-click file nay de bat dau hoc.
rem  File nay mo toi 4 thu: trang web khoa hoc + chat bridge +
rem  cau noi extension + terminal (neu ban bat trong Cai dat).
rem ============================================================
cd /d "%~dp0"

echo.
echo  Dang mo khoa hoc, cho mot chut nhe...
echo.

rem --- Python di kem app (python.org embeddable, da ky PSF) ---
rem Ban portable bat buoc co bundle — da bo duong chay tu source
rem (quyet dinh retire-ps1): thieu bundle = ban cai hong, phai tai lai.
set "PYDIR=%~dp0python"
if not exist "%PYDIR%\python.exe" (
  echo  [!] Ban cai dat nay thieu folder python\ di kem.
  echo      Tai lai ban ZIP portable va giai nen de thu muc day du.
  timeout /t 12 >nul
  exit /b 1
)
rem nhay kep nam TRONG bien - %~dp0 co the chua dau cach; khong the
rem nhay bao quanh %PY% o cho dung nen gom kep vao luon bien.
set "PY="%PYDIR%\python.exe""
set "PYW="%PYDIR%\pythonw.exe""
rem cho agent/skills goi `python` trong terminal resolve dung bundle
set "PATH=%PYDIR%;%PYDIR%\Lib\site-packages;%PATH%"

rem --- Doc "nao" tu brain.json (mac dinh devin, doi duoc trong onboarding) ---
set "BRAIN_CMD=devin"
set "BRAIN_TERM=devin"
if exist brain.json (
  rem Doc qua read-brain.py: validate charset + deny-list TRUOC khi gia
  rem tri vao env — expansion trong batch (&, |) la injection neu doc tho.
  for /f "usebackq tokens=1,2 delims=|" %%i in (`%PY% "%~dp0tools\read-brain.py"`) do (
    set "BRAIN_CMD=%%i"
    set "BRAIN_TERM=%%j"
  )
)

rem --- Kiem tra CLI cua nao ---
where %BRAIN_CMD% >nul 2>nul
if errorlevel 1 (
  echo  [!] Chua co '%BRAIN_CMD%' - nao tro ly. Che do Chat se khong chay.
  echo      Cai no, hoac mo portal roi doi sang nao khac trong muc thiet lap.
  echo.
)

rem --- "Chia khoa nha" dung chung cho cac bridge ---
if not exist .devin mkdir .devin

rem Dang chay san? → mo lai portal bang token CU ma bridge dang giu
rem trong memory. Rotate cho nay ghi de file → portal ?t=T2 vs bridge
rem giu T1 = 401, beacon doc lazy → bridge_get fail mai.
curl -sf -o nul http://127.0.0.1:7682/api/health >nul 2>nul
if not errorlevel 1 (
  for /f "usebackq delims=" %%i in (".devin\bridge.token") do set "BRIDGE_TOKEN=%%i"
  start http://127.0.0.1:8080/web/?t=%BRIDGE_TOKEN%
  echo  Tro Ly AI dang chay san - da mo lai portal.
  timeout /t 8 >nul
  exit /b 0
)

rem sinh MOI moi lan start that su (rotate mien phi, giam thoi gian song
rem neu token lo), truoc khi launch de tranh race giua cac process;
rem set env de ttyd/nao ke thua ---
%PY% -c "import secrets,pathlib; pathlib.Path('.devin/bridge.token').write_text(secrets.token_hex(24))"
for /f "usebackq delims=" %%i in (".devin\bridge.token") do set "BRIDGE_TOKEN=%%i"

rem UTF-8 cho moi python con: stdout redirect vao file/.logs van ghi
rem dau tieng Viet dung, khong loi cp1252 (console that da UTF-8 san).
set "PYTHONIOENCODING=utf-8"

rem --- Ap ban update da stage (neu co) TRUOC khi mo bridge ---
rem Pattern "ap giua hai lan boot": file code chua bi process con khoa.
rem Portable chay in-place (DATA==SRC) nen khong the nho launcher.
%PY% "%~dp0tools\apply-update.py" "%~dp0."

rem --- Tich hop Windows: shortcut Start Menu/Desktop/Startup + muc Go cai.
rem Chay SAU apply-update de dung code moi nhat; idempotent, loi chi canh bao
rem chu khong lam chet boot. Neu user tat autostart trong Cai dat thi
rem win_integrate ton trong config va khong tao lai Startup shortcut.
%PY% "%~dp0tools\win_integrate.py" ensure >> ".devin\win-integrate.log" 2>&1

rem --- Terminal trong portal la TUY CHON (Cai dat - Hien che do Terminal),
rem mac dinh TAT — doc workspace\config.json giong launcher.py:terminal_enabled().
rem Parse qua %PY% (config do hoc vien sua trong portal) thay vi for /f
rem tho — gia tri la vao env la injection trong batch.
set "TERM_ON=false"
if exist workspace\config.json (
  for /f "usebackq delims=" %%i in (`%PY% -c "import json; print('True' if json.load(open('workspace/config.json',encoding='utf-8-sig')).get('terminal') else 'false')"`) do set "TERM_ON=%%i"
)

rem --- Mo tro ly AI: chat-bridge (cong 7682), che do "Chat" kieu tin nhan ---
start "Tro ly AI chat - dung dong cua so nay" /min %PYW% "%~dp0tools\chat-bridge.py"

rem --- ttyd (cong 7681) CHI khi hoc vien da bat Terminal trong Cai dat ---
rem Khong tu cai ttyd bang winget nua — cai phan mem im lang ngoai y muon
rem la vi pham niem tin; thieu thi goi y cai tay.
if /i "%TERM_ON%"=="True" (
  where ttyd >nul 2>nul
  if not errorlevel 1 (
    start "Tro ly AI terminal - dung dong cua so nay" /min %PYW% "%~dp0tools\chat-terminal.py"
  ) else (
    echo  [!] Terminal dang bat nhung chua co ttyd.
    echo      Cai tay: winget install --id tsl0922.ttyd -e
  )
)

rem --- Cau noi cho extension "Tro Ly AI" trong trinh duyet (cong 7684) ---
rem Cho phep tro ly thao tac tren trang web hoc vien dang mo (Zalo, Outlook...).
start "Tro ly AI browser - dung dong cua so nay" /min %PYW% "%~dp0tools\ext-bridge.py" 7684 "%~dp0."

rem --- Icon khay he thong: pythonw, khong console; loi tray khong anh huong bridge.
start "" %PYW% "%~dp0tools\tray.py"

rem --- Beacon (chi khi may thuoc fleet cty): day snapshot len collector ---
if exist .devin\fleet.json (
  start "Tro ly AI beacon - dung dong cua so nay" /min %PYW% "%~dp0tools\beacon.py"
)

rem --- Mo trang web khoa hoc (cong 8080) ---
start "Khoa hoc - dung dong cua so nay" /min %PYW% "%~dp0tools\serve.py" 8080 "%~dp0."

rem --- Check update nen SAU khi bridge len (parity launcher.py --check):
rem keo ve + stage xong thi apply-update o tren ap vao lan mo app sau.
start "Tro ly AI update - nen" /min %PYW% "%~dp0tools\update.py" "%~dp0." --check

timeout /t 2 /nobreak >nul

rem --- Doctor: chan doan mot man hinh — chi in khi co muc hong ---
%PY% "%~dp0tools\doctor.py" --fails-only "%~dp0."

start http://127.0.0.1:8080/web/?t=%BRIDGE_TOKEN%

echo  Xong! Trang web khoa hoc da mo trong trinh duyet.
echo  Muon tat: dong cac cua so "Tro ly AI ..." dang chay nen la duoc.
echo.
timeout /t 8
