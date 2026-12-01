#!/usr/bin/env python3
"""doctor.py — chẩn đoán onboarding một màn hình.

Học viên cài xong không biết extension sống hay chết, bridge nghe không,
phiên đúng của họ không — và không ai gỡ lỗi từ xa được. File này in một
checklist đọc được: mỗi [X] kèm một dòng "làm gì để sửa" bằng chữ thường.

Chạy:
    python3 tools/doctor.py [root]            # checklist đầy đủ
    python3 tools/doctor.py --fails-only      # chỉ in mục hỏng (start.sh dùng)
    python3 tools/doctor.py --json            # JSON cho GET /api/doctor
    python3 tools/doctor.py --lang en         # nhãn tiếng Anh

Exit code 1 khi có mục [X]. Chỉ dùng Python chuẩn — máy chưa kịp cài
gì cũng chạy được (đó là lúc cần doctor nhất).
"""
import json, os, shutil, subprocess, sys
import urllib.request, urllib.error

# argv chỉ parse trong main() — file này cũng được chat-bridge import
# in-process (GET /api/doctor), argv lúc đó là của bridge không phải
# của doctor → đọc module-level sẽ tính sai ROOT.
DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STR = {
    "vi": {
        "portal_ok": "Trang khoá học đang mở (localhost:8080)",
        "portal_fix": "chạy lại file start — nếu vẫn lỗi, xem .logs/portal.log",
        "bridge_ok": "Chat bridge đang nghe (localhost:7682)",
        "bridge_fix": "chạy lại file start — nếu vẫn lỗi, xem .logs/chat-bridge.log",
        "extbridge_ok": "Cầu nối extension đang nghe (localhost:7684)",
        "extbridge_fix": "chạy lại file start — nếu vẫn lỗi, xem .logs/ext-bridge.log",
        "ext_ok": "Extension Trợ Lý AI đã nối vào trình duyệt",
        "ext_fix": "mở Chrome/Edge → bật tiện ích Trợ Lý AI → dán mã kết nối nếu nó hỏi",
        "session_ok": "Phiên extension đúng và đang phản hồi",
        "session_fix": "extension nối nhưng không trả lời — vào chrome://extensions bấm Tải lại",
        "stale_fix": "extension bản cũ — gỡ rồi Load unpacked bản mới trong chrome://extensions",
        "venv_ok": "Môi trường Python riêng (.venv) + gói cần thiết đủ",
        "venv_fix": "chạy: python3 tools/ensure-deps.py",
        "perm_ok": "File phân quyền (permissions.json) đọc được",
        "perm_fix": "file workspace/permissions.json lỗi {detail} — nhờ trợ lý sửa lại",
        "brain_ok": "Não '{cmd}' đã cài sẵn trên máy",
        "brain_fix": "chưa có chương trình '{cmd}' — mở Cài đặt → Bộ não để đổi, hoặc cài theo hướng dẫn",
        "brain_json_fix": "brain.json lỗi {detail} — xoá nội dung lỗi hoặc đổi não trong Cài đặt",
        "chain_ok": "Nhật ký duyệt (consents.jsonl) nguyên vẹn",
        "chain_fix": "nhật ký duyệt có dấu hiệu bị sửa {detail} — kiểm tra ai đã đụng file .logs/consents.jsonl",
        "chain_trunc": "(đuôi file bị cắt)",
    },
    "en": {
        "portal_ok": "Course portal is up (localhost:8080)",
        "portal_fix": "re-run the start file — if it still fails, see .logs/portal.log",
        "bridge_ok": "Chat bridge is listening (localhost:7682)",
        "bridge_fix": "re-run the start file — if it still fails, see .logs/chat-bridge.log",
        "extbridge_ok": "Extension bridge is listening (localhost:7684)",
        "extbridge_fix": "re-run the start file — if it still fails, see .logs/ext-bridge.log",
        "ext_ok": "Trợ Lý AI extension is connected to the browser",
        "ext_fix": "open Chrome/Edge → enable the Trợ Lý AI extension → paste the connection code if asked",
        "session_ok": "Extension session is healthy and responding",
        "session_fix": "extension connected but not responding — press Reload at chrome://extensions",
        "stale_fix": "extension is outdated — remove and Load unpacked the new version at chrome://extensions",
        "venv_ok": "Private Python env (.venv) + required packages present",
        "venv_fix": "run: python3 tools/ensure-deps.py",
        "perm_ok": "Permission file (permissions.json) parses",
        "perm_fix": "workspace/permissions.json broken {detail} — ask the assistant to repair it",
        "brain_ok": "Brain '{cmd}' is installed on this machine",
        "brain_fix": "'{cmd}' program missing — open Settings → Assistant brain to switch, or install per guide",
        "brain_json_fix": "brain.json broken {detail} — remove the bad content or switch brain in Settings",
        "chain_ok": "Consent ledger (consents.jsonl) is intact",
        "chain_fix": "consent ledger shows tampering {detail} — check who touched .logs/consents.jsonl",
        "chain_trunc": "(file tail was cut)",
    },
}


def _t(lang):
    return STR[lang] if lang in STR else STR["vi"]


def _get(url, token=None, timeout=2.0, body=None):
    """GET/POST nhỏ — trả (status, json|None). Không raise."""
    try:
        r = urllib.request.Request(url)
        if token:
            r.add_header("X-Bridge-Token", token)
        if body is not None:
            r.data = json.dumps(body).encode()
            r.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            raw = resp.read()
        try:
            return 200, json.loads(raw.decode())
        except Exception:
            return 200, None
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


def _read_token(root):
    try:
        return open(os.path.join(root, ".devin", "bridge.token"),
                    encoding="utf-8").read().strip()
    except OSError:
        return ""


def _augment_brain_path(root):
    """PATH não — y chat-bridge.py: node portable + ~/.local/bin."""
    for d in (os.path.join(root, "node", "bin"),
              os.path.join(root, "node"),
              os.path.expanduser("~/.local/bin")):
        if os.path.isdir(d) and \
                d not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def _check_json_file(fp):
    """Trả (ok, detail). detail = 'dòng N' cho JSONDecodeError."""
    try:
        json.load(open(fp, encoding="utf-8-sig"))
        return True, ""
    except json.JSONDecodeError as e:
        return False, f"(dòng {e.lineno})"
    except OSError:
        return False, "(không đọc được file)"


def run_checks(root=DEFAULT_ROOT, lang="vi"):
    """Trả list dict {id, ok, label, fix} — ok=True pass, False fail."""
    t = _t(lang)
    checks = []

    def add(cid, ok, label, fix=""):
        checks.append({"id": cid, "ok": bool(ok), "label": label,
                       "fix": fix})

    token = _read_token(root)

    st, _ = _get("http://127.0.0.1:8080/web/")
    add("portal", st == 200, t["portal_ok"],
        "" if st == 200 else t["portal_fix"])

    st, h = _get("http://127.0.0.1:7682/api/health")
    ok = st == 200 and isinstance(h, dict) and h.get("ok")
    add("bridge", ok, t["bridge_ok"], "" if ok else t["bridge_fix"])

    st, es = _get("http://127.0.0.1:7684/api/browser/status", token=token)
    eb_up = st == 200 and isinstance(es, dict)
    add("ext_bridge", eb_up, t["extbridge_ok"],
        "" if eb_up else t["extbridge_fix"])

    ext_connected = bool(eb_up and es.get("connected"))
    add("extension", ext_connected, t["ext_ok"],
        "" if ext_connected else t["ext_fix"])

    # Phiên đúng: extension nối + trả lời action + bản khớp payload
    if not ext_connected:
        add("ext_session", False, t["session_ok"], t["ext_fix"])
    else:
        st, tabs = _get("http://127.0.0.1:7684/api/browser", token=token,
                        timeout=6.0, body={"action": "tabs"})
        responds = st == 200 and isinstance(tabs, dict) and tabs.get("ok")
        want_v = None
        try:
            want_v = json.load(open(os.path.join(
                root, "extension", "manifest.json"),
                encoding="utf-8")).get("version")
        except Exception:
            pass
        have_v = es.get("extVersion")
        if not responds:
            add("ext_session", False, t["session_ok"], t["session_fix"])
        elif want_v and have_v and have_v != want_v:
            add("ext_session", False,
                f"{t['session_ok']} (v{have_v} ≠ v{want_v})",
                t["stale_fix"])
        else:
            add("ext_session", True, t["session_ok"])

    # .venv + deps — skill Excel/Word cần openpyxl/python-docx
    venv_py = os.path.join(root, ".venv",
                           "Scripts" if os.name == "nt" else "bin",
                           "python.exe" if os.name == "nt" else "python")
    if not os.path.isfile(venv_py):
        add("venv", False, t["venv_ok"], t["venv_fix"])
    else:
        try:
            r = subprocess.run(
                [venv_py, "-c", "import openpyxl, docx"],
                capture_output=True, timeout=15)
            add("venv", r.returncode == 0, t["venv_ok"],
                "" if r.returncode == 0 else t["venv_fix"])
        except Exception:
            add("venv", False, t["venv_ok"], t["venv_fix"])

    okp, detail = _check_json_file(
        os.path.join(root, "workspace", "permissions.json"))
    add("permissions", okp, t["perm_ok"],
        "" if okp else t["perm_fix"].format(detail=detail))

    bfp = os.path.join(root, "brain.json")
    try:
        b = json.load(open(bfp, encoding="utf-8-sig"))
        cmd = str(b.get("cmd") or "")
    except json.JSONDecodeError as e:
        b, cmd = {}, ""
        add("brain", False, t["brain_ok"].format(cmd="?"),
            t["brain_json_fix"].format(detail=f"(dòng {e.lineno})"))
    except OSError:
        b, cmd = {}, ""
        add("brain", False, t["brain_ok"].format(cmd="?"),
            t["brain_json_fix"].format(detail="(thiếu file)"))
    if cmd:
        _augment_brain_path(root)
        found = shutil.which(cmd)
        add("brain", bool(found), t["brain_ok"].format(cmd=cmd),
            "" if found else t["brain_fix"].format(cmd=cmd))

    # Nhật ký duyệt hash-chain (harness-lessons ph-04): verify offline,
    # chỉ check khi file có sẵn — máy mới chưa duyệt gì thì bỏ qua.
    cfp = os.path.join(root, ".logs", "consents.jsonl")
    if os.path.isfile(cfp):
        try:
            _td = os.path.dirname(os.path.abspath(__file__))
            if _td not in sys.path:
                sys.path.insert(0, _td)   # run_checks chạy lặp lại —
            import audit_verify as _av    # đừng insert trùng
            r = _av.verify(cfp)
            if r["breaks"]:
                add("consent_chain", False, t["chain_ok"],
                    t["chain_fix"].format(detail="(" + r["breaks"][0] + ")"))
            elif r["truncated"]:
                add("consent_chain", False, t["chain_ok"],
                    t["chain_fix"].format(detail=t["chain_trunc"]))
            else:
                add("consent_chain", True, t["chain_ok"])
        except Exception as e:
            add("consent_chain", False, t["chain_ok"],
                t["chain_fix"].format(detail=f"(verify lỗi: {e})"))

    return checks


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    flags = set(a for a in argv if a.startswith("-"))
    # tách positional khỏi flag + giá trị của --lang ("--lang en" thì
    # "en" không phải root)
    lang, pos = "vi", []
    i = 0
    while i < len(argv):
        if argv[i] == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]
            i += 2
            continue
        if not argv[i].startswith("-"):
            pos.append(argv[i])
        i += 1
    root = os.path.abspath(pos[0]) if pos else DEFAULT_ROOT
    # stdout bị redirect → Windows về cp1252 → in 'đ' crash; console thật
    # đã là UTF-8 (PEP 528) nên chỉ cần replace khi encoding hẹp.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if "--json" in flags:
        print(json.dumps({"checks": run_checks(root, lang)},
                         ensure_ascii=False))
        return
    checks = run_checks(root, lang)
    fails = [c for c in checks if not c["ok"]]
    for c in checks:
        if "--fails-only" in flags and c["ok"]:
            continue
        mark = "[OK]" if c["ok"] else "[X] "
        print(f"  {mark} {c['label']}")
        if not c["ok"] and c.get("fix"):
            print(f"       → {c['fix']}")
    if fails and "--fails-only" not in flags:
        print(f"\n  {len(fails)} mục cần sửa." if lang == "vi"
              else f"\n  {len(fails)} item(s) need fixing.")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
