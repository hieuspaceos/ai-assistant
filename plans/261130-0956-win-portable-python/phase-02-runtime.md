# Phase 02 — Runtime: `start.bat` trỏ bundle python, `ensure-deps` nhánh bundled, AGENTS.md đổi rule

## Lý do

`start.bat` hiện dò `python`/`py -3` hệ thống cho `ext-bridge.py` và báo
học viên cài Python — với bundle đi kèm thì prerequisite đó biến mất.
`ensure-deps.py` tạo `.venv` — nhưng embeddable python **không hỗ trợ
`venv`** (không có pip/ensurepip trong bản embed), nên trên portable phải
đổi sang check-thẳng-bundle.

## `start.bat` — đổi tối thiểu

Giữ toàn bộ luồng hiện có (token rotate, health-check, TERM_ON, beacon),
chỉ đổi khối Python:

```bat
rem --- Python đi kèm app (python.org embeddable, đã ký PSF) ---
rem Fallback về python hệ thống khi chạy từ source (dev, không bundle).
set "PYDIR=%~dp0python"
if exist "%PYDIR%\python.exe" (
  set "PY=%PYDIR%\python.exe"
  rem cho agent/skills gọi `python` trong terminal resolve đúng bundle
  set "PATH=%PYDIR%;%PYDIR%\Lib\site-packages;%PATH%"
) else (
  set PY=
  python --version >nul 2>nul && set PY=python
  if not defined PY (py -3 --version >nul 2>nul && set PY=py -3)
)
```

- Dùng `python.exe` (không phải `pythonw.exe`) cho ext-bridge: log đi ra
  file `.logs/` qua launcher; `pythonw` không console — process spawn ẩn
  vẫn ổn nhưng debug khó hơn. Quyết định nhanh: `python.exe`, đổi sau nếu
  console window lộ ra phiền.
- Khối ext-bridge giữ nguyên `start ... %PY% "%~dp0tools\ext-bridge.py"
  7684 "%~dp0."` — chỉ PY đổi nguồn.

## `launcher.py` — không đổi

`troly run` đã có source mode: `SRC = dirname(HERE)` khi không frozen.
start.bat **vẫn giữ entry hiện tại** (gọi `.ps1` wrappers + ext-bridge
trực tiếp), KHÔNG chuyển sang `launcher.py run` — vì:

- start.bat chạy **in-place** trong folder giải nén; `launcher run` sẽ
  bootstrap copy sang `~/TroLyAI` = ăn ~100MB đĩa lần đầu cho việc đã
  giải nén sẵn — portable thì cứ chạy chỗ giải nén.
- Đường update giữ nguyên vì `update.py` chạy độc lập (beacon/`--check`)
  — NHƯNG xem phần "update chain" ở phase 03: lane start.bat hiện không
  ai gọi `--check` (chỉ launcher frozen + beacon fleet gọi), và phía áp
  bản cũng gãy — phải thêm móc apply (việc mới, không phải chỉ xác minh).

→ Việc duy nhất có thể cần ở `launcher.py`: biến `FROZEN`-only path
(register-startup, `~/.troly-update`) vẫn hoạt động trong source+portable
mode — kiểm tra branch `FROZEN` khi sửa, đa số đã `os.path` generic.
ĐỒNG THỜI `apply_pending()` (launcher.py:~71) **early-return khi
`DATA==SRC`** — đúng cho dev, sai cho portable in-place: phải tách phần
copy stage→DATA ra chỗ gọi được standalone (xem phase 03).

## `ensure-deps.py` — nhánh bundled

```
BUNDLE_PY = <root>/python/python.exe   (Windows portable mới có)
nếu BUNDLE_PY tồn tại:
    check import deps bằng BUNDLE_PY trực tiếp
    thiếu → pip KHÔNG có trong embed → báo rõ "bản portable thiếu gói,
            cài lại bản zip mới nhất" + exit 1 (không tự sửa bundle)
ngược lại: giữ nhánh .venv hiện tại nguyên vẹn
```

Deps vendor sẵn lúc build (phase 01) → nhánh bundle lúc chạy gần như
luôn early-return.

## `AGENTS.md` — đổi rule Python

Khối "Chạy lệnh Python — luôn qua `.venv` khi có" → thứ tự ưu tiên:

1. `python\python.exe` (Windows portable bundle)
2. `.venv/bin/python` / `.venv\Scripts\python` (source install)
3. `python3`/`py` hệ thống — cuối cùng

Skills dùng biến "interpreter của app" thay vì hardcode `.venv` — chỉnh
cả skill files nhắc `.venv` (grep `.venv` trong `.devin/skills/` +
`.devin/skill-packs/` — đã đếm: 6 file; `packs/` không có hit nào).

## Checklist done

- [x] start.bat: 2 nhánh PY (bundle `python\python.exe` + fallback
  hệ thống) — static test trong test-distribution (`%~dp0python`,
  PATH prepend `Lib\site-packages`, `py -3` fallback, apply-update
  trước ext-bridge, `--check` sau). Chạy tay trên Windows = gate
  ph-04.
- [ ] ext-bridge lên :7684 bằng bundle python trên máy không có Python
  hệ thống — **gate ph-04** (cần Windows thật)
- [x] deps vendor đúng platform/abi: openpyxl import OK, docx compile
  sạch, lxml giờ là `*.cp312-win_amd64.pyd`. `import docx` bằng
  `python.exe` thật = gate ph-04.
  ⚠ Vá được nhờ mục này: `pip install --target` trên macOS đã kéo
  lxml wheel **darwin** vào bundle → `import docx` chết trên Windows.
  build-win-portable giờ `pip download --platform win_amd64 --abi
  cp312 --only-binary=:all:` rồi bung wheel.
- [x] ensure-deps trên portable: exit 0 ngay (deps vendor sẵn); giả lập
  thiếu dep → báo lỗi rõ, không cố tạo venv (test-distribution, fake
  `python.exe` POSIX cả 2 chiều)
- [x] Grep `.venv` trong skills/packs — tất cả nhắc đúng thứ tự ưu tiên
