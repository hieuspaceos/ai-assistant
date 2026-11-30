#!/usr/bin/env python3
"""secret-scan.py — quét nội dung file zip release tìm thứ trông giống
secret (API key, token, private key). Dùng chung cho build-release.sh
và build-win-portable.sh — một nơi duy nhất, không fork logic.

  python3 scripts/secret-scan.py <file.zip>

Exit 0 = sạch; exit 1 + danh sách file:pattern = FAIL.
"""
import re, sys, zipfile

PAT = re.compile(
    rb"(sk-[a-zA-Z0-9]{20,}|sk-ant-[a-zA-Z0-9-]{20,}"
    rb"|AIza[0-9A-Za-z_-]{30,}|ghp_[0-9A-Za-z]{30,}"
    rb"|AKIA[0-9A-Z]{16}|xox[baprs]-[0-9A-Za-z-]{10,}"
    rb"|-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"
    rb"|bridge\.token.*[0-9a-f]{32,})")


def scan(zip_fp):
    hits = []
    with zipfile.ZipFile(zip_fp) as z:
        for n in z.namelist():
            if n.endswith("/") or n.endswith((".png", ".jpg", ".ico",
                                              ".zip", ".mp4", ".pyd",
                                              ".dll", ".exe")):
                continue
            m = PAT.search(z.read(n))
            if m:
                hits.append((n, m.group(0)[:40].decode("utf-8",
                                                      "replace")))
    return hits


def main():
    if len(sys.argv) < 2:
        print("dùng: python3 scripts/secret-scan.py <file.zip>",
              file=sys.stderr)
        return 1
    hits = scan(sys.argv[1])
    if hits:
        for n, s in hits:
            print(f"SECRET-SCAN FAIL: {n}: {s}…", file=sys.stderr)
        sys.exit("release zip chứa thứ trông giống secret — "
                 "dọn trước khi phát")
    print("secret-scan: sạch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
