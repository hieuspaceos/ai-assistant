#!/usr/bin/env python3
"""chat-terminal.py — chạy ttyd bọc CLI "não" cho tab "Hỏi trợ lý".

(port chat-terminal.ps1.) Đọc brain.json ở gốc project lấy lệnh terminal
— mặc định devin, đổi não trong onboarding thì chế độ Terminal cũng mở
đúng CLI đó. Theme sáng + chữ to giãn dòng cho người quen đọc Word.

Ghi chú: KHÔNG truyền fontFamily — khi truyền, xterm đo sai độ rộng ô
chữ và chữ bị giãn khoảng. Font mono mặc định của từng OS đủ rõ."""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

THEME = ('theme={"background":"#f6f8fa","foreground":"#24292f",'
         '"cursor":"#24292f","selectionBackground":"#b6d7ff",'
         '"black":"#24292f","red":"#d1242f","green":"#116329",'
         '"yellow":"#9a6700","blue":"#0969da","magenta":"#8250df",'
         '"cyan":"#1b7c83","white":"#6e7781",'
         '"brightBlack":"#57606a","brightRed":"#a40e26",'
         '"brightGreen":"#1a7f37","brightYellow":"#7d4e00",'
         '"brightBlue":"#218bff","brightMagenta":"#a475f9",'
         '"brightCyan":"#3192aa","brightWhite":"#24292f"}')


def main():
    brain = "devin"
    try:
        # qua read-brain.py: giá trị terminal đi thẳng vào env/ttyd argv —
        # chưa validate thì ký tự &, | thành injection
        rb = subprocess.check_output(
            [sys.executable, os.path.join(HERE, "read-brain.py")],
            text=True).strip()
        m = re.fullmatch(r"[A-Za-z0-9_.-]+\|([A-Za-z0-9_.-]+)", rb)
        if m:
            brain = m.group(1)
    except Exception:
        pass

    # "Chìa khoá nhà" cho agent chạy trong chế độ Terminal — ttyd spawn
    # shell kế thừa env này nên skill gọi bridge có sẵn BRIDGE_TOKEN.
    tok = os.path.join(ROOT, ".devin", "bridge.token")
    if os.path.isfile(tok):
        os.environ["BRIDGE_TOKEN"] = open(
            tok, encoding="utf-8-sig").read().strip()

    # ttyd KHÔNG tự xác thực → mỗi kết nối phải đi qua term-gate.ps1: đòi
    # mã kết nối đúng rồi mới chạy não. -a cho portal tự điền mã qua ?arg=
    # (ttyd append arg đó vào cuối lệnh). -O so hostname của Origin với
    # Host — portal localhost:* vẫn qua nhưng WS không chịu same-origin
    # nên trang web NGOÀI bị chặn ngay. -O không thay thế được term-gate.
    # PHẢI là .ps1 không phải .cmd: arg ?arg= đi qua %1 trong batch là
    # re-lex injection (" phá quote → & chạy lệnh); PowerShell nhận argv
    # an toàn.
    os.environ["BRAIN_TERM"] = brain
    subprocess.call([
        "ttyd", "-p", "7681", "-i", "127.0.0.1", "-W", "-a", "-O",
        "-t", THEME, "-t", "fontSize=17", "-t", "lineHeight=1.45",
        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", os.path.join(HERE, "term-gate.ps1")])


if __name__ == "__main__":
    main()
