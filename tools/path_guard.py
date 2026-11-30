"""path_guard.py — policy đường dẫn nhạy cảm dùng CHUNG cho chat-bridge
(validate request/apply) và gen-sandbox (enforcement lúc build profile).

Lý do tách (audit-3 CAO-2): điểm validate và điểm phát quyền nằm ở hai
file khác nhau — nhân bản list = chắc chắn drift, mà drift ở đây là
sandbox escape. Module thuần hàm, không state, chỉ import os.

Tên underscore bắt buộc: file gạch ngang (gen-sandbox.py) không import
được — module dùng chung phải import được bình thường."""
import json
import os
import tempfile

# Folder NHẠY CẢM không được cấp quyền dù request hợp lệ — card xác nhận
# không bảo vệ được người bấm đại "Đồng ý": khoá SSH/cloud, keychain,
# profile trình duyệt (cookie/phiên), credential của não, hay cả home/ổ
# gốc (mở toàn máy — tương đương không sandbox).
# Bộ lọc isabs sau expanduser BẮT BUỘC, không phải phòng hờ: entry
# Windows "~\\AppData\\…" trên POSIX có "\\" không phải sep → expanduser
# trả nguyên literal tương đối → realpath resolve thành
# "<cwd-lúc-import>/~\appdata\…" → two-way check biến MỌI ancestor của
# cwd thành "sensitive" (grant ~/Desktop bị từ chối — regression đã bắt
# trong audit lại). Ngược chiều: "/Library/…" trên Windows cũng không
# isabs (thiếu drive) → bị lọc — đúng, đó là path của macOS. Mỗi nền
# chỉ giữ entry thật sự resolve được trên nền đó.
_SENSITIVE_DIRS = [p for p in (os.path.expanduser(x) for x in (
    "~/.ssh", "~/.gnupg", "~/.aws", "~/.kube", "~/.config/gh",
    "~/.config/devin", "~/.local/share/devin",
    "~/.gemini", "~/.codex", "~/.claude", "~/.claude.json",
    "~/.opencode", "~/.config/opencode",
    "~/Library/Keychains", "~/Library/Cookies", "~/Library/Safari",
    "~/Library/Application Support/Google/Chrome",
    "~/Library/Application Support/Chromium",
    "~/Library/Application Support/Microsoft Edge",
    "~/Library/Application Support/Firefox",
    "~/Library/Application Support/BraveSoftware",
    "~/Library/Application Support/Arc",
    "~/Library/Application Support/Vivaldi",
    "~/Library/Application Support/com.operasoftware.Opera",
    # cookie/session store WebKit + container app sandbox (Zalo, Outlook
    # bản app) + account/plist có thể giữ token
    "~/Library/HTTPStorages", "~/Library/WebKit", "~/Library/Containers",
    "~/Library/Group Containers", "~/Library/Accounts",
    "~/Library/Preferences", "~/Library/IdentityServices",
    # credential cloud/devops + password manager + Firefox trên Linux
    "~/.docker", "~/.azure", "~/.config/gcloud", "~/.password-store",
    "~/.mozilla", "~/Library/Application Support/1Password",
    "~/.config/1Password",
    # Windows browser profile/credential — trên Windows ntpath.expanduser
    # nhận cả "~\\" lẫn "~/" nên resolve đúng; trên POSIX bộ lọc isabs
    # loại chúng ra (xem comment trên tuple).
    "~\\AppData\\Local\\Google\\Chrome", "~\\AppData\\Local\\Microsoft\\Edge",
    "~\\AppData\\Local\\BraveSoftware", "~\\AppData\\Roaming\\Mozilla",
    "~\\AppData\\Roaming\\1Password",
    # persistence + binary chạy NGOÀI sandbox — ghi vào đây = code tự
    # chạy thoát Seatbelt lúc login/boot hoặc lúc user mở app
    "~/Library/LaunchAgents", "~/Library/LaunchDaemons",
    "~/.config/autostart", "~/Applications",
    "/Library/LaunchAgents", "/Library/LaunchDaemons",
    "/Library/StartupItems", "/Applications",
)) if os.path.isabs(p)]
_SENSITIVE_ROOTS = {
    os.path.realpath(p) for p in
    ("/", "/Users", "/etc", "/var", "/private", "/System", "/usr", "/bin",
     "/sbin", os.path.expanduser("~"))}
_SENSITIVE_ROOTS_L = {s.lower() for s in _SENSITIVE_ROOTS}
_SENSITIVE_DIRS_L = [os.path.realpath(p).lower() for p in _SENSITIVE_DIRS]

def path_sensitive(p):
    try:
        rp = os.path.realpath(os.path.expanduser(p))
    except (OSError, ValueError):
        # path không resolve được (null byte…) → fail-closed: coi như
        # nhạy cảm thay vì để lỗi rơi ra ngoài giết handler thread
        return True
    # So case-insensitive: APFS/NTFS mặc định không phân biệt hoa-thường —
    # "~/.SSH" là cùng folder ~/.ssh nhưng realpath giữ nguyên hoa-thường,
    # so case-sensitive sẽ lọt. Trên Linux (~/.SSH là folder KHÁC) thì chặn
    # hơi dư — vẫn an toàn hơn là sót.
    rpl = rp.lower()
    if rpl in _SENSITIVE_ROOTS_L:
        return True
    # So HAI chiều: path NẰM TRONG folder nhạy cảm, hoặc path CHỨA một
    # folder nhạy cảm — chỉ so một chiều thì grant "~/Library" (hay
    # "~/.config") đọc được hết Keychains/Cookies/profile trình duyệt/
    # credential CLI, vô hiệu toàn bộ deny-list con.
    return any(rpl == s or rpl.startswith(s + os.sep)
               or s.startswith(rpl + os.sep)
               for s in _SENSITIVE_DIRS_L)

def rw_grant_ok(p, cwd):
    """read-write chỉ hợp lệ NGOÀI vùng mã nguồn: grant RW trên folder chứa
    project (~/Desktop…) hay folder code bên trong (tools/, web/…) = ghi
    được tools/*.py, brain.json, .git/hooks → spawn/exec kế chạy code
    NGOÀI Seatbelt. Path nằm trong vùng đã writable sẵn (workspace/,
    .devin/skills/, .logs/) thì cho qua — grant thừa nhưng vô hại."""
    try:
        rpl = os.path.realpath(os.path.expanduser(p)).lower()
    except (OSError, ValueError):
        return False        # path không resolve được → không cho RW
    cwdl = os.path.realpath(os.path.abspath(cwd)).lower()
    if not (rpl == cwdl or rpl.startswith(cwdl + os.sep)
            or cwdl.startswith(rpl + os.sep)):
        return True                       # ngoài project — bình thường
    wdirs = [os.path.realpath(os.path.join(cwdl, *d.split("/")))
             for d in ("workspace", ".devin/skills", ".logs")]
    return any(rpl == w or rpl.startswith(w + os.sep) for w in wdirs)

# ---------- permissions.json: special-path + forward-compat + deny ----------

# Path trừu tượng trong permissions.json resolve TẠI executor — pack/
# portal ghi "home" thay "~", "tmp" thay đường tạm riêng của nền, không
# cần biết OS. Nhận cả token đơn ("home") lẫn prefix ("home/.env",
# "project-roots/data"); mọi path khác trả nguyên để expanduser xử lý.
_SPECIAL_BASES = {
    "home": lambda cwd: os.path.expanduser("~"),
    "tmp": lambda cwd: tempfile.gettempdir(),
    "workspace": lambda cwd: os.path.join(os.path.abspath(cwd),
                                          "workspace"),
    "project-roots": lambda cwd: os.path.abspath(cwd),
}

def resolve_special_path(raw, cwd):
    s = str(raw or "").strip()
    parts = s.replace("\\", "/").split("/")
    base = _SPECIAL_BASES.get(parts[0].lower())
    if base is None:
        return s
    root = base(cwd)
    return os.path.join(root, *parts[1:]) if len(parts) > 1 else root

def load_perm_entries(fp, cwd):
    """Đọc permissions.json forward-compat: entry có field/access lạ
    (schema tương lai — ví dụ access:"teleport") không được giết load
    cũng không được ngầm thành allow — gom vào `unknown` để caller warn
    một lần. Trả (entries, unknown); entry:
    {"path": <đã resolve special + expanduser>, "access", "raw"} với
    access ∈ read|read-write|deny."""
    try:
        perm = json.load(open(fp, encoding="utf-8-sig"))
    except Exception:
        return [], []
    entries, unknown = [], []
    for f in perm.get("folders") or []:
        if not isinstance(f, dict):
            unknown.append(f)
            continue
        acc = str(f.get("access", ""))
        raw = str(f.get("path", "")).strip()
        extra = set(f) - {"path", "access", "note", "granted_at", "by"}
        if acc not in ("read", "read-write", "deny") or not raw or extra:
            unknown.append(f)
            continue
        entries.append({
            "path": os.path.expanduser(resolve_special_path(raw, cwd)),
            "access": acc, "raw": raw})
    return entries, unknown

def perm_denied(entries, p):
    """deny-entry thắng mọi allow: p trùng hoặc nằm TRONG một path deny.
    Chỉ so một chiều — grant folder CHA của deny-path vẫn hợp lệ, deny
    carve ra ở enforcement (gen-sandbox emit rule deny riêng, Seatbelt
    deny thắng allow bất kể thứ tự)."""
    try:
        rpl = os.path.realpath(os.path.expanduser(str(p))).lower()
    except (OSError, ValueError):
        return True                    # không resolve được → fail-closed
    for e in entries:
        if e.get("access") != "deny":
            continue
        try:
            d = os.path.realpath(e["path"]).lower()
        except (OSError, ValueError, KeyError):
            continue
        if rpl == d or rpl.startswith(d + os.sep):
            return True
    return False

def perm_allows_write(entries, p, cwd):
    """fs-op (no-llm-macro): p được GHI khi nằm trong vùng writable sẵn
    của não (workspace/, .devin/skills/, .logs/) hoặc dưới một entry
    access=read-write trong permissions.json. deny-entry chặn trước —
    deny thắng allow. rw_grant_ok không dùng được ở đây vì nó là guard
    phủ định (kiểm grant đúng-chỗ), không đọc permissions.json."""
    if perm_denied(entries, p):
        return False
    try:
        rpl = os.path.realpath(os.path.expanduser(str(p))).lower()
    except (OSError, ValueError):
        return False
    try:
        root = os.path.realpath(str(cwd)).lower()
    except (OSError, ValueError):
        return False
    writable = [os.path.join(root, d) for d in
                ("workspace", ".devin" + os.sep + "skills", ".logs")]
    if any(rpl == w or rpl.startswith(w + os.sep) for w in writable):
        return True
    for e in entries:
        if e.get("access") != "read-write":
            continue
        try:
            g = os.path.realpath(e["path"]).lower()
        except (OSError, ValueError, KeyError):
            continue
        if rpl == g or rpl.startswith(g + os.sep):
            return True
    return False
