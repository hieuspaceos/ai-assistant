#!/usr/bin/env python3
"""apply-update.py — áp bản update.py đã stage cho lane chạy in-place
(portable `start.bat`, DATA==SRC — launcher.apply_pending() early-return
trên lane này nên đây là chỗ apply duy nhất).

Chạy TRƯỚC khi mở bridge (start.bat gọi): pattern "áp giữa hai lần
boot" né file-lock Windows — file code chưa bị process con khoá.
Code cũ giữ lại `.devin/backup-code-*` (2 bản gần nhất) để rollback.

  python tools/apply-update.py [ROOT]            — áp nếu có pending
  python tools/apply-update.py [ROOT] --rollback — dựng bản trước

File này nằm trong tools/ = whitelist update → bản mới tự vá được
chính nó. Không check DATA==SRC — đó chính là lý do file tồn tại.
"""
import json, os, shutil, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from launcher import CODE_DIRS, CODE_FILES            # noqa: E402

argv = [a for a in sys.argv[1:] if not a.startswith("-")]
ROOT = os.path.abspath(argv[0] if argv else
                       os.environ.get("TROLY_DATA") or os.getcwd())
DEVIN = os.path.join(ROOT, ".devin")


def _read(fp, default=""):
    try:
        with open(fp, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def _backups():
    if not os.path.isdir(DEVIN):
        return []
    return sorted(b for b in os.listdir(DEVIN)
                  if b.startswith("backup-code-")
                  and os.path.isdir(os.path.join(DEVIN, b)))


def apply():
    """Áp stage → ROOT. Trả ver mới áp, hoặc None khi không có pending."""
    pend_fp = os.path.join(DEVIN, "update-pending.json")
    stage = os.path.join(DEVIN, "update-stage")
    try:
        pend = json.load(open(pend_fp, encoding="utf-8"))
    except Exception:
        return None
    if not pend.get("ver") or not os.path.isdir(stage):
        return None
    # chụp code hiện tại trước khi đè — giữ 2 bản gần nhất
    back = os.path.join(DEVIN,
                        "backup-code-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(back, exist_ok=True)
    for d in CODE_DIRS:
        s = os.path.join(ROOT, d)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(back, d))
    for f in CODE_FILES:
        s = os.path.join(ROOT, f)
        if os.path.isfile(s):
            shutil.copy2(s, os.path.join(back, f))
    # stage chỉ chứa path đã qua whitelist của update.py — copy đè.
    # python/ không nằm trong whitelist → interpreter không bao giờ bị
    # đè (update code không đụng file đang lock).
    for item in os.listdir(stage):
        s = os.path.join(stage, item)
        d = os.path.join(ROOT, item)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    with open(os.path.join(ROOT, "VERSION"), "w") as f:
        f.write(str(pend["ver"]))
    shutil.rmtree(stage, ignore_errors=True)
    os.remove(pend_fp)
    for old in _backups()[:-2]:
        shutil.rmtree(os.path.join(DEVIN, old), ignore_errors=True)
    return str(pend["ver"])


def rollback():
    """Dựng lại code từ backup-code mới nhất — y hệt
    launcher.rollback() nhưng cho lane in-place."""
    backs = _backups()
    if not backs:
        print("Không có bản code dự phòng nào để quay lại.")
        return
    src = os.path.join(DEVIN, backs[-1])
    for item in os.listdir(src):
        s, d = os.path.join(src, item), os.path.join(ROOT, item)
        if os.path.isdir(s):
            shutil.rmtree(d, ignore_errors=True)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    ver = _read(os.path.join(src, "VERSION"), "?")
    print(f"Đã quay về bản trước (v{ver}). Mở lại Trợ Lý AI là xong.")


if __name__ == "__main__":
    if "--rollback" in sys.argv:
        rollback()
    else:
        ver = apply()
        if ver:
            print(f"Cập nhật phần mềm xong (v{ver}).")
