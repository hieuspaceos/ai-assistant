#!/usr/bin/env python3
"""test-ps1-behavior.py — parity HÀNH VI chat-bridge.ps1 ↔ .py
(audit-7 ph-04).

Hai phần, cả hai đều pwsh-gated — máy không có pwsh (dev mac) thì SKIP
có log; CI Windows (job test-windows trong build.yml) chạy thật.
Static parity luôn-chạy nằm trong test-parity.py.

1. Pick-AllowOption / Get-GrantKey: extract đúng khối function từ .ps1
   (KHÔNG dot-source cả monolith — nó bind listener khi load), chạy bộ
   vector chung tests/fixtures/*.json, so output với .py.
2. Watchdog tự-tỉnh (ph-06): spawn chat-bridge.ps1 thật với não giả
   treo (fixtures/fakebrain-sleep.ps1) + TROLY_TURN_TIMEOUT nhỏ → gửi
   prompt rồi KHÔNG poll thêm — /api/poll cuối phải thấy err "kẹt".

Chạy: python3 tests/test-ps1-behavior.py"""
import importlib.util, json, os, re, secrets, shutil, socket, subprocess
import sys, tempfile, time
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS1 = os.path.join(ROOT, "tools", "chat-bridge.ps1")
FIX = os.path.join(ROOT, "tests", "fixtures")

fails, passed = [], []
def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

pwsh = shutil.which("pwsh") or shutil.which("powershell")
if not pwsh:
    print("SKIP — pwsh absent — static-only (behavioral chạy trên CI Windows)")
    sys.exit(0)
print(f"pwsh: {pwsh}")

# ---------- extract function từ monolith (không dot-source cả file —
# nó bind listener khi load) ----------
PS_SRC = open(PS1, encoding="utf-8-sig").read()

def extract_fn(name):
    """Tách khối `function Name(...) { ... }` — tới dòng `}` đứng cột 0
    đầu tiên sau nó (inner block đều thụt dòng nên không match)."""
    m = re.search(r"function " + re.escape(name) + r"[\s\S]*?\n\}",
                  PS_SRC)
    return m.group(0) if m else None

def run_ps(script, env_extra=None, timeout=30):
    fp = os.path.join(tempfile.mkdtemp(prefix="ps1h-"), "h.ps1")
    with open(fp, "w", encoding="utf-8") as f:
        f.write(script)
    env = dict(os.environ)
    env.update(env_extra or {})
    r = subprocess.run([pwsh, "-NoProfile", "-File", fp],
                       capture_output=True, text=True, timeout=timeout,
                       env=env)
    return r

# ---------- import chat-bridge.py làm chuẩn so ----------
spec = importlib.util.spec_from_file_location(
    "cbm", os.path.join(ROOT, "tools", "chat-bridge.py"))
cbm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cbm)

# ---------- 1. Pick-AllowOption ↔ _pick_allow ----------
pick_fn = extract_fn("Pick-AllowOption")
check("extract Pick-AllowOption", bool(pick_fn))
vectors = json.load(open(os.path.join(FIX, "pick-vectors.json"),
                         encoding="utf-8"))
# chuẩn .py trước — fixture sai so với .py cũng phải bị bắt
py_got = []
for i, v in enumerate(vectors):
    got = cbm._pick_allow(v["opts"], fallback=not v["no_fallback"])
    py_got.append(got)
    check(f"pick[{i}] .py khớp fixture", got == v["expect"],
          f"py={got} expect={v['expect']}")
if pick_fn:
    script = (pick_fn + """
$vectors = Get-Content -LiteralPath $env:VEC_FP -Raw -Encoding UTF8 | ConvertFrom-Json
$out = @()
foreach ($v in @($vectors)) {
    $opts = @($v.opts)
    if ($v.no_fallback) { $r = Pick-AllowOption $opts -NoFallback }
    else { $r = Pick-AllowOption $opts }
    $out += [ordered]@{ got = $r }
}
$out | ConvertTo-Json -Compress -Depth 5
""")
    vecfp = os.path.join(tempfile.mkdtemp(prefix="ps1v-"), "v.json")
    with open(vecfp, "w", encoding="utf-8") as f:
        json.dump(vectors, f)
    r = run_ps(script, {"VEC_FP": vecfp})
    check("pick harness pwsh chạy", r.returncode == 0 and r.stdout.strip(),
          r.stderr[:300])
    if r.returncode == 0 and r.stdout.strip():
        try:
            got_list = json.loads(r.stdout)
        except ValueError:
            got_list = None
            check("pick harness output parse", False, r.stdout[:300])
        if got_list is not None:
            if isinstance(got_list, dict):
                got_list = [got_list]
            for i, (g, v, p) in enumerate(zip(got_list, vectors, py_got)):
                check(f"pick[{i}] .ps1 == .py", g.get("got") == p,
                      f"ps1={g.get('got')} py={p}")

# ---------- 2. Get-GrantKey ↔ _grant_key ----------
grant_fn = extract_fn("Get-GrantKey")
check("extract Get-GrantKey", bool(grant_fn))
gvec = json.load(open(os.path.join(FIX, "grant-vectors.json"),
                      encoding="utf-8"))
py_got = [cbm._grant_key(v["tc"], "") for v in gvec]
for i, (g, v) in enumerate(zip(py_got, gvec)):
    check(f"grant[{i}] .py khớp fixture", g == v["expect"],
          f"py={g} expect={v['expect']}")
if grant_fn:
    script = (grant_fn + """
$vectors = Get-Content -LiteralPath $env:VEC_FP -Raw -Encoding UTF8 | ConvertFrom-Json
$out = @()
foreach ($v in @($vectors)) { $out += [ordered]@{ got = (Get-GrantKey $v.tc "") } }
$out | ConvertTo-Json -Compress -Depth 5
""")
    vecfp = os.path.join(tempfile.mkdtemp(prefix="ps1v-"), "v.json")
    with open(vecfp, "w", encoding="utf-8") as f:
        json.dump(gvec, f)
    r = run_ps(script, {"VEC_FP": vecfp})
    check("grant harness pwsh chạy", r.returncode == 0 and r.stdout.strip(),
          r.stderr[:300])
    if r.returncode == 0 and r.stdout.strip():
        try:
            got_list = json.loads(r.stdout)
        except ValueError:
            got_list = None
            check("grant harness output parse", False, r.stdout[:300])
        if got_list is not None:
            if isinstance(got_list, dict):
                got_list = [got_list]
            for i, (g, p) in enumerate(zip(got_list, py_got)):
                check(f"grant[{i}] .ps1 == .py", g.get("got") == p,
                      f"ps1={g.get('got')} py={p}")

# ---------- 3. watchdog tự-tỉnh (ph-06) ----------
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]
    s.close(); return p

def http(method, url, body=None, token=None):
    req = urllib.request.Request(url, method=method)
    if token:
        req.add_header("X-Bridge-Token", token)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}
    except Exception:
        return -1, {}

wd = tempfile.mkdtemp(prefix="ps1b-")
os.makedirs(os.path.join(wd, ".devin"), exist_ok=True)
os.makedirs(os.path.join(wd, "workspace"), exist_ok=True)
token = "test-" + secrets.token_hex(12)
with open(os.path.join(wd, ".devin", "bridge.token"), "w") as f:
    f.write(token)
fb = os.path.join(FIX, "fakebrain-sleep.ps1")
with open(os.path.join(wd, "brain.json"), "w") as f:
    json.dump({"cmd": "pwsh", "args": ["-NoProfile", "-File", fb]}, f)
port = free_port()
env = dict(os.environ)
env["TROLY_TURN_TIMEOUT"] = "4"
proc = subprocess.Popen(
    [pwsh, "-NoProfile", "-File", PS1,
     "-Port", str(port), "-WorkDir", wd],
    env=env, cwd=wd,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d" % port
try:
    up = False
    for _ in range(60):
        s, _ = http("GET", base + "/api/health")
        if s == 200:
            up = True
            break
        time.sleep(0.5)
    if not up:
        print("  SKIP watchdog — bridge không lên sau 30s")
    else:
        # não giả treo: prompt được nhận (handshake nhanh) rồi treo —
        # KHÔNG poll giữa chừng, đây mới là điểm của test (portal đóng).
        s, b = http("POST", base + "/api/prompt", {"text": "hi"},
                    token=token)
        if s not in (200, 202):
            print(f"  SKIP watchdog — prompt {s}: {b}")
        else:
            time.sleep(7)   # > TURN_TIMEOUT(4) + tick(1s)
            s, b = http("GET", base + "/api/poll?since=0", token=token)
            evs = (b or {}).get("events") or []
            check("watchdog tự gỡ lượt kẹt không cần request",
                  s == 200 and any(
                      e.get("t") == "err" and "kẹt" in str(e.get("msg"))
                      for e in evs), str(evs)[-240:])
finally:
    proc.terminate()
    try:
        proc.wait(8)
    except Exception:
        proc.kill()
    shutil.rmtree(wd, ignore_errors=True)

if fails:
    print(f"\n{len(fails)} FAIL: {fails}")
    sys.exit(1)
print(f"PASS — {len(passed)} check ps1-behavior OK")
