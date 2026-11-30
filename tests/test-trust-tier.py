#!/usr/bin/env python3
"""test-trust-tier.py — GATE của consent-learns ph-04: trust-tier pack
(caller-scoped authority — org > agent > user).

1. apply-pack --file vào root tạm:
   - trust thiếu → default org-append (missing ≠ corrupt)
   - trust.tier lạ / managed_only không bool → reject cả pack
   - tier user/agent mang bề mặt org (rules/brain/…) → reject
   - managed_only: skill origin 'user' + không rõ nguồn → cách ly
     skills-off; base/pack-org giữ; pack sau tắt flag → trả về
   - rules_prepend_md compose TRƯỚC rules_local_md trong rules.local.md
   - origin ghi "pack:<org>" cho skill do pack cài
   - pack corrupt → config cũ giữ nguyên, báo lỗi, không bump version
2. Live: bridge _g_skills trả skill disabled + reason khi managed.
3. Static: ps1 parity (managed-mode + skills-off + origin).

Chạy: python3 tests/test-trust-tier.py"""
import json, os, socket, subprocess, sys, tempfile, time
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
fails = []

def check(ok, msg):
    print(("  ok — " if ok else "FAIL — ") + msg)
    if not ok:
        fails.append(msg)

def mkroot():
    tmp = tempfile.mkdtemp(prefix="tt-")
    os.makedirs(os.path.join(tmp, ".devin"))
    os.makedirs(os.path.join(tmp, "workspace"))
    os.makedirs(os.path.join(tmp, ".devin", "skills"))
    json.dump({"org": "test-org"},
              open(os.path.join(tmp, ".devin", "fleet.json"), "w"))
    return tmp

def run_pack(tmp, pack):
    fp = os.path.join(tmp, "pack.json")
    json.dump(pack, open(fp, "w"))
    r = subprocess.run([sys.executable,
                        os.path.join(TOOLS, "apply-pack.py"),
                        tmp, "--file", fp],
                       capture_output=True, text=True, timeout=60)
    return (r.stdout or "") + (r.stderr or "")

SKILL_MD = "---\nname: %s\ndescription: test skill %s\n---\n# %s\n"

BASE = {"pack_version": 1, "org": "test-org"}

print("== apply-pack --file ==")

# 1) thiếu trust → default org-append
tmp = mkroot()
out = run_pack(tmp, {**BASE, "skills": {"org-skill":
              {"SKILL.md": SKILL_MD % ("org-skill", "o", "org-skill")}}})
check("đã áp" in out, f"pack thiếu trust vẫn áp ({out.strip()})")
tr = json.load(open(os.path.join(tmp, ".devin", "pack-trust.json")))
check(tr["tier"] == "org-append" and tr["managed_only"] is False,
      f"default tier=org-append ({tr})")
og = json.load(open(os.path.join(tmp, ".devin", "skill-origins.json")))
check(og.get("org-skill", {}).get("origin") == "pack:test-org",
      f"origin pack:test-org ({og})")

# 2) trust.tier lạ → reject, không ghi gì
tmp = mkroot()
out = run_pack(tmp, {**BASE, "trust": {"tier": "god"},
                     "skills": {"x": {"SKILL.md": "x"}}})
check("không hợp lệ" in out, f"tier lạ → reject ({out.strip()})")
check(not os.path.exists(os.path.join(tmp, ".devin", "skills", "x")),
      "tier lạ → skill không ghi")
check(not os.path.exists(os.path.join(tmp, ".devin", "pack-trust.json")),
      "tier lạ → không ghi trust state")

# 3) managed_only không bool → reject
tmp = mkroot()
out = run_pack(tmp, {**BASE, "trust": {"tier": "org-append",
                                       "managed_only": "yes"}})
check("không hợp lệ" in out, f"managed_only sai kiểu → reject")

# 4) tier user mang rules → reject (vượt quyền caller)
tmp = mkroot()
out = run_pack(tmp, {**BASE, "trust": {"tier": "user"},
                     "rules": [{"id": "r1", "glob": "*", "action": "ask",
                                "why": "x"}],
                     "skills": {"us": {"SKILL.md": SKILL_MD %
                                       ("us", "u", "us")}}})
check("không hợp lệ" in out and "bề mặt org" in out,
      f"tier user + rules → reject ({out.strip()})")
check(not os.path.exists(os.path.join(tmp, ".devin", "rules")),
      "tier user → không ghi rules")

# 4b) tier user chỉ skills → áp được (origin=user)
tmp = mkroot()
out = run_pack(tmp, {**BASE, "trust": {"tier": "user"},
                     "skills": {"us": {"SKILL.md": SKILL_MD %
                                       ("us", "u", "us")}}})
check("đã áp" in out, "tier user chỉ-skill → áp")
og = json.load(open(os.path.join(tmp, ".devin", "skill-origins.json")))
check(og.get("us", {}).get("origin") == "user", f"origin user ({og})")

# 4c) non-org tier khai managed_only → reject
tmp = mkroot()
out = run_pack(tmp, {**BASE, "trust": {"tier": "user",
                                       "managed_only": True},
                     "skills": {"us": {"SKILL.md": SKILL_MD %
                                       ("us", "u", "us")}}})
check("không hợp lệ" in out, "tier user + managed_only → reject")

# 5) managed_only — quarantine user, giữ base/pack-org
tmp = mkroot()
sroot = os.path.join(tmp, ".devin", "skills")
# base skill — giả lập repo-shipped qua skill-packs
os.makedirs(os.path.join(tmp, ".devin", "skill-packs", "vi", "base-sk"))
open(os.path.join(tmp, ".devin", "skill-packs", "vi", "base-sk",
                  "SKILL.md"), "w").write("x")
os.makedirs(os.path.join(sroot, "base-sk"))
open(os.path.join(sroot, "base-sk", "SKILL.md"), "w").write("x")
# skill org trước đó (origin pack)
os.makedirs(os.path.join(sroot, "org-sk"))
open(os.path.join(sroot, "org-sk", "SKILL.md"), "w").write("x")
json.dump({"org-sk": {"origin": "pack:test-org", "ts": 1}},
          open(os.path.join(tmp, ".devin", "skill-origins.json"), "w"))
# user skill — không origin → fallback user
os.makedirs(os.path.join(sroot, "user-sk"))
open(os.path.join(sroot, "user-sk", "SKILL.md"), "w").write("x")
out = run_pack(tmp, {**BASE,
                     "trust": {"tier": "org-prepend",
                               "managed_only": True}})
check("đã áp" in out, f"managed pack áp ({out.strip()})")
check(not os.path.exists(os.path.join(sroot, "user-sk"))
      and os.path.isdir(os.path.join(tmp, ".devin", "skills-off",
                                     "user-sk")),
      "user-skill → cách ly skills-off")
check(os.path.isdir(os.path.join(sroot, "base-sk")),
      "base skill giữ (skill-packs membership)")
check(os.path.isdir(os.path.join(sroot, "org-sk")),
      "pack-org skill giữ (origin map)")
mm = json.load(open(os.path.join(tmp, ".devin", "managed-mode.json")))
check(mm.get("managed_only") is True, "managed-mode.json ghi true")

# 5b) pack sau tắt managed_only → trả skill về
out = run_pack(tmp, {**BASE, "pack_version": 2,
                     "trust": {"tier": "org-append",
                               "managed_only": False}})
check(os.path.isdir(os.path.join(sroot, "user-sk"))
      and not os.path.isdir(os.path.join(tmp, ".devin", "skills-off",
                                         "user-sk")),
      "tắt managed → skill trả về")
mm = json.load(open(os.path.join(tmp, ".devin", "managed-mode.json")))
check(mm.get("managed_only") is False, "managed-mode.json ghi false")

# 6) prepend compose trước append
tmp = mkroot()
run_pack(tmp, {**BASE, "rules_prepend_md": "LUẬT TRÊN",
               "rules_local_md": "luật dưới"})
body = open(os.path.join(tmp, ".devin", "rules.local.md"),
            encoding="utf-8").read()
check(body.index("LUẬT TRÊN") < body.index("luật dưới"),
      f"prepend trước append ({body!r})")

# 7) fail-closed — pack skill giữa chừng hỏng (skill dir trước giữ)
tmp = mkroot()
os.makedirs(os.path.join(sroot := os.path.join(tmp, ".devin", "skills"),
                         "keep"), exist_ok=True)
open(os.path.join(sroot, "keep", "SKILL.md"), "w").write("giữ")
out = run_pack(tmp, {"pack_version": "x", "org": "test-org"})
check("không hợp lệ" in out, "pack_version sai → reject sớm")
check(open(os.path.join(sroot, "keep", "SKILL.md")).read() == "giữ",
      "skill cũ giữ nguyên khi pack lỗi")

# ---------- live: _g_skills disabled ----------
print("== live: /api/skills disabled ==")
tmp = mkroot()
os.makedirs(os.path.join(tmp, ".devin", "skills-off", "bi-tat"))
open(os.path.join(tmp, ".devin", "skills-off", "bi-tat", "SKILL.md"),
     "w").write("---\nname: bi-tat\ndescription: skill bị tắt\n---\n")
json.dump({"managed_only": True, "org": "test-org", "ts": 1},
          open(os.path.join(tmp, ".devin", "managed-mode.json"), "w"))
os.makedirs(os.path.join(tmp, ".devin", "skills", "dang-chay"))
open(os.path.join(tmp, ".devin", "skills", "dang-chay", "SKILL.md"),
     "w").write("---\nname: dang-chay\ndescription: đang chạy\n---\n")
open(os.path.join(tmp, ".devin", "bridge.token"), "w").write("tok456")
json.dump({"id": "none", "cmd": "__no_such_brain__", "args": []},
          open(os.path.join(tmp, "brain.json"), "w"))
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
s.close()
env = dict(os.environ); env["TROLY_NO_NATIVE_GATE"] = "1"
proc = subprocess.Popen([sys.executable,
                         os.path.join(TOOLS, "chat-bridge.py"),
                         str(PORT), tmp],
                        cwd=tmp, env=env, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
try:
    got = None
    for _ in range(50):
        try:
            r = urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/api/skills?token=tok456",
                timeout=3)
            got = json.loads(r.read().decode())
            break
        except Exception:
            time.sleep(0.2)
    check(got is not None, "bridge lên")
    if got:
        by = {x["name"]: x for x in got.get("skills", [])}
        check(by.get("dang-chay", {}).get("origin") == "user",
              f"origin user cho skill không rõ ({by})")
        d = by.get("bi-tat", {})
        check(d.get("disabled") is True and "quản lý" in
              str(d.get("reason")), f"disabled + reason ({d})")
finally:
    proc.terminate()

# ---------- static: ps1 parity ----------
ps = open(os.path.join(TOOLS, "chat-bridge.ps1"), encoding="utf-8").read()
check("skills-off" in ps and "managed-mode.json" in ps
      and "skill-origins.json" in ps,
      "ps1 đọc managed-mode + origins + skills-off")
check("disabled" in ps and "reason" in ps, "ps1 trả disabled+reason")
check("$og = \"base\"" in ps, "ps1 resolve origin base qua skill-packs")

# UI slash render disabled
html = open(os.path.join(ROOT, "web", "chat.html"),
            encoding="utf-8").read()
check("s.disabled" in html and "s.reason" in html,
      "slash-menu render disabled + reason")

# tao-cong-cu ghi origin agent (cả pack vi)
for fp in (".devin/skills/tao-cong-cu/SKILL.md",
           ".devin/skill-packs/vi/tao-cong-cu/SKILL.md"):
    sk = open(os.path.join(ROOT, fp), encoding="utf-8").read()
    check('"origin": "agent"' in sk and "skill-origins.json" in sk,
          f"{fp} ghi origin agent")

print("\n" + ("FAIL " + str(len(fails)) if fails
              else "PASS — trust-tier"))
sys.exit(1 if fails else 0)
