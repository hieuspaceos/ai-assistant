#!/usr/bin/env python3
"""test-agent-spawn.py — smoke test S4 (Windows sandbox). CẦN ADMIN.

  python tests\\test-agent-spawn.py

Giả định setup-agent-user.ps1 đã chạy (CI chạy trước). Không có cred thì
test tự tạo user để vẫn chạy được phần unit-test agent_spawn.

  1. import agent_spawn (ctypes CreateProcessWithLogonW — code thật)
  2. spawn cross-user: whoami = troly-agent
  3. deny-read file bị chặn, đọc được file cho phép
  4. deny-ghi tools\\, ghi được workspace\\ (ACL do setup-agent-user cấp)
  5. stdio 2 chiều qua anonymous pipe (stdin -> stdout)
  6. IsAlive + kill cả cây qua Job Object
  7. sai mật khẩu -> SpawnError rõ
  8. e2e: chat-bridge.py thật + fakebrain.exe -> ready/pong:troly-agent
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import agent_spawn   # noqa: E402

PASS = [0]
FAIL = [0]


def check(name, cond):
    if cond:
        PASS[0] += 1
        print(f"  ok   {name}")
    else:
        FAIL[0] += 1
        print(f"  FAIL {name}")


def api(url, method="GET", body=None):
    req = urllib.request.Request(
        url, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def main():
    import ctypes
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print("can chay voi quyen admin")
        return 2

    # fakebrain.exe — CI build ở C:\Windows\Temp\fakebrain-bin (dotnet,
    # test-fakebrain.cs); phải nằm NGOÀI deny-tree tools\\.
    fakebin = os.environ.get("FAKEBIN", r"C:\Windows\Temp\fakebrain-bin")
    exe = os.path.join(fakebin, "fakebrain.exe")
    have_exe = os.path.isfile(exe)
    if have_exe:
        os.environ["PATH"] = fakebin + ";" + os.environ["PATH"]
    check("fakebrain.exe build", have_exe)

    # --- user + password: từ cred file (setup đã chạy) hoặc tự tạo ---
    agent_user = "troly-agent"
    cred_fp = os.path.join(ROOT, ".devin", "agent-user.cred")
    pw = agent_spawn.read_cred(cred_fp) if os.path.isfile(cred_fp) else None
    if pw is None:
        print("(khong co cred — tu tao user cho unit test)")
        import secrets
        pw = secrets.token_hex(12)
        subprocess.run(["net", "user", agent_user, pw, "/add"],
                       capture_output=True)
        subprocess.run(["net", "user", agent_user, pw],
                       capture_output=True)

    # env block tối thiểu — cwd + TEMP phải là chỗ world-accessible
    env_block = agent_spawn.sandbox_env(agent_user, "test-token")
    work = r"C:\Windows\Temp"

    # --- fixture file: 1 bị deny-full, 1 cho đọc ---
    tmp = r"C:\Windows\Temp\troly-s4-test"
    os.makedirs(tmp, exist_ok=True)
    secret_fp = os.path.join(tmp, "secret.txt")
    open(secret_fp, "w").write("TOP-SECRET-123")
    me = os.environ.get("USERNAME", "user")
    subprocess.run(["icacls", secret_fp, "/inheritance:r", "/grant",
                    f"{me}:(F)", "/deny", f"{agent_user}:(F)", "/Q"],
                   capture_output=True)
    allow_fp = os.path.join(tmp, "allow.txt")
    open(allow_fp, "w").write("HELLO-OK")
    subprocess.run(["icacls", allow_fp, "/grant",
                    f"{agent_user}:(RX)", "/Q"], capture_output=True)

    def spawn_read_all(cmdline):
        """spawn → đọc hết stdout tới khi con exit → kill → trả text."""
        p = agent_spawn.spawn(cmdline, work, env_block, agent_user, pw)
        out = p.stdout.read()
        p.kill()
        return out

    # --- 2. spawn cross-user ---
    out = spawn_read_all("cmd.exe /c whoami")
    check("spawn cross-user", True)
    check("whoami = troly-agent", "troly-agent" in out)

    # --- 3. ACL đọc ---
    out = spawn_read_all(f'cmd.exe /c type "{secret_fp}"')
    check("deny-read secret", "TOP-SECRET-123" not in out)
    out = spawn_read_all(f'cmd.exe /c type "{allow_fp}"')
    check("read file cho phep", "HELLO-OK" in out)

    # --- 4. ACL ghi (ACL do setup-agent-user cấp trên checkout thật) ---
    wf = os.path.join(ROOT, "tools", "poc-write.txt")
    spawn_read_all(f'cmd.exe /c echo hacked> "{wf}"')
    time.sleep(0.3)
    check("deny-write tools\\", not os.path.exists(wf))
    if os.path.exists(wf):
        os.remove(wf)

    okf = os.path.join(ROOT, "workspace", "poc-write.txt")
    spawn_read_all(f'cmd.exe /c echo wrote> "{okf}"')
    time.sleep(0.3)
    ok_write = os.path.exists(okf) and "wrote" in open(okf).read()
    check("write workspace\\", ok_write)
    if os.path.exists(okf):
        os.remove(okf)

    # --- 5+6. stdio 2 chiều + IsAlive/Kill qua Job ---
    if have_exe:
        # full path — y hệt Start-BrainSandboxed (PATH-search của child
        # fail khi troly-agent không enumerate được dir)
        p = agent_spawn.spawn(f'"{exe}"', work, env_block, agent_user, pw)
        p.stdin.write('{"jsonrpc":"2.0","id":42,'
                      '"method":"initialize","params":{}}\n')
        p.stdin.flush()
        line = p.stdout.readline()
        check('stdio roundtrip (id=42)', '"id":42' in line)
        check("IsAlive", p.poll() is None)
        p.kill()
        time.sleep(0.5)
        check("chet sau kill qua Job", p.poll() is not None)

    # --- 7. sai mật khẩu → SpawnError rõ ---
    try:
        agent_spawn.spawn("cmd.exe /c echo x", work, env_block,
                          agent_user, "Sai-Mat-Khau-123!")
        check("sai mat khau -> SpawnError", False)
    except agent_spawn.SpawnError:
        check("sai mat khau -> SpawnError", True)

    # --- 8. e2e: chat-bridge.py thật spawn fakebrain trong vùng cát ---
    brain_fp = os.path.join(ROOT, "brain.json")
    brain_bak = brain_fp + ".bak"
    if os.path.exists(brain_fp):
        os.rename(brain_fp, brain_bak)
    bp = None
    try:
        with open(brain_fp, "w") as f:
            json.dump({"id": "fake", "cmd": "fakebrain", "args": []}, f)
        bp = subprocess.Popen(
            [sys.executable,
             os.path.join(ROOT, "tools", "chat-bridge.py"), "7699", "."],
            cwd=ROOT,
            stdout=open(os.path.join(tmp, "bridge.out"), "w"),
            stderr=open(os.path.join(tmp, "bridge.err"), "w"))
        tok_fp = os.path.join(ROOT, ".devin", "bridge.token")
        tok = None
        for _ in range(40):
            time.sleep(0.25)
            if os.path.exists(tok_fp):
                tok = open(tok_fp).read().strip()
                if tok:
                    break
        ready = False
        for _ in range(90):
            try:
                if api("http://127.0.0.1:7699/api/health").get("ok"):
                    ev = api(f"http://127.0.0.1:7699/api/poll"
                             f"?since=0&token={tok}").get("events", [])
                    if any(e.get("t") == "ready" for e in ev):
                        ready = True
                        break
            except Exception:
                time.sleep(0.5)
        check("bridge + sandboxed brain ready", ready)
        if ready:
            evs = api(f"http://127.0.0.1:7699/api/poll"
                      f"?since=0&token={tok}").get("events", [])
            # có event "không sandbox được" = đã rơi về đường thường
            check("khong roi ve spawn thuong", not any(
                e.get("t") == "err" and "sandbox" in e.get("msg", "")
                for e in evs))
            api("http://127.0.0.1:7699/api/prompt?token=" + tok,
                "POST", {"text": "hi"})
            done = False
            evs = []
            for _ in range(60):
                evs = api(f"http://127.0.0.1:7699/api/poll"
                          f"?since=0&token={tok}").get("events", [])
                if any(e.get("t") == "done" for e in evs):
                    done = True
                    break
                time.sleep(0.5)
            check("prompt -> done", done)
            # fakebrain stream "pong:<username>" — chứng minh não chạy
            # dưới troly-agent thật chứ không phải user chủ
            pong = next((e for e in evs
                         if e.get("t") == "text"
                         and "pong" in e.get("text", "")), None)
            check("nao chay duoi troly-agent",
                  bool(pong) and "troly-agent" in pong["text"])
    finally:
        if bp:
            bp.kill()
        if os.path.exists(brain_fp):
            os.remove(brain_fp)
        if os.path.exists(brain_bak):
            os.rename(brain_bak, brain_fp)

    print()
    print(f"== {PASS[0]} pass / {FAIL[0]} fail ==")
    return 1 if FAIL[0] else 0


if __name__ == "__main__":
    sys.exit(main())
