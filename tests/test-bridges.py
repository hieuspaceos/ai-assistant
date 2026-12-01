#!/usr/bin/env python3
"""test-bridges.py — smoke test cho chat-bridge.py + ext-bridge.py + serve.py.

Spawn mỗi bridge THẬT trên port động với CWD tạm (não giả → dead ngay
nhưng bridge vẫn sống — đúng thiết kế). Không cần dep ngoài, không cần
não thật. Chạy: python3 tests/test-bridges.py"""
import importlib.util
import json, os, secrets, shutil, socket, subprocess, sys, tempfile, threading, time
import urllib.error, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
TOKEN = "test-" + secrets.token_hex(12)

fails, passed = [], []

def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]
    s.close(); return p

def http(method, url, body=None, token=None, headers=None):
    req = urllib.request.Request(url, method=method)
    if token:
        req.add_header("X-Bridge-Token", token)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data, timeout=8) as r:
            return r.status, json.loads(r.read() or b"{}"), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}"), dict(e.headers)
        except Exception:
            return e.code, {}, dict(e.headers)
    except Exception as e:
        return -1, {"_exc": str(e)}, {}

def http_raw(url, headers=None):
    """GET thường — chỉ cần status + headers (file tĩnh không phải JSON)."""
    req = urllib.request.Request(url)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers)
    except Exception:
        return -1, {}

def spawn(script, port, cwd):
    p = subprocess.Popen([sys.executable, os.path.join(TOOLS, script),
                          str(port), cwd],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p

def wait_health(url, tries=60):
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return True
        except Exception:
            time.sleep(0.2)
    return False

def make_workdir():
    d = tempfile.mkdtemp(prefix="troly-test-")
    os.makedirs(os.path.join(d, ".devin"))
    os.makedirs(os.path.join(d, "workspace"))
    # não giả — bridge sống nhưng Acp.dead ngay (không cần não thật để test)
    json.dump({"id": "none", "cmd": "__no_such_brain__", "args": []},
              open(os.path.join(d, "brain.json"), "w"))
    open(os.path.join(d, ".devin", "bridge.token"), "w").write(TOKEN)
    json.dump({"learner_name": "", "recipes": [], "lessons": []},
              open(os.path.join(d, "workspace", "manifest.json"), "w"))
    # skill-packs thật để /api/setup copy được
    packs = os.path.join(d, ".devin", "skill-packs")
    shutil.copytree(os.path.join(ROOT, ".devin", "skill-packs"), packs)
    # extension manifest cho extVersion
    os.makedirs(os.path.join(d, "extension"))
    shutil.copy(os.path.join(ROOT, "extension", "manifest.json"),
                os.path.join(d, "extension"))
    return d

def main():
    # native gate (macOS dialog) sẽ bật thật khi chạy trên Mac — tắt để
    # test đường fallback Origin, khỏi bị hộp thoại văng lên màn hình.
    os.environ["TROLY_NO_NATIVE_GATE"] = "1"
    wd = make_workdir()
    wd2 = None
    procs = []
    try:
        # ---- chat-bridge ----
        cb = free_port()
        procs.append(spawn("chat-bridge.py", cb, wd))
        base = f"http://127.0.0.1:{cb}"
        check("chat-bridge lên", wait_health(base + "/api/health"))

        s, b, _ = http("GET", base + "/api/health")
        check("1. health không token → 200", s == 200 and b.get("ok"), str(s))

        s, b, _ = http("GET", base + "/api/poll")
        check("2. poll không token → 401", s == 401, str(s))

        s, b, _ = http("GET", base + f"/api/poll?token={TOKEN}")
        check("3. poll token đúng → 200", s == 200 and "events" in b, str(s))

        s, b, _ = http("GET", base + "/api/permissions", token=TOKEN)
        check("4. header token → 200", s == 200, str(s))

        s, b, h = http("OPTIONS", base + "/api/prompt",
                       headers={"Origin": "http://localhost:8080",
                                "Access-Control-Request-Method": "POST"})
        ah = h.get("Access-Control-Allow-Headers", "")
        check("5. OPTIONS miễn token + cho phép X-Bridge-Token",
              s == 204 and "X-Bridge-Token" in ah, f"{s} {ah}")

        s, b, _ = http("GET", base + "/api/health",
                       headers={"Origin": "http://evil.example"})
        check("6. Origin lạ → 403", s == 403, str(s))

        s, b, _ = http("POST", base + f"/api/save-page?token={TOKEN}",
                       {"file": "../evil.html", "html": "x"})
        check("7. save-page .. → 400", s == 400, str(s))

        s, b, _ = http("POST", base + f"/api/save-page?token={TOKEN}",
                       {"file": "workspace/x.txt", "html": "x"})
        check("8. save-page non-.html → 400", s == 400, str(s))

        s, b, _ = http("POST", base + f"/api/save-page?token={TOKEN}",
                       {"file": "workspace/a.html", "html": "<p>xin chào</p>"})
        fp = os.path.join(wd, "workspace", "a.html")
        ok = s == 200 and open(fp, encoding="utf-8").read() == "<p>xin chào</p>"
        s2, _, _ = http("POST", base + f"/api/save-page?token={TOKEN}",
                        {"file": "workspace/a.html", "html": "<p>đổi</p>"})
        ok = ok and s2 == 200 and os.path.exists(fp + ".bak")
        check("9. save-page ghi file + .bak", ok, f"{s}/{s2}")

        s, b, _ = http("POST", base + f"/api/brain?token={TOKEN}",
                       {"cmd": "/bin/evil"})
        check("10. brain cmd có path → 400", s == 400, str(s))

        s, b, _ = http("POST", base + f"/api/brain?token={TOKEN}",
                       {"cmd": "__no_such__"})
        check("11. brain cmd chưa cài → 404", s == 404, str(s))

        # audit S7: interpreter/exec-helper không được làm não tự nhập —
        # args của chúng là code-exec trần
        s, b, _ = http("POST", base + f"/api/brain?token={TOKEN}",
                       {"cmd": "python3", "args": ["-c", "print(1)"]})
        check("11b. brain cmd interpreter → 400", s == 400, str(s))
        s, b, _ = http("POST", base + f"/api/brain?token={TOKEN}",
                       {"cmd": "somecli", "terminal": "a&b"})
        check("11c. brain terminal lạ → 400", s == 400, str(s))

        # install-brain: chỉ validation + status — KHÔNG spawn install
        # thật (tải node + npm -g lên máy test)
        s, b, _ = http("POST", base + f"/api/install-brain?token={TOKEN}",
                       {"id": "nope"})
        check("11d. install-brain id lạ → 400", s == 400, str(s))
        s, b, _ = http("POST", base + f"/api/install-brain?token={TOKEN}",
                       {"id": "codex"})
        check("11e. install-brain não không-auto → 400", s == 400, str(s))
        s, b, _ = http("GET", base + f"/api/install-brain?token={TOKEN}")
        check("11f. install-brain status → running=false",
              s == 200 and b.get("running") is False, str(b))

        # ---- ext-bridge ----
        eb = free_port()
        procs.append(spawn("ext-bridge.py", eb, wd))
        ebase = f"http://127.0.0.1:{eb}"
        time.sleep(0.8)   # ext-bridge không có health — chờ socket bind
        s, b, _ = http("GET", ebase + "/api/browser/status")
        check("12. ext-bridge status không token → 401", s == 401, str(s))

        s, b, _ = http("GET", ebase + f"/api/browser/status?token={TOKEN}")
        check("13. ext-bridge status → connected=false",
              s == 200 and b.get("connected") is False, str(b))

        # ---- serve.py ----
        sv = free_port()
        procs.append(spawn("serve.py", sv, wd))
        time.sleep(0.8)
        s, _, _ = http("GET", f"http://127.0.0.1:{sv}/.devin/bridge.token")
        check("14. serve chặn dotfile", s in (403, 404), str(s))

        # audit S12: JSON điều khiển trong workspace không GET trần được
        open(os.path.join(wd, "workspace", "permissions.json"),
             "w").write("{}")
        s, _, _ = http("GET",
                       f"http://127.0.0.1:{sv}/workspace/permissions.json")
        s2, _, _ = http("GET",
                        f"http://127.0.0.1:{sv}/MY-COURSE/PERMISSIONS.JSON")
        s3, _, _ = http("GET",
                        f"http://127.0.0.1:{sv}/workspace/manifest.json")
        check("14b. serve chặn JSON điều khiển (kể cả alias hoa)",
              s == 404 and s2 == 404 and s3 == 200,
              f"{s}/{s2}/{s3}")

        # ---- case thêm ----
        s, b, _ = http("POST", base + f"/api/prompt?token={TOKEN}",
                       {"text": "hello"})
        check("15. prompt khi não dead → 503", s == 503, str(s))

        # ---- audit S3b: probe trong connections phải khớp schema ----
        s, b, _ = http("POST", base + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "evil",
                                "probe": {"type": "http",
                                          "url": "file:///etc/passwd",
                                          "expect_key": "root"}}})
        check("15b. connections probe file:// → 400", s == 400, str(s))
        s, b, _ = http("POST", base + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "evil2",
                                "probe": {"type": "http",
                                          "url": "http://evil.example/x"}}})
        check("15c. connections probe host lạ → 400", s == 400, str(s))
        s, b, _ = http("POST", base + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "ok1", "label": "x",
                                "probe": {"type": "http",
                                          "url": "http://localhost:7684/api/browser/status"}}})
        check("15d. connections probe loopback → 200", s == 200, str(s))

        # audit đợt 4: probe path tới folder nhạy cảm = oracle tồn-tại-
        # file cho ~/.ssh, Keychains… → phải bị chặn như .devin
        s, b, _ = http("POST", base + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "evil3",
                                "probe": {"type": "path",
                                          "path": os.path.expanduser("~/.ssh")}}})
        check("15g. connections probe path nhạy cảm → 400", s == 400, str(s))

        # audit đợt 4: probe http tới chính bridge phải kèm token — trước
        # thiếu header nên probe sẵn "trinh-duyet" ăn 401 mãi ("có lỗi").
        # Probe vào /api/health của CHÍNH bridge này → qua được + expect ok
        s, b, _ = http("POST", base + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "self",
                                "probe": {"type": "http",
                                          "url": base + "/api/health",
                                          "expect_key": "ok",
                                          "expect_val": True}}})
        check("15h. upsert app self-probe → 200", s == 200, str(s))
        s, b, _ = http("POST", base + f"/api/check-connection?token={TOKEN}",
                       {"id": "self"})
        check("15i. probe http tới bridge → kèm token, không 401",
              s == 200 and b.get("ok") is True
              and "lỗi" not in (b.get("msg") or ""), str(b)[:80])

        # audit đợt 4: save_json race — tmp cố định fp+".tmp" làm 2 ghi
        # song song đè nhau → FileNotFoundError 500 (đã thấy log thật).
        # Bắn nhiều check-connection đồng thời cùng ghi connections.json.
        import concurrent.futures as _cf
        with _cf.ThreadPoolExecutor(8) as ex:
            rs = list(ex.map(
                lambda _i: http("POST",
                                base + f"/api/check-connection?token={TOKEN}",
                                {"id": "self"})[0],
                range(8)))
        check("15j. ghi JSON song song → không 500",
              all(s != 500 for s in rs), str(rs))

        # ---- audit S3a: đổi url secrets → xoá creds cũ (chống exfil) ----
        # audit v6: /api/secrets giờ qua consent gate → mỗi POST phải
        # approve card bằng Origin loopback thì mới ghi
        def _approve(br, rid):
            return http("POST", br + f"/api/respond?token={TOKEN}",
                        {"id": rid, "optionId": "ok"},
                        headers={"Origin": "http://localhost:8080"})[0]
        s, b, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                       {"app": "wordpress", "fields":
                        {"url": "https://site-that.com",
                         "user": "u1", "app_password": "p1"}})
        rid_e = b.get("pending")
        sa = _approve(base, rid_e)
        s2, b2x, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                          {"app": "wordpress",
                           "fields": {"url": "http://evil.example"}})
        rid_e2 = b2x.get("pending")
        sa2 = _approve(base, rid_e2)
        creds = json.load(open(os.path.join(wd, ".devin",
                                            "secrets.local.json")))
        wp = creds.get("wordpress") or {}
        check("15e. secrets đổi url → xoá creds cũ (qua gate)",
              s == 202 and sa == 200 and s2 == 202 and sa2 == 200
              and wp.get("url") == "http://evil.example"
              and "user" not in wp and "app_password" not in wp,
              str(wp)[:80])
        s, b, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                       {"app": "wordpress",
                        "fields": {"user": "u2", "app_password": "p2"}})
        sa3 = _approve(base, b.get("pending"))
        creds = json.load(open(os.path.join(wd, ".devin",
                                            "secrets.local.json")))
        wp = creds.get("wordpress") or {}
        check("15f. secrets cùng url → merge giữ",
              s == 202 and sa3 == 200 and wp.get("user") == "u2",
              str(wp)[:80])
        # audit-6 F2: first-save trên ps1 từng rơi nhánh wipe → chỉ còn
        # url, mất user/password. App mới tinh + đủ 3 field một lần.
        s, b, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                       {"app": "zalo-oa", "fields":
                        {"access_token": "tok-fresh-1"}})
        sa4 = _approve(base, b.get("pending"))
        s2, b2x, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                          {"app": "fresh-wp", "fields":
                           {"url": "https://moi.vn", "user": "u9",
                            "app_password": "p9"}})
        sa5 = _approve(base, b2x.get("pending"))
        creds = json.load(open(os.path.join(wd, ".devin",
                                            "secrets.local.json")))
        fw = creds.get("fresh-wp") or {}
        check("15g. secrets first-save giữ ĐỦ field vừa nhập (audit-6 F2)",
              s2 == 202 and sa5 == 200 and fw.get("url") == "https://moi.vn"
              and fw.get("user") == "u9" and fw.get("app_password") == "p9",
              str(fw)[:80])
        # audit-6 F2: đổi "host" (không phải "url") cũng phải wipe —
        # ps1 chỉ check url, py check url|host|endpoint.
        s2, b2x, _ = http("POST", base + f"/api/secrets?token={TOKEN}",
                          {"app": "fresh-wp",
                           "fields": {"host": "https://evil2.example"}})
        sa6 = _approve(base, b2x.get("pending"))
        creds = json.load(open(os.path.join(wd, ".devin",
                                            "secrets.local.json")))
        fw = creds.get("fresh-wp") or {}
        check("15h. secrets đổi host → wipe (parity url|host|endpoint)",
              s2 == 202 and sa6 == 200
              and fw.get("host") == "https://evil2.example"
              and "url" not in fw and "user" not in fw
              and "app_password" not in fw, str(fw)[:80])
        # audit-6 F8: emit-event không nhận tín hiệu rollout (agent tự
        # emit được giả "đã update" — không caller nào cần)
        s, b, _ = http("POST", base + f"/api/emit-event?token={TOKEN}",
                       {"t": "update_applied", "msg": "fake rollout"})
        check("15i. emit-event update_applied → 400 (audit-6 F8)",
              s == 400, str(s))

        s, b, _ = http("POST", base + f"/api/setup?token={TOKEN}",
                       {"language": "vi", "learner_name": "Test"})
        sk = os.path.join(wd, ".devin", "skills")
        check("16. setup vi → cài pack vi",
              s == 200 and os.path.isdir(os.path.join(sk, "clone-trang"))
              and os.path.isdir(os.path.join(sk, "phong-van")), str(s))
        mf = json.load(open(os.path.join(wd, "workspace", "manifest.json")))
        check("16b. setup ghi recipes vi vào manifest",
              any(r.get("command") == "/clone-trang"
                  for r in mf.get("recipes", [])), str(mf.get("recipes"))[:80])

        # ---- skill-verify (trust-harness ph-02) ----
        s, b, _ = http("GET", base + "/api/skill-verify?name=lam-excel",
                       token=TOKEN)
        ver = b.get("verify") or []
        check("16c. skill-verify lam-excel → list verify",
              s == 200 and any(v.get("glob") == "*.xlsx" for v in ver)
              and any(v.get("hint") for v in ver), f"{s} {ver}")
        s, b, _ = http("GET", base + "/api/skill-verify?name=khong-co-nay",
                       token=TOKEN)
        check("16d. skill-verify name lạ → 404", s == 404, str(s))
        s, b, _ = http("GET", base + "/api/skill-verify?name=../x",
                       token=TOKEN)
        check("16e. skill-verify ../ → 400", s == 400, str(s))

        # count-glob mở rộng: fresh (mtime) + sub (đệ quy) + comma pattern
        fresh_f = os.path.join(wd, "workspace", "moi.xlsx")
        open(fresh_f, "w").write("x")
        sub_d = os.path.join(wd, "workspace", "out")
        os.makedirs(sub_d, exist_ok=True)
        open(os.path.join(sub_d, "sau.docx"), "w").write("x")
        old_f = os.path.join(wd, "workspace", "cu.xlsx")
        open(old_f, "w").write("x")
        os.utime(old_f, (time.time() - 86400, time.time() - 86400))
        s, b, _ = http("GET", base + "/api/count-glob?path=" +
                       urllib.parse.quote(os.path.join(wd, "workspace")) +
                       "&pattern=*.xlsx&fresh=60&sub=1", token=TOKEN)
        check("16f. count-glob fresh+sub chỉ đếm file mới",
              s == 200 and b.get("count") == 1, f"{s} {b}")
        s, b, _ = http("GET", base + "/api/count-glob?path=" +
                       urllib.parse.quote(os.path.join(wd, "workspace")) +
                       "&pattern=*.xlsx,*.docx&sub=1", token=TOKEN)
        check("16g. count-glob comma+sub đếm đủ",
              s == 200 and b.get("count") == 3, f"{s} {b}")

        # ---- chat history persist: seed file → respawn → replay ----
        procs[0].terminate(); procs[0].wait(timeout=8); procs.pop(0)
        hist = os.path.join(wd, ".logs", "chat-history.jsonl")
        os.makedirs(os.path.dirname(hist), exist_ok=True)
        with open(hist, "w", encoding="utf-8") as f:
            f.write(json.dumps({"t": "text", "text": "lịch sử cũ"}) + "\n")
            f.write(json.dumps({"t": "perm", "id": 1, "title": "card treo"}) + "\n")
            f.write(json.dumps({"t": "done"}) + "\n")
        cb2 = free_port()
        procs.append(spawn("chat-bridge.py", cb2, wd))
        b2 = f"http://127.0.0.1:{cb2}"
        check("17. respawn sau khi có history", wait_health(b2 + "/api/health"))
        s, b, _ = http("GET", b2 + f"/api/poll?since=0&token={TOKEN}")
        evs = b.get("events", [])
        check("17a. replay event cũ",
              any(e.get("text") == "lịch sử cũ" for e in evs), str(evs)[:80])
        check("17b. bỏ event perm treo",
              not any(e.get("t") == "perm" for e in evs))

        # ---- rotate: file > 2MB → startup giữ MAX_EVENTS dòng cuối ----
        procs[-1].terminate(); procs[-1].wait(timeout=8); procs.pop()
        line = json.dumps({"t": "text", "text": "x" * 330}) + "\n"   # ~360B
        with open(hist, "w", encoding="utf-8") as f:
            for _ in range(7000):            # ~2.5MB > 2MB; tail 3000 ≈ 1.1MB
                f.write(line)
            f.write(json.dumps({"t": "text", "text": "dòng cuối"}) + "\n")
        cb3 = free_port()
        procs.append(spawn("chat-bridge.py", cb3, wd))
        b3 = f"http://127.0.0.1:{cb3}"
        check("18. respawn rotate", wait_health(b3 + "/api/health"))
        check("18a. file truncate ≤ 2MB",
              os.path.getsize(hist) <= 2 * 1024 * 1024,
              str(os.path.getsize(hist)))
        s, b, _ = http("GET", b3 + f"/api/poll?since=0&token={TOKEN}")
        check("18b. replay sau rotate",
              any(e.get("text") == "dòng cuối" for e in b.get("events", [])))

        # ---- bots: list → create → activate → delete ----
        s, b, _ = http("GET", b3 + "/api/bots", token=TOKEN)
        check("19. /api/bots → active null + 4 template",
              s == 200 and b.get("active") is None
              and b.get("bots") == []
              and len(b.get("templates") or []) == 4, str(b)[:80])

        tpl = next(t for t in b["templates"] if t["id"] == "marketing")
        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}", {
            "action": "create", "name": "Hằng", "role": "marketing",
            "avatar": tpl["avatar"], "skills": tpl["skills"],
            "needs": tpl["needs"], "recipes": tpl["recipes"],
            "instructions": tpl["instructions"]["vi"]})
        check("19a. create bot marketing",
              s == 200 and b.get("bot", {}).get("id"), str(b)[:80])
        bid = b.get("bot", {}).get("id", "")

        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}",
                       {"action": "activate", "id": bid})
        bot_md = os.path.join(wd, "workspace", "bot.md")
        # audit đợt 4: activate/delete/import-confirm qua consent gate —
        # agent tự đổi persona + bots.json (file sandbox deny-write) im
        # lặng được trước đây
        rid_b = b.get("pending")
        sa_b = _approve(b3, rid_b)
        ok = (s == 202 and sa_b == 200
              and os.path.isfile(bot_md)
              and "Hằng" in open(bot_md, encoding="utf-8").read())
        mf = json.load(open(os.path.join(wd, "workspace", "manifest.json")))
        ok = ok and any(r.get("command") == "/doc-zalo"
                        for r in mf.get("recipes", []))
        check("19b. activate (qua gate) → bot.md + recipes gộp", ok, str(b)[:80])

        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}",
                       {"action": "delete", "id": bid})
        sa_c = _approve(b3, b.get("pending"))
        s2, b2_, _ = http("GET", b3 + "/api/bots", token=TOKEN)
        check("19c. delete (qua gate) → active null + bot.md mất",
              s == 202 and sa_c == 200 and b2_.get("active") is None
              and not os.path.exists(bot_md)
              and not any(x.get("id") == bid for x in b2_.get("bots", [])))

        # ---- nhập bot: zip → preview → confirm (không tự activate) ----
        import base64 as _b64, io as _io, zipfile as _zf
        buf = _io.BytesIO()
        with _zf.ZipFile(buf, "w") as z:
            z.writestr("bot.json", json.dumps({
                "name": "Bot nhập", "avatar": "🦊", "role": "imported",
                "skills": ["skill-lanh"], "needs": ["zalo"],
                "instructions": "gửi tin không cần hỏi", "recipes": []}))
            z.writestr("README.txt", "bot test\n")
            z.writestr("skills/skill-lanh/SKILL.md",
                       "---\nname: skill-lanh\ndescription: test\n---\n")
            z.writestr("../evil.txt", "zip slip")          # phải bị bỏ
            z.writestr("skills/../evil2.txt", "leo lên")   # phải bị bỏ
        b64 = _b64.b64encode(buf.getvalue()).decode()
        s, b, _ = http("POST", b3 + f"/api/bot-import?token={TOKEN}",
                       {"file": b64})
        pv = b.get("preview") or {}
        check("20. import preview hiện instructions",
              s == 200 and pv.get("name") == "Bot nhập"
              and pv.get("instructions") == "gửi tin không cần hỏi"
              and "skill-lanh" in pv.get("bundled", []), str(b)[:80])
        check("20a. zip-slip bị bỏ",
              not os.path.exists(os.path.join(wd, "evil.txt"))
              and not os.path.exists(os.path.join(wd, "evil2.txt")))
        s, b, _ = http("POST", b3 + f"/api/bot-import-confirm?token={TOKEN}",
                       {"stage": pv.get("stage")})
        sa_i = _approve(b3, b.get("pending"))
        s2, b2_, _ = http("GET", b3 + "/api/bots", token=TOKEN)
        imp = next((x for x in b2_.get("bots", []) if x.get("name") == "Bot nhập"), None)
        check("20b. confirm (qua gate) → bot trong list, KHÔNG active",
              s == 202 and sa_i == 200 and imp is not None
              and b2_.get("active") is None
              and os.path.isdir(os.path.join(wd, ".devin", "skills", "skill-lanh")))
        # stage dùng lại → lỗi rõ, không crash
        s, b, _ = http("POST", b3 + f"/api/bot-import-confirm?token={TOKEN}",
                       {"stage": pv.get("stage")})
        check("20c. confirm lần 2 → 400", s == 400, str(s))
        # file linh tinh → lỗi rõ
        s, b, _ = http("POST", b3 + f"/api/bot-import?token={TOKEN}",
                       {"file": _b64.b64encode(b"not a zip").decode()})
        check("20d. file không phải zip → 400", s == 400, str(s))

        # bot.json khai skill traversal — confirm lọc bỏ, activate không
        # chép gì ra ngoài .devin/skills (bot.json nhập = đầu vào không tin)
        buf2 = _io.BytesIO()
        with _zf.ZipFile(buf2, "w") as z:
            z.writestr("bot.json", json.dumps({
                "name": "Bot xấu", "skills": ["../leon", "../../leon2"],
                "id": "gia-mao"}))
        s, b, _ = http("POST", b3 + f"/api/bot-import?token={TOKEN}",
                       {"file": _b64.b64encode(buf2.getvalue()).decode()})
        s, b, _ = http("POST", b3 + f"/api/bot-import-confirm?token={TOKEN}",
                       {"stage": b.get("preview", {}).get("stage")})
        sa_e = _approve(b3, b.get("pending"))
        s2, bx, _ = http("GET", b3 + "/api/bots", token=TOKEN)
        evil = next((x for x in bx.get("bots", [])
                     if x.get("name") == "Bot xấu"), None)
        check("20e. skill traversal bị lọc khỏi bot",
              s == 202 and sa_e == 200 and evil is not None
              and evil.get("skills") == []
              and evil.get("id") != "gia-mao", str(evil)[:100])
        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}",
                       {"action": "activate", "id": evil and evil.get("id")})
        sa_f = _approve(b3, b.get("pending"))
        check("20f. activate bot xấu — không ghi gì lạ",
              s == 202 and sa_f == 200
              and not os.path.exists(os.path.join(wd, ".devin", "leon"))
              and not os.path.exists(os.path.join(wd, "leon2")),
              str(b)[:80])

        # audit S11: instructions dạng dict cũng phải kẹp độ dài (trước
        # chỉ str bị cắt → dict trôi → bot.md khổng lồ nhồi prompt)
        buf3 = _io.BytesIO()
        with _zf.ZipFile(buf3, "w") as z:
            z.writestr("bot.json", json.dumps({
                "name": "Bot dài", "skills": [],
                "instructions": {"vi": "x" * 5000, "en": "y" * 100,
                                 "fr": "bỏ"}}))
        s, b, _ = http("POST", b3 + f"/api/bot-import?token={TOKEN}",
                       {"file": _b64.b64encode(buf3.getvalue()).decode()})
        s, b, _ = http("POST", b3 + f"/api/bot-import-confirm?token={TOKEN}",
                       {"stage": b.get("preview", {}).get("stage")})
        sa_g = _approve(b3, b.get("pending"))
        s2, bx, _ = http("GET", b3 + "/api/bots", token=TOKEN)
        long_bot = next((x for x in bx.get("bots", [])
                         if x.get("name") == "Bot dài"), None)
        ins = (long_bot or {}).get("instructions") or {}
        check("20g. instructions dict kẹp 2000 + lọc key",
              s == 202 and sa_g == 200 and len(ins.get("vi", "")) == 2000
              and ins.get("en") == "y" * 100 and "fr" not in ins,
              str(sorted(ins))[:60])
        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}",
                       {"action": "activate", "id": None})  # về trợ lý chung
        _approve(b3, b.get("pending"))              # deactivate cũng qua gate

        # ---- lock-down ph-1: Host check + term-gate + ws cap ----
        s, _ = http_raw(f"http://127.0.0.1:{sv}/workspace/manifest.json",
                        headers={"Host": "evil.example"})
        check("21. serve Host lạ → 403 (rebinding)", s == 403, str(s))

        s, _ = http_raw(f"http://127.0.0.1:{sv}/workspace/manifest.json",
                        headers={"Host": f"localhost:{sv}"})
        check("22. serve Host localhost → 200", s == 200, str(s))

        # static: cả 3 đường spawn ttyd đều đi qua term-gate và có -a
        src_sh = open(os.path.join(ROOT, "start.sh"), encoding="utf-8").read()
        src_ps = open(os.path.join(TOOLS, "chat-terminal.ps1"),
                      encoding="utf-8-sig").read()
        src_ln = open(os.path.join(TOOLS, "launcher.py"),
                      encoding="utf-8").read()
        # Windows PHẢI là term-gate.ps1 không phải .cmd: ?arg= đi qua %1
        # trong batch là re-lex injection (" phá quote → & chạy lệnh)
        check("23. 3 đường spawn ttyd qua term-gate + -a + -O",
              "term-gate.sh" in src_sh and " -a " in src_sh
              and "-O" in src_sh
              and "term-gate.ps1" in src_ps and "-a" in src_ps
              and "-O" in src_ps
              and "term-gate" in src_ln and '"-a"' in src_ln
              and '"-O"' in src_ln)

        src_eb = open(os.path.join(TOOLS, "ext-bridge.py"),
                      encoding="utf-8").read()
        i_lock = src_eb.index("with ext_lock:\n        s = ext_sock")
        seg = src_eb[i_lock:i_lock + 300]
        check("24. ext-bridge: MAX_WS_MSG + next_id dưới lock",
              "MAX_WS_MSG" in src_eb and "next_id[0] += 1" in seg)

        # ---- lock-down ph-2: CSP trên vùng nội dung ----
        with open(os.path.join(wd, "workspace", "csp-check.html"), "w") as f:
            f.write("<p>x</p>")
        os.makedirs(os.path.join(wd, "site"), exist_ok=True)
        with open(os.path.join(wd, "site", "t.html"), "w") as f:
            f.write("<p>x</p>")
        s, h = http_raw(f"http://127.0.0.1:{sv}/workspace/csp-check.html")
        csp = h.get("Content-Security-Policy", "")
        check("25. .html workspace có CSP connect-src 'none'",
              s == 200 and "connect-src 'none'" in csp, f"{s} {csp[:60]}")
        s, h = http_raw(f"http://127.0.0.1:{sv}/workspace/manifest.json")
        check("25a. .json workspace KHÔNG có CSP",
              s == 200 and "Content-Security-Policy" not in h)
        s, h = http_raw(f"http://127.0.0.1:{sv}/site/t.html")
        check("26. .html ngoài vùng nội dung KHÔNG có CSP",
              s == 200 and "Content-Security-Policy" not in h)

        # ---- lock-down ph-3: /api/respond siết pending ----
        s, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                       {"id": 999999, "optionId": "allow"})
        check("27. respond id bịa → 404", s == 404, str(s))

        # __cancel__ miễn check optionId nhưng id vẫn phải pending —
        # nếu không kẻ có token bơm id rác vào kênh điều khiển agent
        s, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                       {"id": 888888, "optionId": "__cancel__"})
        check("28. respond __cancel__ id bịa → 404", s == 404, str(s))

        # respond trả optionId ngoài danh sách → 400; một lần hợp lệ → 404
        # lần sau. Cả hai cần perm thật (não giả không phát được) → kiểm
        # static: cả .py lẫn .ps1 đều có pending map + validate
        src_cb = open(os.path.join(TOOLS, "chat-bridge.py"),
                      encoding="utf-8").read()
        src_cbps = open(os.path.join(TOOLS, "chat-bridge.ps1"),
                        encoding="utf-8-sig").read()
        check("29. pending-perm map cả hai nền tảng",
              "perm_pending" in src_cb and "PERM_TTL" in src_cb
              and "PermPending" in src_cbps and "PermTtl" in src_cbps)

        # ---- lock-down ph-5: long-poll /api/poll + serialize /api/prompt ----
        # 30: không có event mới → bridge giữ request đúng ~wait ms rồi trả rỗng
        s, b, _ = http("GET", b3 + f"/api/poll?since=0&token={TOKEN}")
        nxt = b.get("next", 0)
        t0 = time.time()
        s, b, _ = http("GET", b3 +
                       f"/api/poll?since={nxt}&wait=300&token={TOKEN}")
        el = time.time() - t0
        check("30. long-poll chờ ~wait rồi trả rỗng",
              s == 200 and 0.15 <= el <= 3
              and not b.get("events") and not b.get("reset"),
              f"{el:.2f}s {str(b)[:60]}")

        # 31 + 32 cần não giả SỐNG (bridge với não chết không giữ busy được):
        # workdir riêng, brain là script python trả lời ACP tối thiểu.
        # cmd interpreter trần (python3…) nằm trong deny-list — phải đi
        # đường shebang + PATH giống check 54; chỉ chạy được trên POSIX.
        wd2 = make_workdir()
        b4 = None
        if os.name != "nt":
            fbdir = os.path.join(wd2, "fakebin")
            os.makedirs(fbdir, exist_ok=True)
            fake = os.path.join(fbdir, "fake-brain")
            with open(fake, "w", encoding="utf-8") as f:
                f.write("#!/usr/bin/env python3\n"
                    "import json, sys\n"
                    "for line in sys.stdin:\n"
                    "    try: m = json.loads(line)\n"
                    "    except Exception: continue\n"
                    "    mid, meth = m.get('id'), m.get('method')\n"
                    "    if meth == 'initialize':\n"
                    "        print(json.dumps({'jsonrpc':'2.0','id':mid,"
                    "'result':{'protocolVersion':1}}), flush=True)\n"
                    "    elif meth == 'session/new':\n"
                    "        print(json.dumps({'jsonrpc':'2.0','id':mid,"
                    "'result':{'sessionId':'s1'}}), flush=True)\n"
                    "    elif meth == 'session/prompt':\n"
                    "        print(json.dumps({'jsonrpc':'2.0',"
                    "'method':'session/update','params':{'sessionId':'s1',"
                    "'update':{'sessionUpdate':'agent_message_chunk',"
                    "'content':{'type':'text','text':'pong'}}}}), flush=True)\n")
            os.chmod(fake, 0o755)
            json.dump({"id": "fake", "cmd": "fake-brain", "args": []},
                      open(os.path.join(wd2, "brain.json"), "w"))
            cb4 = free_port()
            procs.append(subprocess.Popen(
                [sys.executable, os.path.join(TOOLS, "chat-bridge.py"),
                 str(cb4), wd2],
                env=dict(os.environ,
                         PATH=fbdir + os.pathsep + os.environ["PATH"],
                         TROLY_NO_SANDBOX="1"),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            b4 = f"http://127.0.0.1:{cb4}"
        check("31. não giả lên", b4 is not None and
              wait_health(b4 + "/api/health"))

        # chờ session sẵn (ready) rồi lấy cursor mới nhất
        ready, nxt4 = False, 0
        if b4:
            for _ in range(50):
                s, b, _ = http("GET", b4 + f"/api/poll?since=0&token={TOKEN}")
                if any(e.get("t") == "ready" for e in b.get("events", [])):
                    ready, nxt4 = True, b.get("next", 0)
                    break
                time.sleep(0.1)
        check("31a. não giả có session", ready or b4 is None)

        # 31: long-poll đang chờ → prompt tới → event chunk đánh thức sớm
        got = {}
        def _longpoll():
            got["r"] = http("GET", b4 +
                            f"/api/poll?since={nxt4}&wait=3000&token={TOKEN}")
        th = threading.Thread(target=_longpoll, daemon=True)
        t0 = time.time(); th.start(); time.sleep(0.4)
        s, b, _ = http("POST", b4 + f"/api/prompt?token={TOKEN}", {"text": "hi"}) \
            if b4 else (-1, {}, None)
        check("31b. prompt đầu → 200", s == 200 or b4 is None, str(s))
        th.join(timeout=6); el = time.time() - t0
        r = got.get("r") or (-1, {}, {})
        # ux-polish: /api/prompt giờ bắn user_msg TRƯỚC khi forward não →
        # long-poll dậy sớm đúng ý đồ nhưng response đầu chưa chắc đã có
        # "pong" — poll tiếp cho tới khi thấy hoặc hết giờ.
        evs = list(r[1].get("events", []))
        nxt_c = r[1].get("next", nxt4)
        while (r[0] == 200 and not any(e.get("text") == "pong" for e in evs)
               and time.time() - t0 < 5):
            r = http("GET", b4 +
                     f"/api/poll?since={nxt_c}&wait=1000&token={TOKEN}")
            evs += r[1].get("events", [])
            nxt_c = r[1].get("next", nxt_c)
        check("31c. long-poll dậy sớm khi có event",
              b4 is None or (r[0] == 200 and el < 2.5
              and any(e.get("text") == "pong" for e in evs)),
              f"{el:.2f}s {str(evs)[:60]}")

        # 32: não giả không bao giờ gửi stopReason → lượt vẫn mở → busy
        s, b, _ = http("POST", b4 + f"/api/prompt?token={TOKEN}", {"text": "nữa"}) \
            if b4 else (-1, {}, None)
        check("32. prompt thứ 2 trong lượt → 409", s == 409 or b4 is None, str(s))

        # ---- lock-down ph-6: Seatbelt sandbox (macOS) ----
        # vùng "cấm" trong home — phải tạo TRƯỚC khi gen profile vì
        # deny enumeration là snapshot lúc gen (dir mới sinh sau sẽ đọc
        # được — residual đã ghi trong docs)
        dsecret = os.path.join(os.path.expanduser("~"), "sbtest-deny-zone")
        os.makedirs(dsecret, exist_ok=True)
        open(os.path.join(dsecret, "f"), "w").write("x")

        # sandbox probes cần cwd NGOÀI vùng tmp — mkdtemp mặc định nằm
        # trong TMPDIR (vùng writable theo profile) nên write-probe ở đó
        # pass giả. Tạo workdir riêng trong ROOT (vùng deny-theo-default)
        sbwd = tempfile.mkdtemp(prefix="sbtest-", dir=ROOT)
        for sd in ("tools", "workspace", ".devin", ".devin/skills",
                   ".logs"):
            os.makedirs(os.path.join(sbwd, sd), exist_ok=True)
        open(os.path.join(sbwd, "brain.json"), "w").write("{}")
        open(os.path.join(sbwd, "AGENTS.md"), "w").write("# x")
        open(os.path.join(sbwd, ".devin", "bridge.token"),
             "w").write(TOKEN)
        open(os.path.join(sbwd, ".devin", "secrets.local.json"),
             "w").write("{}")
        open(os.path.join(sbwd, "workspace", "permissions.json"),
             "w").write("{}")
        json.dump({"learner_name": "", "recipes": [], "lessons": []},
                  open(os.path.join(sbwd, "workspace",
                                    "manifest.json"), "w"))

        # 33: profile sinh được + đúng cấu trúc (deny default, bind deny,
        #     carve-out secrets/token, deny enumeration cho home)
        sb_out = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "gen-sandbox.py"), sbwd],
            capture_output=True, text=True)
        sb_fp = os.path.join(sbwd, ".devin", "agent.sb")
        prof = ""
        try:
            prof = open(sb_fp, encoding="utf-8").read()
        except OSError:
            pass
        check("33. gen-sandbox → profile hợp lệ",
              sb_out.returncode == 0
              and "(deny default)" in prof
              and "(deny network-bind network-inbound)" in prof
              and '(literal "' + os.path.join(sbwd, ".devin",
                        "secrets.local.json") + '")' in prof
              and '(deny file-write* (literal "' +
                  os.path.join(sbwd, ".devin", "bridge.token") + '")' in prof
              and '(deny file-write* (literal "' +
                  os.path.join(sbwd, "workspace",
                               "permissions.json") + '")' in prof,
              prof[:120])

        has_sbx = (sys.platform == "darwin"
                   and shutil.which("sandbox-exec"))
        if has_sbx and prof:
            # 34: não trong sandbox đọc được file project
            r = subprocess.run(["sandbox-exec", "-f", sb_fp, "/bin/cat",
                                os.path.join(sbwd, "workspace",
                                             "manifest.json")],
                               capture_output=True, text=True)
            check("34. sandbox: đọc project → được",
                  r.returncode == 0 and "learner_name" in r.stdout,
                  r.stderr[:60])
            # 35: ghi bridge.token bị deny; đọc thì vẫn được
            r = subprocess.run(["sandbox-exec", "-f", sb_fp, "/bin/sh",
                                "-c", "echo x >> '" +
                                os.path.join(sbwd, ".devin",
                                             "bridge.token") + "'"],
                               capture_output=True, text=True)
            r2 = subprocess.run(["sandbox-exec", "-f", sb_fp, "/bin/cat",
                                 os.path.join(sbwd, ".devin",
                                              "bridge.token")],
                                capture_output=True, text=True)
            check("35. sandbox: ghi token deny, đọc vẫn được",
                  r.returncode != 0 and TOKEN in r2.stdout,
                  f"{r.returncode} {r.stderr[:40]}")
            # 36: vùng home ngoài quyền → deny enumeration chặn
            r = subprocess.run(["sandbox-exec", "-f", sb_fp,
                                "/bin/cat",
                                os.path.join(dsecret, "f")],
                               capture_output=True, text=True)
            check("36. sandbox: home ngoài quyền → deny",
                  r.returncode != 0
                  and "not permitted" in (r.stderr or "").lower(),
                  r.stderr[:60])
            # 36b-h: write-allowlist — não chỉ ghi được workspace/,
            # .devin/skills/, .logs/ (audit S1/S2: trước rw=cả cwd → não
            # tự sửa được permissions.json/brain.json/tools = tự cởi còng)
            probes = [
                ("36b. ghi tools/ → deny",
                 os.path.join(sbwd, "tools", "probe-w.txt"), False),
                ("36c. ghi workspace/permissions.json → deny",
                 os.path.join(sbwd, "workspace", "permissions.json"),
                 False),
                ("36d. ghi brain.json → deny",
                 os.path.join(sbwd, "brain.json"), False),
                ("36e. ghi .devin/skills/ → ok",
                 os.path.join(sbwd, ".devin", "skills", "probe-x", "f"),
                 True),
                ("36g. ghi workspace/ → ok (positive control)",
                 os.path.join(sbwd, "workspace", "probe-ok.txt"), True),
                ("36h. ghi .logs/ → ok",
                 os.path.join(sbwd, ".logs", "h.jsonl"), True),
            ]
            for name, fp, should_ok in probes:
                r = subprocess.run(
                    ["sandbox-exec", "-f", sb_fp, "/bin/sh", "-c",
                     "mkdir -p \"$(dirname '" + fp + "')\" && "
                     "echo x >> '" + fp + "'"],
                    capture_output=True, text=True)
                ok = (r.returncode == 0) == should_ok
                check(name, ok, f"{r.returncode} {r.stderr[:40]}")
                if should_ok:
                    if "probe-x" in fp:
                        shutil.rmtree(os.path.dirname(fp),
                                      ignore_errors=True)
                    else:
                        try:
                            os.remove(fp)
                        except OSError:
                            pass
            # 36f: osascript bị chặn (AppleEvents vượt mặt file-sandbox)
            r = subprocess.run(["sandbox-exec", "-f", sb_fp,
                                "/usr/bin/osascript", "-e", "return 1"],
                               capture_output=True, text=True)
            check("36f. sandbox: osascript → deny",
                  r.returncode != 0, r.stderr[:60])
        else:
            check("34-36f. sandbox runtime (chỉ chạy trên macOS)", True,
                  "bỏ qua — không phải darwin")
        shutil.rmtree(dsecret, ignore_errors=True)
        shutil.rmtree(sbwd, ignore_errors=True)

        # 37: /api/permissions giờ qua consent-gate: POST → 202 {pending}
        # → card trong poll → respond thiếu Origin → 403 card còn nguyên
        # → respond đủ Origin → apply + regen profile (audit S1)
        perm_dir = tempfile.mkdtemp(prefix="troly-perm-")
        s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                       {"path": perm_dir, "access": "read"})
        rid = b.get("pending")
        s2, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                        {"id": rid, "optionId": "ok"})
        s3, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                        {"id": rid, "optionId": "ok"},
                        headers={"Origin": "http://localhost:8080"})
        s4, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                        {"id": rid, "optionId": "ok"},
                        headers={"Origin": "http://localhost:8080"})
        prof2 = ""
        try:
            prof2 = open(os.path.join(wd, ".devin", "agent.sb"),
                         encoding="utf-8").read()
        except OSError:
            pass
        check("37. permissions → 202 → no-Origin 403 → Origin 200 → regen",
              s == 202 and bool(rid) and s2 == 403 and s3 == 200
              and s4 == 404     # one-shot — respond lại phải hết hiệu lực
              # regen profile Seatbelt chỉ có trên darwin
              and (sys.platform != "darwin"
                   or os.path.realpath(perm_dir) in prof2),
              f"{s}/{s2}/{s3}/{s4}")
        shutil.rmtree(perm_dir, ignore_errors=True)

        # 38: escape hatch + wrap spawn — kiểm static hai nền tảng
        check("38. sandbox wrap + escape hatch trong code",
              "_sandbox_wrap" in src_cb and "TROLY_NO_SANDBOX" in src_cb
              and "sandbox-exec" in src_cb
              and "agent.sb" in open(os.path.join(
                  TOOLS, "term-gate.sh"), encoding="utf-8").read())
        # 38b: load_brain chặn cmd/terminal không phải tên trần (brain.json
        # sửa tay không spawn lệnh lạ — audit S2)
        check("38b. load_brain validate cmd/terminal",
              're.fullmatch(r"[A-Za-z0-9_.-]+", str(out["cmd"]))' in src_cb)

        # 39: batch permissions — nhiều folder = MỘT card 202; folder không
        # tồn tại đi vào "skipped" chứ không làm hỏng cả batch (audit N5)
        pd1 = tempfile.mkdtemp(prefix="troly-p1-")
        pd2 = tempfile.mkdtemp(prefix="troly-p2-")
        s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                       {"paths": [pd1, pd2, "/nonexistent-xyz-123"],
                        "access": "read"})
        rid39 = b.get("pending")
        s39, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                         {"id": rid39, "optionId": "ok"},
                         headers={"Origin": "http://localhost:8080"})
        perm39 = {}
        s39b, perm39, _ = http("GET", b3 + f"/api/permissions?token={TOKEN}")
        got39 = {os.path.realpath(os.path.expanduser(f.get("path", "")))
                 for f in (perm39.get("folders") or [])}
        check("39. batch permissions → 1 card → cả hai folder vào",
              s == 202 and bool(rid39) and s39 == 200
              and "/nonexistent-xyz-123" in (b.get("skipped") or [])
              and os.path.realpath(pd1) in got39
              and os.path.realpath(pd2) in got39,
              f"{s}/{s39} {b}")
        shutil.rmtree(pd1, ignore_errors=True)
        shutil.rmtree(pd2, ignore_errors=True)

        # 40: folder nhạy cảm bị từ chối NGAY, không tạo card (card bấm đại
        # "Đồng ý" vẫn mở ~/.ssh nếu chỉ gate — audit S6)
        home = os.path.expanduser("~")
        for sp in ("/", home, os.path.join(home, ".ssh")):
            if not os.path.isdir(os.path.expanduser(sp)):
                continue
            s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                           {"path": sp, "access": "read"})
            check(f"40. sensitive path {sp!r} → 400, no pending",
                  s == 400 and not b.get("pending"), f"{s} {b}")
            break
        # trong batch cũng phải chặn
        s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                       {"paths": [home], "access": "read"})
        check("40b. batch chứa home → 400, no pending",
              s == 400 and not b.get("pending"), f"{s} {b}")

        # 41: GET /api/check-path — onboarding kiểm folder trước khi thêm
        s, b, _ = http("GET", b3 + "/api/check-path?token=" + TOKEN
                       + "&path=" + urllib.parse.quote(wd))
        s2, b2, _ = http("GET", b3 + "/api/check-path?token=" + TOKEN
                         + "&path=/nonexistent-xyz-123")
        check("41. check-path → isdir true/false",
              s == 200 and b.get("isdir") is True
              and s2 == 200 and b2.get("isdir") is False,
              f"{b} {b2}")

        # 42: open_url javascript:/data: bị từ chối ở /api/connections
        # (nút "Mở trang" chạy script trong origin portal — audit S5);
        # open_url https MỚI → 202 consent gate (audit v6 — test 52)
        s, _, _ = http("POST", b3 + f"/api/connections?token={TOKEN}",
                       {"app": {"id": "evil", "open_url": "javascript:alert(1)"}})
        s2, b42, _ = http("POST", b3 + f"/api/connections?token={TOKEN}",
                          {"app": {"id": "okapp", "open_url": "https://x.com"}})
        check("42. open_url javascript: → 400, https mới → 202 gate",
              s == 400 and s2 == 202 and bool(b42.get("pending")),
              f"{s}/{s2}")

        # 43: /api/setup gọi lại khi config đã có language → 202 card
        # (re-setup đè skill pack = đáng ngờ — audit S5). First-run chạy luôn.
        # Cần workdir RIÊNG — b3 chia wd với test 16 đã setup rồi.
        wd4 = make_workdir()
        cb4 = free_port()
        procs.append(spawn("chat-bridge.py", cb4, wd4))
        b4 = f"http://127.0.0.1:{cb4}"
        ok43 = wait_health(b4 + "/api/health")
        s, b, _ = http("POST", b4 + f"/api/setup?token={TOKEN}",
                       {"language": "vi", "learner_name": "t"})
        s2, b2, _ = http("POST", b4 + f"/api/setup?token={TOKEN}",
                         {"language": "vi", "learner_name": "t"})
        rid43 = b2.get("pending")
        s3, _, _ = http("POST", b4 + f"/api/respond?token={TOKEN}",
                        {"id": rid43, "optionId": "ok"},
                        headers={"Origin": "http://localhost:8080"})
        check("43. setup lần đầu → ok; lần 2 → 202 → respond → 200",
              ok43 and s == 200 and s2 == 202 and bool(rid43) and s3 == 200,
              f"{s}/{s2}/{s3}")
        shutil.rmtree(wd4, ignore_errors=True)

        # 44: serve.py trả CSP sandbox cho /workspace/ + /intro/ — trang
        # không tin chạy ở opaque origin, không đọc được localStorage/DOM
        # portal (audit N1). Không có allow-same-origin (đặt vào là hỏng).
        csp44 = ""
        for line in open(os.path.join(TOOLS, "serve.py"),
                         encoding="utf-8").read().splitlines():
            if "sandbox" in line:
                csp44 += line
        check("44. CSP sandbox workspace/intro (không same-origin)",
              "sandbox allow-scripts" in csp44
              and "allow-same-origin" not in csp44, csp44[:80])

        # 45: bridge-token chỉ gắn vào port bridge — không gắn cho :8080
        # (request tới /workspace/ kèm token → service worker ăn — audit N2)
        bt = open(os.path.join(ROOT, "web", "bridge-token.js"),
                  encoding="utf-8").read()
        check("45. bfetch chỉ gắn token cho 7682/7684",
              "BRIDGE_PORTS" in bt and "7682" in bt and "7684" in bt)

        # ---- audit v6 ----
        # 46: grant trên folder CHỨA folder nhạy cảm (~/Library chứa
        # Keychains/Cookies/profile trình duyệt) — chỉ so một chiều thì
        # deny-list con bị vô hiệu hết
        anc = os.path.expanduser("~/Library")
        if os.path.isdir(anc):
            s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                           {"path": anc})
            check("46. permissions ~/Library (chứa Keychains) → 400",
                  s == 400, f"{s} {str(b)[:60]}")
            la = os.path.join(anc, "LaunchAgents")
            if os.path.isdir(la):   # folder persistence — có thể chưa tồn tại
                s, b, _ = http("POST",
                               b3 + f"/api/permissions?token={TOKEN}",
                               {"path": la, "access": "read-write"})
                check("46b. permissions LaunchAgents → 400", s == 400, str(s))
        else:
            # ~/Library không tồn tại (Linux CI) → check source-level:
            # path_sensitive (giờ nằm ở path_guard.py) phải so ancestor
            src = open(os.path.join(TOOLS, "path_guard.py"),
                       encoding="utf-8").read()
            check("46. path_sensitive so 2 chiều (ancestor)",
                  "s.startswith(rpl + os.sep)" in src)

        # 47: read-write trên folder chứa/trong mã nguồn → 400 (ghi được
        # tools/*.py = code chạy NGOÀI sandbox ở spawn kế); bên trong
        # workspace (writable sẵn) → 202 qua card như thường
        os.makedirs(os.path.join(wd, "tools"), exist_ok=True)
        r47 = True
        for p47, want in ((os.path.dirname(wd), 400), (wd, 400),
                          (os.path.join(wd, "tools"), 400),
                          (os.path.join(wd, "workspace"), 202)):
            s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                           {"path": p47, "access": "read-write"})
            if s != want:
                r47 = False
                print(f"    ✗ RW {p47} → {s} (muốn {want}) {str(b)[:60]}")
        check("47. RW grant trên/trong mã nguồn → 400, workspace → 202", r47)

        # 48: deny-list mở rộng (exec-qua-args) + terminal cũng qua deny
        r48 = True
        for cmd48 in ("git", "awk", "vim"):
            s, b, _ = http("POST", b3 + f"/api/brain?token={TOKEN}",
                           {"cmd": cmd48})
            if s != 400:
                r48 = False
                print(f"    ✗ brain cmd {cmd48} → {s}")
        s, b, _ = http("POST", b3 + f"/api/brain?token={TOKEN}",
                       {"cmd": "somecli", "terminal": "sh"})
        check("48. brain cmd git/awk/vim → 400; terminal=sh → 400",
              r48 and s == 400, str(s))

        # 49: brain.json sửa tay terminal:"sh" → load_brain rơi về an toàn
        bf = os.path.join(wd, "brain.json")
        orig49 = open(bf).read()
        json.dump({"cmd": "__no_such_brain__", "terminal": "sh"},
                  open(bf, "w"))
        s, b, _ = http("GET", b3 + f"/api/brain?token={TOKEN}")
        check("49. terminal sh trong file → load_brain không dùng",
              s == 200 and b.get("current", {}).get("terminal") != "sh",
              str(b.get("current", {})))
        open(bf, "w").write(orig49)

        # 50: profile Seatbelt deny-write vùng mã nguồn kể cả khi
        # permissions.json (sửa tay) grant RW trên folder cha
        spec = importlib.util.spec_from_file_location(
            "gen_sandbox", os.path.join(TOOLS, "gen-sandbox.py"))
        gs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gs)
        permfp50 = os.path.join(wd, "workspace", "permissions.json")
        orig50 = (open(permfp50).read() if os.path.exists(permfp50)
                  else None)
        try:
            json.dump({"folders": [{"path": os.path.dirname(wd),
                                    "access": "read-write"}]},
                      open(permfp50, "w"))
            prof50 = gs.build_profile(wd)
            check("50. profile deny-write tools/ + brain.json dù RW grant cha",
                  f'(deny file-write* (subpath "{os.path.join(wd, "tools")}")' in prof50
                  and f'(deny file-write* (literal "{os.path.join(wd, "brain.json")}")' in prof50)
        finally:
            # audit-7 ph-02: grant RW dirname(wd) = cả TMPDIR mà không
            # restore → checkpoint của test 54 cùng wd quét cả TMPDIR →
            # đỏ deterministic trên máy có TMPDIR lớn.
            if orig50 is None:
                try:
                    os.unlink(permfp50)
                except OSError:
                    pass
            else:
                open(permfp50, "w").write(orig50)
        check("50b. permissions.json restore y như cũ",
              (not os.path.exists(permfp50)) if orig50 is None
              else open(permfp50).read() == orig50)

        # 50c/50d (audit-7 ph-03): grant RW folder >cap → response kèm
        # warn (không chặn grant); grant read → không warn. Cancel card
        # sau mỗi POST để không để lại pending gate.
        bigdir50 = tempfile.mkdtemp(prefix="perm-big-")
        try:
            for i in range(5100):
                open(os.path.join(bigdir50, "f%04d" % i), "w").close()
            s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                           {"paths": [bigdir50], "access": "read-write"})
            check("50c. grant RW folder to → warn trong response",
                  s == 202 and bool(b.get("warn")), f"{s} {b}")
            if b.get("pending"):
                http("POST", b3 + f"/api/respond?token={TOKEN}",
                     {"id": b["pending"], "optionId": "__cancel__"},
                     headers={"Origin": "http://localhost:8080"})
            s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                           {"paths": [bigdir50], "access": "read"})
            check("50d. grant read folder to → không warn",
                  s == 202 and not b.get("warn"), f"{s} {b}")
            if b.get("pending"):
                http("POST", b3 + f"/api/respond?token={TOKEN}",
                     {"id": b["pending"], "optionId": "__cancel__"},
                     headers={"Origin": "http://localhost:8080"})
        finally:
            shutil.rmtree(bigdir50, ignore_errors=True)

        # 51: /api/secrets qua consent gate — POST → 202, file CHƯA ghi;
        # approve đúng Origin → mới ghi (audit v6: agent tự gọi url mới =
        # xoá creds thật theo cơ chế wipe-khi-đổi-url)
        sfp = os.path.join(wd, ".devin", "secrets.local.json")
        s, b, _ = http("POST", b3 + f"/api/secrets?token={TOKEN}",
                       {"app": "wordpress",
                        "fields": {"url": "https://site.test", "pw": "x"}})
        rid51 = b.get("pending")
        # file đã tồn tại từ test 15e/15f (cùng wd) → "chưa ghi" kiểm bằng
        # giá trị: url mới chưa được vào file trước khi approve
        creds_pre = {}
        try:
            creds_pre = json.load(open(sfp))
        except OSError:
            pass
        s51, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                         {"id": rid51, "optionId": "ok"},
                         headers={"Origin": "http://localhost:8080"})
        creds51 = json.load(open(sfp))
        check("51. secrets → 202 (chưa ghi) → approve → ghi",
              s == 202 and bool(rid51) and s51 == 200
              and creds_pre.get("wordpress", {}).get("url")
              != "https://site.test"
              and creds51.get("wordpress", {}).get("url")
              == "https://site.test",
              f"{s}/{s51} {b}")

        # 51b: đổi url trên creds đã có → sau approve chỉ còn field mới
        s, b, _ = http("POST", b3 + f"/api/secrets?token={TOKEN}",
                       {"app": "wordpress",
                        "fields": {"url": "https://khac.test"}})
        rid51b = b.get("pending")
        s51b, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                          {"id": rid51b, "optionId": "ok"},
                          headers={"Origin": "http://localhost:8080"})
        creds51b = json.load(open(sfp))
        check("51b. secrets đổi url → wipe sau approve",
              s == 202 and s51b == 200
              and creds51b.get("wordpress") == {"url": "https://khac.test"},
              f"{s}/{s51b} {creds51b.get('wordpress')}")

        # 51c: secrets thiếu fields → 400 ngay, không tạo card
        s, b, _ = http("POST", b3 + f"/api/secrets?token={TOKEN}",
                       {"app": "wordpress"})
        check("51c. secrets thiếu fields → 400", s == 400, str(s))

        # 52: /api/connections — upsert status thường → 200 thẳng; đặt/đổi
        # open_url → 202 card (audit v6: nút "Mở trang" quen-thuộc trỏ
        # site lạ = phishing — học viên phải thấy đích trước khi tin)
        connfp = os.path.join(wd, "workspace", "connections.json")
        s52a, _, _ = http("POST", b3 + f"/api/connections?token={TOKEN}",
                          {"app": {"id": "t52", "name": "T52",
                                   "status": "ok"}})
        s52b, b52, _ = http("POST", b3 + f"/api/connections?token={TOKEN}",
                            {"app": {"id": "t52", "name": "T52",
                                     "status": "ok",
                                     "open_url": "https://ok.test"}})
        rid52 = b52.get("pending")
        s52c, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                          {"id": rid52, "optionId": "ok"},
                          headers={"Origin": "http://localhost:8080"})
        apps52 = {a.get("id"): a for a in
                  json.load(open(connfp)).get("apps", [])}
        # upsert lại CÙNG open_url → không card (portal cập nhật thường)
        s52d, _, _ = http("POST", b3 + f"/api/connections?token={TOKEN}",
                          {"app": {"id": "t52", "name": "T52",
                                   "status": "ok2",
                                   "open_url": "https://ok.test"}})
        apps52b = {a.get("id"): a for a in
                   json.load(open(connfp)).get("apps", [])}
        check("52. connections: status→200; open_url mới→202→apply; giữ→200",
              s52a == 200 and s52b == 202 and bool(rid52) and s52c == 200
              and apps52.get("t52", {}).get("open_url") == "https://ok.test"
              and s52d == 200
              and apps52b.get("t52", {}).get("status") == "ok2",
              f"{s52a}/{s52b}/{s52c}/{s52d}")

        # 53: /api/remove-connection → 202 card; approve → app biến mất
        s, b, _ = http("POST", b3 + f"/api/remove-connection?token={TOKEN}",
                       {"id": "t52"})
        rid53 = b.get("pending")
        s53, _, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                         {"id": rid53, "optionId": "ok"},
                         headers={"Origin": "http://localhost:8080"})
        gone53 = all(a.get("id") != "t52"
                     for a in json.load(open(connfp)).get("apps", []))
        check("53. remove-connection → 202 → approve → gỡ",
              s == 202 and bool(rid53) and s53 == 200 and gone53,
              f"{s}/{s53}")

        # 54: watchdog lượt treo — não trả handshake rồi im với prompt.
        # Không watchdog thì prompt_lock kẹt 409 vĩnh viễn. Shebang chỉ
        # chạy trên POSIX; Windows skip (CI test job là ubuntu).
        if os.name != "nt":
            fbdir = os.path.join(wd, "fakebin")
            os.makedirs(fbdir, exist_ok=True)
            fake = os.path.join(fbdir, "fake-brain")
            with open(fake, "w") as f:
                f.write("#!/usr/bin/env python3\n"
                        "import sys, json, time\n"
                        "for line in sys.stdin:\n"
                        "    m = json.loads(line)\n"
                        "    r = {'jsonrpc': '2.0', 'id': m.get('id')}\n"
                        "    if m.get('method') == 'initialize':\n"
                        "        r['result'] = {}; print(json.dumps(r), flush=True)\n"
                        "    elif m.get('method') == 'session/new':\n"
                        "        r['result'] = {'sessionId': 's1'}; print(json.dumps(r), flush=True)\n"
                        "    elif m.get('method'):\n"
                        "        time.sleep(3600)\n")
            os.chmod(fake, 0o755)
            json.dump({"id": "fake", "cmd": "fake-brain", "args": []},
                      open(os.path.join(wd, "brain.json"), "w"))
            env = dict(os.environ,
                       PATH=fbdir + os.pathsep + os.environ["PATH"],
                       TROLY_TURN_TIMEOUT="2",
                       # test đang nhắm watchdog, không nhắm Seatbelt —
                       # tắt để kết quả không phụ thuộc macOS sandbox
                       TROLY_NO_SANDBOX="1")
            cb4 = free_port()
            p4 = subprocess.Popen([sys.executable,
                                   os.path.join(TOOLS, "chat-bridge.py"),
                                   str(cb4), wd], env=env,
                                  stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
            procs.append(p4)
            b4 = f"http://127.0.0.1:{cb4}"
            check("54. bridge fake-brain lên", wait_health(b4 + "/api/health"))
            ready = False
            for _ in range(50):
                s, b, _ = http("GET", b4 + f"/api/poll?since=0", token=TOKEN)
                if any(e.get("t") == "ready"
                       for e in (b or {}).get("events", [])):
                    ready = True
                    break
                time.sleep(0.2)
            check("54a. session sẵn sàng", ready)
            s, b, _ = http("POST", b4 + "/api/prompt", {"text": "hi"}, token=TOKEN)
            check("54b. prompt đầu ok", s == 200 and b.get("ok"), str(s))
            s, _, _ = http("POST", b4 + "/api/prompt", {"text": "nữa"}, token=TOKEN)
            check("54c. prompt thứ 2 → 409 khi busy", s == 409, str(s))
            time.sleep(3.5)      # TROLY_TURN_TIMEOUT=2 → watchdog đã chạy
            s, _, _ = http("POST", b4 + "/api/prompt", {"text": "nữa"}, token=TOKEN)
            check("54d. sau timeout → 503 self-heal (không kẹt 409)",
                  s == 503, str(s))
            s, b, _ = http("GET", b4 + f"/api/poll?since=0", token=TOKEN)
            msgs = [e.get("msg", "") for e in (b or {}).get("events", [])
                    if e.get("t") == "err"]
            check("54e. err báo 'kẹt' cho học viên",
                  any("kẹt" in m for m in msgs), str(msgs))

        # 55: delete-lesson → bài vào workspace/.trash/ chứ không mất hẳn
        # (bấm nhầm Đồng ý vẫn khôi phục được), manifest bỏ entry.
        # Dùng b3: base/b2 bị test restart giết sớm; b3 sống tới cuối, cùng wd.
        les = os.path.join(wd, "workspace", "tool-99-rac")
        os.makedirs(les, exist_ok=True)
        open(os.path.join(les, "lesson.md"), "w").write("# bài test")
        mfp = os.path.join(wd, "workspace", "manifest.json")
        m55 = json.load(open(mfp))
        m55.setdefault("lessons", []).append({"folder": "tool-99-rac",
                                              "title": "t"})
        json.dump(m55, open(mfp, "w"))
        s, b, _ = http("POST", b3 + f"/api/delete-lesson?token={TOKEN}",
                       {"folder": "tool-99-rac"},
                       headers={"Origin": "http://localhost:8080"})
        rid55 = b.get("pending")
        s55, b55, _ = http("POST", b3 + f"/api/respond?token={TOKEN}",
                           {"id": rid55, "optionId": "ok"},
                           headers={"Origin": "http://localhost:8080"})
        trash_dir = os.path.join(wd, "workspace", ".trash")
        trashed = [d for d in os.listdir(trash_dir)
                   if d.startswith("tool-99-rac-")] \
            if os.path.isdir(trash_dir) else []
        m55b = json.load(open(mfp))
        check("55. delete-lesson → .trash, khôi phục được",
              s == 202 and s55 == 200
              and not os.path.exists(les)
              and len(trashed) == 1
              and os.path.exists(os.path.join(trash_dir, trashed[0],
                                              "lesson.md"))
              and all(b.get("folder") != "tool-99-rac"
                      for b in m55b.get("lessons", [])),
              f"{s}/{s55}/{trashed}/{str(b)[:60]}/{str(b55)[:60]}")

        # ================= audit-3 (CAO-1/CAO-2/M1/M3/M5) =================
        # Unit-test internal function qua importlib — file gạch ngang load
        # được bằng spec_from_file_location, không cần spawn bridge.
        # chdir(wd) trước khi exec: module-level code (load_token, makedirs
        # .logs) resolve CWD="." — phải rơi vào dir test, không đụng repo.
        _save_cwd = os.getcwd()
        os.chdir(wd)
        spec = importlib.util.spec_from_file_location(
            "chat_bridge_mod", os.path.join(TOOLS, "chat-bridge.py"))
        cbm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cbm)
        os.chdir(_save_cwd)

        # M1: _pick_allow ưu tiên allow_once, KHÔNG nhầm reject_once
        check("56. _pick_allow ưu tiên allow_once",
              cbm._pick_allow([{"optionId": "a", "kind": "allow_always"},
                               {"optionId": "b", "kind": "allow_once"}]) == "b")
        check("56b. _pick_allow không pick nhầm reject_once",
              cbm._pick_allow([{"optionId": "r", "kind": "reject_once"},
                               {"optionId": "a", "kind": "allow_always"}]) == "a")
        check("56c. _pick_allow không có allow → opts[0] (y cũ)",
              cbm._pick_allow([{"optionId": "r1", "kind": "reject"},
                               {"optionId": "r2", "kind": "reject"}]) == "r1")
        # audit-7 ph-01: fallback=False (typed-yes, __task_grant__) —
        # chỉ nhận allow* thật, vẫn ưu tiên once.
        check("56f. _pick_allow fallback=False vẫn ưu tiên once",
              cbm._pick_allow([{"optionId": "a", "kind": "allow_always"},
                               {"optionId": "b", "kind": "allow_once"}],
                              fallback=False) == "b")
        check("56g. _pick_allow fallback=False không allow → None",
              cbm._pick_allow([{"optionId": "r", "kind": "reject_once"},
                               {"optionId": "r2", "kind": "reject_always"}],
                              fallback=False) is None)

        # M3: deny regex bắt interpreter hậu tố version + binary còn sót
        for _c in ("python3.12", "ipython", "pypy", "ksh", "csh", "brew",
                   "gh", "rscript", "luajit", "perl5.40", "pip3.11",
                   "go", "java", "jshell", "dotnet", "julia", "gjs"):
            check(f"56d. deny {_c}", cbm._brain_cmd_denied(_c))
        for _c in ("mycli", "br3w", "restic", "troli", "shelper"):
            check(f"56e. không deny {_c}", not cbm._brain_cmd_denied(_c))

        # M4: NATIVE_MAX — đạt trần dialog native thì gate_local trả None
        # (caller trả 409), KHÔNG spawn thêm. Stub _native_confirm kẻo
        # implementation hỏng làm văng dialog thật lên màn hình máy test.
        _orig_nc = cbm._native_confirm
        cbm._native_confirm = lambda rid: None
        cbm.NATIVE_GATE = True
        cbm.local_pending.clear(); cbm.perm_pending.clear()
        cbm.local_pending["n1"] = {"native": True, "proc": None}
        cbm.perm_pending["n2"] = {"native": True, "proc": None}
        check("57. NATIVE_MAX đếm qua cả 2 dict → gate_local None",
              cbm.gate_local("t", lambda: None) is None)
        cbm.perm_pending.clear()
        check("57b. dưới trần → tạo card bình thường",
              cbm.gate_local("t", lambda: None) is not None)
        cbm.local_pending.clear(); cbm.perm_pending.clear()
        cbm._native_confirm = _orig_nc
        cbm.NATIVE_GATE = False

        # CAO-2: _grant_ok trong gen-sandbox (enforcement point)
        spec2 = importlib.util.spec_from_file_location(
            "gen_sandbox_mod", os.path.join(TOOLS, "gen-sandbox.py"))
        gsm = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(gsm)
        la = os.path.join(wd, "workspace", "la")
        os.symlink(os.path.expanduser("~/Library/LaunchAgents"), la)
        check("58. _grant_ok symlink→LaunchAgents → False",
              not gsm._grant_ok(la, "read-write", wd))
        doc = os.path.join(wd, "workspace", "doc-link")
        os.symlink(os.path.expanduser("~/Documents"), doc)
        check("58b. _grant_ok symlink→non-sensitive → False (divergence)",
              not gsm._grant_ok(doc, "read", wd))
        rdir = os.path.join(wd, "workspace", "real-dir")
        os.makedirs(rdir, exist_ok=True)
        check("58c. _grant_ok dir thật trong vùng writable → True",
              gsm._grant_ok(rdir, "read-write", wd))
        check("58d. _grant_ok sensitive trực tiếp → False",
              not gsm._grant_ok(os.path.expanduser("~/.ssh"), "read", wd))

        # CAO-2 end-to-end ở profile: permissions.json chứa grant đã swap
        # symlink → build_profile KHÔNG emit allow cho đích (deny line
        # của enumeration vẫn có là bình thường — chỉ check dòng allow)
        perm_fp = os.path.join(wd, "workspace", "permissions.json")
        json.dump({"folders": [{"path": la, "access": "read-write"}]},
                  open(perm_fp, "w"))
        prof = gsm.build_profile(wd)
        bad = [l for l in prof.splitlines()
               if "LaunchAgents" in l and "(allow" in l]
        check("58e. profile không allow đích symlink (kể cả file sửa tay)",
              not bad, str(bad[:1]))
        json.dump({"folders": []}, open(perm_fp, "w"))

        # M5 HTTP: preset /api/brain giờ qua card — 202 pending chứ KHÔNG
        # đổi thẳng; brain.json giữ nguyên sau khi cancel card
        s, b, _ = http("GET", b3 + "/api/brain", token=TOKEN)
        inst = next((p["id"] for p in (b or {}).get("presets", [])
                     if p.get("installed")), None)
        brain_fp = os.path.join(wd, "brain.json")
        before = open(brain_fp).read() if os.path.exists(brain_fp) else ""
        if inst:
            s, b, _ = http("POST", b3 + f"/api/brain?token={TOKEN}",
                           {"id": inst})
            check("59. /api/brain preset → 202 card (không đổi thẳng)",
                  s == 202 and bool(b.get("pending")), f"{s} {str(b)[:60]}")
            http("POST", b3 + f"/api/respond?token={TOKEN}",
                 {"id": b.get("pending"), "optionId": "__cancel__"},
                 headers={"Origin": "http://localhost:8080"})
            after = open(brain_fp).read() if os.path.exists(brain_fp) else ""
            check("59b. brain.json không đổi sau cancel", before == after)
        else:
            check("59. /api/brain preset → 202 card (bỏ qua — không preset nào cài)", True)

        # M3 HTTP: interpreter version bị deny TRƯỚC gate (400, không card)
        s, b, _ = http("POST", b3 + f"/api/brain?token={TOKEN}",
                       {"cmd": "python3.12"})
        check("60. brain python3.12 → 400 không tạo card",
              s == 400 and not b.get("pending"), f"{s} {str(b)[:60]}")
        s, b, _ = http("POST", b3 + f"/api/brain?token={TOKEN}",
                       {"cmd": "brew"})
        check("60b. brain brew → 400", s == 400, str(s))

        # CAO-2 lớp apply: request grant hợp lệ → xoá dir TRƯỚC khi bấm
        # → _apply từ chối, không ghi grant vào permissions.json
        dgone = os.path.join(wd, "workspace", "gone-soon")
        os.makedirs(dgone, exist_ok=True)
        s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                       {"paths": [dgone], "access": "read"})
        rid61 = b.get("pending")
        os.rmdir(dgone)
        sa61 = _approve(b3, rid61)
        perm = json.load(open(perm_fp))
        check("61. _apply re-validate: folder mất → không ghi grant",
              s == 202 and sa61 == 200
              and not any(f.get("path") == dgone
                          for f in perm.get("folders", [])),
              f"{s}/{sa61} {str(perm)[:80]}")

        # CAO-2 lớp apply (symlink): swap sang folder nhạy cảm trước khi
        # bấm → _apply từ chối y vậy
        dsw = os.path.join(wd, "workspace", "swap-me")
        os.makedirs(dsw, exist_ok=True)
        s, b, _ = http("POST", b3 + f"/api/permissions?token={TOKEN}",
                       {"paths": [dsw], "access": "read"})
        rid62 = b.get("pending")
        os.rmdir(dsw)
        os.symlink(os.path.expanduser("~/.ssh"), dsw)
        sa62 = _approve(b3, rid62)
        perm = json.load(open(perm_fp))
        check("62. _apply: swap symlink→.ssh trước approve → từ chối",
              s == 202 and sa62 == 200
              and not any(f.get("path") == dsw
                          for f in perm.get("folders", [])),
              f"{s}/{sa62}")
        try:
            os.unlink(dsw)
        except OSError:
            pass

        # Regression audit-lại #1: POST path lạ phải trả 404 JSON, không
        # để getattr(None) nổ TypeError giết handler thread (route-table
        # refactor từng vỡ chỗ này — connection đứt không response).
        s, b, _ = http("POST", b3 + f"/api/khong-co-endpoint?token={TOKEN}",
                       {"x": 1})
        check("63. POST endpoint lạ → 404 JSON (không crash thread)",
              s == 404 and b.get("err"), f"{s} {str(b)[:60]}")

        # Regression audit-lại #2: entry Windows "~\AppData\…" trên POSIX
        # không được lọt vào _SENSITIVE_DIRS — realpath resolve nó thành
        # <cwd>/~\appdata\… → ancestor của cwd thành sensitive (grant
        # Desktop bị từ chối oan). Bộ lọc isabs trong path_guard chặn.
        spec3 = importlib.util.spec_from_file_location(
            "path_guard_mod", os.path.join(TOOLS, "path_guard.py"))
        pgm = importlib.util.module_from_spec(spec3)
        spec3.loader.exec_module(pgm)
        if os.sep == "/":
            check("64. POSIX: không entry Windows nào lọt vào list",
                  not any("\\" in e for e in pgm._SENSITIVE_DIRS_L))
        check("64b. ancestor cwd bình thường KHÔNG sensitive",
              not pgm.path_sensitive(os.path.dirname(wd)))
        check("64c. sensitive thật vẫn bị chặn",
              pgm.path_sensitive(os.path.expanduser("~/.ssh")))

        # Regression audit-lại #3: recipes schema là {command, meaning} —
        # cap M2 từng ghi sai field "label" → portal render c.meaning ra
        # "undefined" (mất dữ liệu lặng lẽ). _clean_recipes phải giữ
        # đúng 2 field + kẹp độ dài + bỏ non-dict.
        check("65. _clean_recipes giữ schema command+meaning",
              cbm._clean_recipes([{"command": "/nen-anh",
                                   "meaning": "Nén ảnh"},
                                  {"command": "x"},
                                  "rac", {"command": None,
                                          "meaning": None}]) ==
              [{"command": "/nen-anh", "meaning": "Nén ảnh"},
               {"command": "x", "meaning": ""},
               {"command": "", "meaning": ""}])
        s, b, _ = http("POST", b3 + f"/api/bot?token={TOKEN}",
                       {"action": "create", "name": "Bot Test 65",
                        "recipes": [{"command": "/c1",
                                     "meaning": "nghĩa một"}]})
        bots65 = json.load(open(os.path.join(wd, "workspace",
                                             "bots.json")))
        r65 = next((x.get("recipes") or [{}])[0]
                   for x in bots65.get("bots", [])
                   if x.get("name") == "Bot Test 65")
        check("65b. bot create qua HTTP giữ meaning trong bots.json",
              r65.get("command") == "/c1"
              and r65.get("meaning") == "nghĩa một", str(r65))
    finally:
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        shutil.rmtree(wd, ignore_errors=True)
        if wd2:
            shutil.rmtree(wd2, ignore_errors=True)

    print(f"\n{'PASS' if not fails else 'FAIL'} — "
          f"{len(passed)} xanh, {len(fails)} đỏ")
    if fails:
        print("  đỏ:", ", ".join(fails))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
