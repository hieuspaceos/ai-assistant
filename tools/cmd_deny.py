"""cmd_deny.py — deny-list lệnh interpreter/exec-helper dùng CHUNG cho
chat-bridge (não tự nhập + term-gate), apply-pack (lint exec_allowlist)
và content_guard.exec_allowed (enforcement).

Lý do tách (audit-5 F9): cùng một "danh sách lệnh = code-exec trần" sống
ở 3 điểm — lint pack, check brain.json, match allowlist lúc chạy.
Nhân bản = drift chắc chắn, drift ở đây là kênh chạy code tuỳ ý sau
consent. Module thuần hàm, không state, chỉ import re + fnmatch.

Tên underscore bắt buộc: file gạch ngang (apply-pack.py…) không import
được — module dùng chung phải import được bình thường."""
import fnmatch
import re

# Interpreter/exec helper không được làm "não" tự nhập — args của chúng
# là code-exec trần (python3 -c, find -exec, npm run). Preset npx đã cover
# adapter hợp lệ nên deny npx/npm ở custom cũng không mất gì.
BRAIN_CMD_DENY = {
    "python3", "python", "py", "sh", "bash", "zsh", "fish", "dash",
    "osascript", "node", "deno", "bun", "ruby", "perl", "php", "pwsh",
    "powershell", "cmd", "env", "nice", "xargs", "find", "make", "rake",
    "npm", "npx", "yarn", "pnpm", "gem", "pip", "pip3", "curl", "wget",
    "nc", "ncat", "socat", "busybox", "open", "rundll32", "regsvr32",
    "mshta", "wscript", "cscript", "wmic", "certutil", "bitsadmin",
    "eval", "exec", "launchctl",
    # đọc credential/clipboard/màn hình
    "security", "pbcopy", "pbpaste", "screencapture",
    # exfil kênh mạng + shell bọc (pty → chạy lệnh tự do)
    "ssh", "scp", "sftp", "rsync", "ftp", "telnet", "rlogin", "rsh",
    "tmux", "screen", "script", "expect",
    # debug/inject + runtime + cơ chế chạy ngoài/lách sandbox
    "lldb", "gdb", "dtrace", "automator", "swift", "sudo",
    "crontab", "at", "atq", "atrm", "sandbox-exec",
    # DB client — lệnh "não" không bao giờ là shell database
    "sqlite3", "mysql", "psql", "redis-cli", "mongosh", "mongo",
    "qlmanage", "spctl", "codesign",
    # code-exec qua args/config: git -c core.pager=sh, awk 'BEGIN{system()}',
    # tar --checkpoint-action, editor/pager shell-escape (vim :!, less !cmd),
    # wrapper bọc lệnh tuỳ ý, container mount host
    "git", "awk", "gawk", "nawk", "mawk", "tar", "vim", "vi", "nvim",
    "nano", "emacs", "less", "more", "most", "man", "nohup", "setsid",
    "timeout", "flock", "watch", "parallel", "shortcuts", "xcrun",
    "docker", "podman", "su", "doas",
    # exec-qua-args hoặc build+run còn sót (audit-3 M3): brew ruby -e,
    # gh extension exec, jshell/java, dotnet/mono script, R -e, go run…
    "brew", "gh", "java", "jshell", "dotnet", "mono", "lua", "luajit",
    "r", "rscript", "tclsh", "groovy", "scala", "kotlin", "xcodebuild",
    "plutil", "go", "cargo", "julia", "ipython", "pypy", "micropython",
    "gjs", "qjs",
    # runner đời mới còn sót (audit-lại): nodemon/tsx/ts-node chạy JS,
    # uv/uvx/pipx/conda/poetry bọc python, jupyter/vitest/jest/mocha exec
    # file test/notebook, clj/lein/stack/cabal chạy Clojure/Haskell —
    # tất cả đều là exec-via-args y hệt python3.12 bị chặn.
    "nodemon", "tsx", "ts-node", "bunx", "uv", "uvx", "pipx", "conda",
    "poetry", "pdm", "jupyter", "vitest", "jest", "mocha", "clj",
    "clojure", "lein", "stack", "cabal", "mise", "asdf",
}

# Interpreter/compiler có hậu tố VERSION (python3.12, perl5.40, php8.2,
# pip3.11, ruby3.3) hay clone (ipython, pypy, jython, micropython, luajit)
# lọt exact-match — deny thêm bằng regex. Denylist không bao giờ đầy đủ:
# custom brain vẫn = chạy lệnh tuỳ ý sau consent, list chỉ chặn tên
# hiển nhiên — text card phải nói đúng bản chất đó.
_BRAIN_CMD_DENY_RE = re.compile(r"""^(?:
    (i?python|pypy|jython|micropython|pyspark)[\d.]*w? | py |
    perl[\d.]* | ruby[\d.]* | php[\d.]* | pip[\d.]* | node(js)?[\d.]* |
    (ba|z|fi|da|k|c|tc)?sh\d* | pwsh[\d.]* |
    lua(jit)?[\d.]* | tclsh[\d.]* | r(script)?[\d.]* |
    java\w* | jshell | groovy\w* | scala | kotlin[\w.]* | dotnet | mono |
    brew | gh | go | cargo | xcodebuild | plutil | shortcuts |
    bundle | irb | pry | julia[\w.]* | gjs | qjs | runghc | ghci
)$""", re.X | re.I)


def brain_cmd_denied(name):
    """Deny exact-set HOẶC regex (interpreter hậu tố version lọt
    exact-match — audit-3 M3)."""
    return name in BRAIN_CMD_DENY or bool(_BRAIN_CMD_DENY_RE.match(name))


def first_token(cmdline):
    """Token đầu của một pattern/lệnh dạng string ("pwsh -File x" →
    "pwsh"; "./tool.sh" → "tool.sh") — dùng cho lint exec_allowlist và
    exec_allowed: so deny-set trên TÊN LỆNH thay vì substring (deny-set
    có tên ngắn r/at/go/env — substring khớp mọi pattern)."""
    tok = (str(cmdline).split() or [""])[0].lower()
    # bóc path: "./x", "C:\x", "/usr/bin/x" → tên lệnh
    tok = tok.replace("\\", "/").rsplit("/", 1)[-1]
    # bóc hậu tố Windows: pwsh.exe → pwsh
    return re.sub(r"\.(exe|bat|cmd|com|ps1)$", "", tok)


# Glob meta + quote — token pattern có thể dấu tên lệnh trong glob mà
# exec-match vẫn khớp: "git*" khớp "git -c …", "g[i]t"/"g[!x]t" khớp
# git, '"git"' shell bóc quote ra git (audit-lại-3: brain_cmd_denied
# so thẳng token thô → hết mấy kiểu này đều lọt).
_GLOB_QUOTE = re.compile(r"[\*\?\[\]\!\"'`]")


def pattern_cmd_denied(pat_tok):
    """Token đầu của một PATTERN allowlist (đã qua first_token) có thể
    khớp một lệnh bị deny không — so 3 lớp:
    1. bóc glob-meta/quote rồi so thẳng: git*→git, [p]wsh→pwsh, "git"→git
    2. bóc thêm digit/dot cho họ version: python3.1?→python
    3. reverse fnmatch: token-glob khớp tên nào trong deny-set
       (g[!x]t khớp git — class negation strip không bóc được)
    """
    t = str(pat_tok)
    plain = _GLOB_QUOTE.sub("", t)
    if brain_cmd_denied(plain):
        return True
    if brain_cmd_denied(re.sub(r"[\d.]", "", plain)):
        return True
    return any(fnmatch.fnmatchcase(n, t) for n in BRAIN_CMD_DENY)


# ---------- org rules — luật công ty chạy được (.devin/rules/*.json) ----------
#
# rules.local.md là prose cho não ĐỌC — não vẫn có thể phớt lờ. File
# .devin/rules/*.json là luật BRIDGE ép: so trên lệnh thật trước mọi
# đường tắt (precedence: org-deny → standing → task_grants →
# exec-allowlist → card — quy tắc 4 trong plans/INDEX.md).
#
# Schema mỗi file: {"rules": [{...}, ...]}, mỗi rule:
#   id        — tên ngắn để log/audit ("no-rm-home")
#   glob      — pattern lệnh (fnmatch); khớp lệnh đúng hoặc lệnh + đuôi
#               ("rm -rf ~" khớp "rm -rf ~" và "rm -rf ~/x")
#   action    — "deny" (chặn luôn, trả lỗi cho não + event perm:deny)
#               hoặc "ask" (ép hiện card kèm why — exec-allowlist không
#               được auto-duyệt qua rule này). Mặc định "deny".
#   why       — BẮT BUỘC: câu ELI10 hiện trong card/log khi rule bắn —
#               người không đọc được lệnh vẫn hiểu vì sao bị chặn/hỏi
#               (học Codex execpolicy: rule không justification thì card
#               phải tự sinh chữ → mơ hồ).
#   match     — optional: ví dụ lệnh PHẢI khớp (unit-test của rule)
#   not_match — optional: ví dụ lệnh KHÔNG được khớp
#
# Self-test chạy LÚC LOAD (execpolicy match/not_match): rule fail ví dụ
# của chính nó → bỏ rule + báo file:lỗi — công ty viết sai pattern biết
# ngay thay vì đợi vấp thật.
RULE_ACTIONS = {"deny", "ask"}


def rule_match(glob, cmd):
    """Glob khớp lệnh đã normalize (gộp khoảng trắng). Đuôi "*" ngầm:
    'rm -rf ~' khớp 'rm -rf ~' và mọi tiếp nối ('rm -rf ~/x',
    'rm -rf ~ -v') — deny rule cần phủ tiếp nối, không chỉ lệnh đúng."""
    c = " ".join(str(cmd).split())
    g = str(glob).strip()
    return bool(g) and (fnmatch.fnmatchcase(c, g)
                        or fnmatch.fnmatchcase(c, g + "*"))


def _lint_rule(r, fp, idx):
    """Validate một rule → (rule_chuẩn | None, lỗi | None)."""
    if not isinstance(r, dict):
        return None, f"{fp}: rule #{idx} không phải object"
    rid = str(r.get("id") or f"#{idx}")
    glob = str(r.get("glob") or r.get("pattern") or "").strip()
    if not glob:
        return None, f"{fp}: rule {rid} thiếu glob"
    action = str(r.get("action") or "deny").lower()
    if action not in RULE_ACTIONS:
        return None, f"{fp}: rule {rid} action lạ: {action!r}"
    why = str(r.get("why") or "").strip()
    if not why:
        # justification bắt buộc — card/log không tự sinh được câu giải
        # thích đúng cho người không đọc được lệnh
        return None, f"{fp}: rule {rid} thiếu why (lý do hiện cho học viên)"
    rule = {"id": rid[:60], "glob": glob[:200], "action": action,
            "why": why[:300]}
    # self-test: ví dụ khai trong rule chạy qua matcher ngay lúc load.
    # Chấp nhận cả string đơn ("match": "rm -rf ~") — coerce thành list
    # kẻo for-in lặp từng KÝ TỰ rồi báo self-test gãy khó hiểu.
    for key in ("match", "not_match"):
        exs = r.get(key) or []
        if isinstance(exs, str):
            exs = [exs]
        for ex in exs:
            hit = rule_match(glob, ex)
            if (key == "match") != bool(hit):
                want = "phải khớp" if key == "match" else \
                    "không được khớp"
                return None, \
                    f"{fp}: rule {rid} self-test gãy — '{ex}' {want}"
    return rule, None


def load_org_rules(devin_dir):
    """Đọc mọi .devin/rules/*.json → (rules, errors). File lỗi JSON hay
    rule fail validate/self-test đều không giết bridge — trả errors để
    caller log/cảnh báo. Caller nên đọc mỗi request (admin sửa rule có
    tác dụng ngay, y exec-allowlist)."""
    import json, os
    rules, errors = [], []
    d = os.path.join(devin_dir, "rules")
    try:
        files = sorted(f for f in os.listdir(d) if f.endswith(".json"))
    except OSError:
        return rules, errors
    for fn in files[:20]:
        fp = os.path.join(d, fn)
        try:
            doc = json.load(open(fp, encoding="utf-8-sig"))
        except Exception as e:
            errors.append(f"{fn}: JSON lỗi ({e})")
            continue
        raw = doc.get("rules") if isinstance(doc, dict) else None
        if not isinstance(raw, list):
            errors.append(f"{fn}: thiếu 'rules' list")
            continue
        for i, r in enumerate(raw[:50]):
            rule, err = _lint_rule(r, fn, i)
            if err:
                errors.append(err)
            else:
                rules.append(rule)
    return rules, errors


def org_rule_match(rules, candidates):
    """Trả rule đầu tiên khớp một trong các candidate lệnh, hoặc None."""
    for r in rules:
        for c in candidates:
            if rule_match(r["glob"], c):
                return r
    return None
