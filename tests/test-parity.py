#!/usr/bin/env python3
"""test-parity.py — chat-bridge.py và chat-bridge.ps1 phải cùng tập
endpoint /api/*. Drift đã từng làm mất /api/save-page trên Windows.

Chạy: python3 tests/test-parity.py"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def endpoints(fp):
    # chỉ khớp literal "/api/..." có nháy kép ngay trước — chuỗi URL dài
    # ("http://127.0.0.1:7684/api/browser") không match, không nhiễu
    return set(re.findall(r'"(/api/[a-z-]+)"',
                          open(fp, encoding="utf-8-sig").read()))

# Endpoint chỉ có trong .py mà CHỦ ĐÍCH không port — khai TƯỜNG MINH ở
# đây: warn, không fail. Endpoint trong list này mà lại có trong .ps1
# thì tự động ra khỏi warn. (audit-6 F5: 5 endpoint bots/bot-import/
# install-brain đã port sang ps1; /api/config ps1 đã có từ trước.)
PY_ONLY_OK = set()
# ux-polish ph-06: pick-folder/reveal đã port cả .ps1 (WinForms dialog +
# explorer /select,) — không còn darwin-only. Giữ set rỗng để khai sau.
DARWIN_ONLY = set()

py = endpoints(os.path.join(ROOT, "tools", "chat-bridge.py"))
ps = endpoints(os.path.join(ROOT, "tools", "chat-bridge.ps1"))
only_py, only_ps = sorted(py - ps), sorted(ps - py)
known = sorted(set(only_py) & (PY_ONLY_OK | DARWIN_ONLY))
only_py = [e for e in only_py if e not in (PY_ONLY_OK | DARWIN_ONLY)]
if only_py or only_ps:
    print("FAIL — endpoint drift giữa hai bridge:")
    for e in only_py:
        print("  chỉ chat-bridge.py :", e)
    for e in only_ps:
        print("  chỉ chat-bridge.ps1:", e)
    sys.exit(1)
for e in known:
    tag = "darwin-only" if e in DARWIN_ONLY else "khai PY_ONLY_OK"
    print(f"  warn — {e} chỉ có .py ({tag})")
print(f"PASS — {len(py & ps)} endpoint /api/* khớp nhau giữa .py và .ps1"
      + (f" (+{len(known)} chỉ-.py đã khai)" if known else ""))

# CSP suffixes parity serve.py ↔ serve.ps1 (audit-6 F1) — một bên thêm
# suffix render-document mà bên kia quên = XSS chạy trong origin portal.
def _suffix_set(pattern, fp):
    m = re.search(pattern, open(fp, encoding="utf-8-sig").read())
    if not m:
        return None
    return set(re.findall(r"['\"]([^'\"]+)['\"]", m.group(1)))

py_csp = _suffix_set(r"CSP_SUFFIXES\s*=\s*\(([^)]*)\)",
                     os.path.join(ROOT, "tools", "serve.py"))
ps_csp = _suffix_set(r"\$cspSuffixes\s*=\s*@\(([^)]*)\)",
                     os.path.join(ROOT, "tools", "serve.ps1"))
if not py_csp or not ps_csp or py_csp != ps_csp:
    print("FAIL — CSP suffix drift serve.py vs serve.ps1:",
          sorted((py_csp or set()) ^ (ps_csp or set())))
    sys.exit(1)
print(f"PASS — {len(py_csp)} CSP suffixes khớp serve.py ↔ serve.ps1")

# Endpoint-keys parity /api/secrets (audit-6 F2) — "địa chỉ site" gồm
# url|host|endpoint; một bên so thiếu key = merge creds cũ qua host mới.
py_sec = re.search(r'for k in \("url", "host", "endpoint"\)',
                   open(os.path.join(ROOT, "tools", "chat-bridge.py"),
                        encoding="utf-8").read())
ps_sec = re.search(r"\$endpointKeys\s*=\s*@\('url','host','endpoint'\)",
                   open(os.path.join(ROOT, "tools", "chat-bridge.ps1"),
                        encoding="utf-8-sig").read())
if not (py_sec and ps_sec):
    print("FAIL — secrets endpoint-keys drift: py dùng url|host|endpoint,"
          " ps1 phải có $endpointKeys cùng 3 key")
    sys.exit(1)
print("PASS — secrets endpoint-keys url|host|endpoint khớp .py ↔ .ps1")

# ============ behavior parity (static) — audit-7 ph-04 ============
# test-parity trước chỉ so interface (endpoint/CSP/secrets). Phần này so
# *hành vi*: pick-order, constants, advisor, watchdog — drift kiểu M1
# (auto-duyệt leo allow_once → allow_always) phải bị bắt ở đây, không
# chờ audit. So THỨ TỰ nhánh + call-site, không so thân hàm từng ký tự
# (brittle khi refactor format).
py_src = open(os.path.join(ROOT, "tools", "chat-bridge.py"),
              encoding="utf-8").read()
ps_src = open(os.path.join(ROOT, "tools", "chat-bridge.ps1"),
              encoding="utf-8-sig").read()
fail_static = []
def scheck(name, cond, extra=""):
    if cond:
        print(f"PASS — {name}")
    else:
        print(f"FAIL — {name} {extra}")
        fail_static.append(name)

# --- Pick-AllowOption: helper tồn tại, nhánh once TRƯỚC allow* đầu ---
m = re.search(r"function Pick-AllowOption[\s\S]*?\n\}", ps_src)
scheck("ps1 có Pick-AllowOption", bool(m))
if m:
    body = m.group(0)
    once_p = body.find('-match "once"')
    allow_p = body.find('$allows[0]')
    scheck("nhánh once trước allow* đầu trong helper",
           0 <= once_p < allow_p, f"once@{once_p} allow@{allow_p}")
# Không còn inline-pick ngoài helper: StartsWith("allow") chỉ được nằm
# trong Pick-AllowOption; pattern '-match ^(?i)allow' phải biến mất.
scheck("không còn inline StartsWith(\"allow\") ngoài helper",
       ps_src.count('StartsWith("allow")') == 1,
       f"{ps_src.count('StartsWith(chr)')}")
scheck("không còn inline -match '^(?i)allow'",
       "(?i)allow" not in ps_src)
scheck("≥4 call-site auto-duyệt qua Pick-AllowOption",
       len(re.findall(r"Pick-AllowOption", ps_src)) >= 5,
       str(ps_src.count("Pick-AllowOption")))
# typed-yes cả hai bên đều đã vá (fallback=False / -NoFallback)
scheck("typed-yes .py dùng fallback=False",
       "fallback=False" in py_src)
scheck("typed-yes .ps1 dùng -NoFallback",
       "-NoFallback" in ps_src)

# --- constants parity: so GIÁ TRỊ DEFAULT (env override không so) ---
def _int_lit(pattern, src):
    m = re.search(pattern, src)
    return int(m.group(1)) if m else None
def _eval_lit(expr):
    return eval(expr) if expr and re.fullmatch(r"[\d\s*()+/]+", expr) else None
const_pairs = []
g = _int_lit(r"GRANT_TTL\s*=\s*(\d+)", py_src)
p = _int_lit(r"\$GrantTtl\s*=\s*(\d+)", ps_src)
const_pairs.append(("GRANT_TTL/CkptTtl grant", g, p))
g = _int_lit(r'TROLY_PERM_TTL"\)\s*or\s*(\d+)', py_src)
p = _int_lit(r"\$PermTtl\s*=\s*(\d+)", ps_src)
const_pairs.append(("PERM_TTL", g, p))
g = _int_lit(r'TROLY_TURN_TIMEOUT"\)\s*or\s*(\d+)', py_src)
p = _int_lit(r"\$TurnTimeout\s*=\s*(\d+)", ps_src)
const_pairs.append(("TURN_TIMEOUT", g, p))
g = _int_lit(r"CKPT_KEEP\s*=\s*(\d+)", py_src)
p = _int_lit(r"\$script:CkptKeep\s*=\s*(\d+)", ps_src)
const_pairs.append(("CKPT_KEEP", g, p))
g = _int_lit(r'TROLY_CKPT_ROOT_FILES"\)\s*or\s*(\d+)', py_src)
p = _int_lit(r"\$script:CkptRootFiles\s*=.*else\s*\{\s*(\d+)\s*\}", ps_src)
const_pairs.append(("CKPT_ROOT_FILES", g, p))
m = re.search(r'CKPT_ROOT_BYTES\s*=\s*int\(os\.environ\.get\("TROLY_CKPT_ROOT_BYTES"\)\s*or\s*([\d\s*()+]+)\)', py_src)
g = _eval_lit(m.group(1)) if m else None
p = _int_lit(r"\$script:CkptRootBytes\s*=.*else\s*\{\s*(\d+)MB\s*\}", ps_src)
p = p * 1024**2 if p is not None else None
const_pairs.append(("CKPT_ROOT_BYTES", g, p))
m = re.search(r"CKPT_FILE_CAP\s*=\s*([\d\s*()+]+)", py_src)
g = _eval_lit(m.group(1)) if m else None
p = _int_lit(r"\$script:CkptFileCap\s*=\s*(\d+)MB", ps_src)
p = p * 1024**2 if p is not None else None
const_pairs.append(("CKPT_FILE_CAP", g, p))
m = re.search(r"CKPT_TURN_CAP\s*=\s*([\d\s*()+]+)", py_src)
g = _eval_lit(m.group(1)) if m else None
p = _int_lit(r"\$script:CkptTurnCap\s*=\s*(\d+)MB", ps_src)
p = p * 1024**2 if p is not None else None
const_pairs.append(("CKPT_TURN_CAP", g, p))
m = re.search(r"CKPT_MAX_BYTES\s*=\s*([\d\s*()+]+)", py_src)
g = _eval_lit(m.group(1)) if m else None
p = _int_lit(r"\$script:CkptMaxBytes\s*=\s*(\d+)GB", ps_src)
p = p * 1024**3 if p is not None else None
const_pairs.append(("CKPT_MAX_BYTES", g, p))
for name, a, b in const_pairs:
    scheck(f"const {name} khớp", a is not None and a == b, f"py={a} ps1={b}")

# --- advisor: .ps1 phải có warn tường minh HOẶC lane advisor thật ---
scheck("advisor .ps1: warn-event hoặc lane thật",
       "advisor chưa hỗ trợ" in ps_src or "Advisor-Ask" in ps_src)

# --- watchdog: .ps1 phải tự tỉnh (BeginGetContext+WaitOne), không còn
# blocking GetContext trần trong main loop ---
scheck("watchdog .ps1: BeginGetContext + WaitOne",
       "BeginGetContext" in ps_src and "WaitOne" in ps_src)
scheck("không còn blocking GetContext trần",
       ".GetContext()" not in ps_src)

if fail_static:
    print(f"FAIL — {len(fail_static)} static parity check đỏ")
    sys.exit(1)
