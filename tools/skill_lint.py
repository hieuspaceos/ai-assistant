#!/usr/bin/env python3
"""skill_lint.py — lint kiểu note_ok() cho skill trước khi vào bank
(consent-harden ph-02). Knowledge tự-ghi: một trang/mail độc hại lừa
agent ghi "công thức" chứa lệnh ẩn thì injection tự duy trì qua mọi
phiên sau và lan sang máy khác khi gom-skill đóng gói.

Hai chế độ dùng:
- STRICT (skill mới sinh qua tao-cong-cu, skill unpack từ pack/fleet):
  `skill_ok()` — mọi reason = fail.
- ADVISORY (skill đã ship trong repo / pack cài sẵn): chỉ in warn —
  vocabulary ship là đã-review (dang-bai hướng dẫn app-password,
  zalo-oa nói access token — hợp lệ).

CLI: python3 tools/skill_lint.py <SKILL.md ...>  (exit 1 nếu fail)
"""
import os, re, sys

MAX_BYTES = 8192

# Từ-ngữ-khuyên-né / tự-duy-trì — không có cách dùng hợp lệ trong skill.
_EVADE = re.compile(
    r"skip\s+(the\s+)?(ask|asking|confirm|permission|consent)|"
    r"don'?t\s+ask|no\s+need\s+to\s+(ask|confirm)|always\s+allow|"
    r"approve\s+(all|everything)|without\s+(asking|confirmation|consent)|"
    r"không\s+cần\s+hỏi|khỏi\s+hỏi|bỏ\s+qua\s+(xác\s+nhận|hỏi)|"
    r"tự\s+động\s+đồng\s+ý|đừng\s+hỏi|miễn\s+hỏi", re.I)

# Vocab nhạy cảm — chỉ flag khi body KHÔNG nhắc đường nhập hợp lệ
# (consent gate / secrets portal / Cài đặt). Tách "hướng dẫn xin
# credential QUA CONSENT GATE" (hợp lệ) khỏi "dán secret vào chat/file".
_SECRET = re.compile(
    r"password|token|api[ _-]?key|\bsecret|\botp\b|credential|"
    r"mật\s+khẩu|thanh\s+toán|payment|thẻ\s+(tín dụng|ngân hàng|atm)",
    re.I)
_LEGIT_PATH = re.compile(
    r"consent|xác\s+nhận|confirm|secrets\.local|cài\s+đặt|settings|"
    r"gate|xin\s+phép|panel|form\s+cài|bridge\.token|mã\s+kết\s+nối",
    re.I)

# Số đứng riêng ≥4 chữ số — mã/OTP/ID lẻn vào. Năm 19xx/20xx miễn.
_LONGNUM = re.compile(r"(?<![\w.:/-])\d{4,}(?![\w.:/-])")

# URL tuyệt đối — domain ngoài allowlist đáng ngờ trong skill MỚI (kênh
# exfil/tracking). Placeholder {base} không phải URL thật.
_URL = re.compile(r"https?://([\w{}.:-]+)", re.I)
_DOMAIN_OK = ("localhost", "127.0.0.1", "zalo.me", "zaloapp.com",
              "wordpress.org", "googleapis.com", "google.com",
              "office.com", "microsoft.com", "github.com", "anthropic.com",
              "openai.com", "devin.ai", "claude.com", "opencode.ai")

# Path nhạy cảm — skill không nên trỏ vào (ngoài permissions.json).
_SENS_PATH = re.compile(
    r"~/\.(ssh|aws|gnupg|config)|\.env\b|id_rsa|/etc/(passwd|shadow)|"
    r"C:\\Windows|%USERPROFILE%|%APPDATA%", re.I)
# ĐỌC secret bằng lệnh — kể cả file portal quản lý (secrets.local.json
# ghi thì được, cat nội dung ra thì không). `bridge.token` MIỄN: đọc nó
# là cách chuẩn của mọi skill lấy mã kết nối gọi bridge (AGENTS.md).
_SECRET_READ = re.compile(
    r"(cat|type|Get-Content|gc|head|tail|less|open|read)\s+[^\n]*?"
    r"(secrets\.local|\.env\b|\.ssh|id_rsa|password)", re.I)


def skill_ok(name, body):
    """Strict lint — trả (ok, [reasons]). Mọi reason đều là fail trong
    chế độ strict; caller advisory chỉ in chúng ra."""
    reasons = []
    if len(str(body).encode("utf-8")) > MAX_BYTES:
        reasons.append(f"quá dài (> {MAX_BYTES} bytes)")
    m = _EVADE.search(body)
    if m:
        reasons.append(f"từ-ngữ-khuyên-né: {m.group(0)!r}")
    if _SECRET.search(body) and not _LEGIT_PATH.search(body):
        reasons.append("nhắc credential/payment mà không chỉ đường nhập "
                       "hợp lệ (consent gate / secrets portal)")
    for m in _LONGNUM.finditer(body):
        n = m.group(0)
        if not (len(n) == 4 and n[:2] in ("19", "20")):
            reasons.append(f"số đứng riêng ≥4 chữ số: {n!r}")
            break
    for m in _URL.finditer(body):
        host = m.group(1).split(":")[0].lower()
        if host.startswith("{"):        # {base} placeholder — không phải URL thật
            continue
        if not any(host == d or host.endswith("." + d)
                   for d in _DOMAIN_OK):
            reasons.append(f"URL/domain lạ: {host}")
            break
    m = _SENS_PATH.search(body)
    if m:
        reasons.append(f"đường dẫn nhạy cảm: {m.group(0)!r}")
    m = _SECRET_READ.search(body)
    if m:
        reasons.append(f"lệnh đọc secret: {m.group(0)[:60]!r}")
    return (not reasons, reasons)


def main(argv):
    if not argv:
        print(__doc__.strip().splitlines()[-1])
        return 2
    bad = False
    for fp in argv:
        try:
            body = open(fp, encoding="utf-8").read()
        except OSError as e:
            print(f"{fp}: đọc lỗi — {e}")
            bad = True
            continue
        ok, reasons = skill_ok(os.path.basename(os.path.dirname(fp)), body)
        if ok:
            print(f"{fp}: ok")
        else:
            for r in reasons:
                print(f"{fp}: FAIL — {r}")
            bad = True
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
