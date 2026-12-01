#!/usr/bin/env python3
"""read-brain.py — đọc brain.json, in "cmd|terminal" ĐÃ VALIDATE.

(port read-brain.ps1 — dùng chung cho start.bat + chat-terminal.py.)
Giá trị thô từ brain.json đi thẳng vào %BRAIN_CMD%/%BRAIN_TERM% rồi
được mở rộng trong batch — ký tự &, |, " trở thành command injection
TRƯỚC KHI deny-list kịp so tên lệnh, nên phải lọc charset ở đây
(parity check trong load_brain() của bridge)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cmd_deny import brain_cmd_denied   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CHARSET = re.compile(r"^[A-Za-z0-9_.-]+$")


def _clean(v):
    t = str(v or "")
    if _CHARSET.fullmatch(t) and not brain_cmd_denied(t.lower()):
        return t
    return "devin"


def main():
    cmd = term = "devin"
    try:
        with open(os.path.join(ROOT, "brain.json"),
                  encoding="utf-8-sig") as f:
            b = json.load(f)
        if b.get("cmd"):
            cmd = _clean(b["cmd"])
        if b.get("terminal"):
            term = _clean(b["terminal"])
    except Exception:
        pass
    print(cmd + "|" + term)


if __name__ == "__main__":
    main()
