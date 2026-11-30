#!/usr/bin/env python3
"""nen-anh.py — nén + đổi tên hàng loạt ảnh trong một folder sang dạng
an toàn cho web (chữ thường, không dấu, gạch ngang). Ảnh gốc giữ
nguyên — kết quả vào folder con.

  python3 tools/nen-anh.py <folder-src> <folder-dst> [--max 1600]

Ưu tiên Pillow nếu có; không thì sips (macOS có sẵn); không nữa thì
copy nguyên + chỉ đổi tên. In JSON một dòng {"ok", "done", "failed",
"engine", "dst"}. Exit 0 = xong; 2 = tham số lỗi."""
import json, os, re, shutil, subprocess, sys, unicodedata

EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic",
        ".tiff"}


def websafe(name):
    base, ext = os.path.splitext(name)
    t = unicodedata.normalize("NFD", base)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("đ", "d").replace("Đ", "D").lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "anh"
    return t + ext.lower().replace(".jpeg", ".jpg")


def engine():
    try:
        import PIL.Image  # noqa: F401
        return "pil"
    except ImportError:
        pass
    if shutil.which("sips"):
        return "sips"
    return "copy"


def resize_one(src, dst, maxw, eng):
    if eng == "pil":
        from PIL import Image
        im = Image.open(src)
        if im.width > maxw:
            im = im.resize((maxw, int(im.height * maxw / im.width)),
                           Image.LANCZOS)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.save(dst, quality=82)
        return
    if eng == "sips":
        shutil.copy2(src, dst)
        subprocess.run(["sips", "-Z", str(maxw), dst],
                       capture_output=True, timeout=60)
        return
    shutil.copy2(src, dst)


def main():
    maxw, args = 1600, []
    it = iter(sys.argv[1:])
    for a in it:                        # nhận cả --max=N lẫn --max N
        if a.startswith("--max="):
            m = re.match(r"--max=(\d+)", a)
            if m:
                maxw = int(m.group(1))
        elif a == "--max":
            n = next(it, "")
            if n.isdigit():
                maxw = int(n)
        elif not a.startswith("--"):
            args.append(a)
    if len(args) != 2:
        print(json.dumps({"ok": False,
                          "err": "nen-anh.py <src> <dst> [--max=N]"}))
        return 2
    src, dst = os.path.realpath(os.path.expanduser(args[0])), os.path.realpath(os.path.expanduser(args[1]))
    if not os.path.isdir(src):
        print(json.dumps({"ok": False, "err": "src không phải folder"}))
        return 2
    os.makedirs(dst, exist_ok=True)
    eng = engine()
    done, failed = 0, 0
    for name in sorted(os.listdir(src)):
        p = os.path.join(src, name)
        if not os.path.isfile(p) or os.path.splitext(name)[1].lower() \
                not in EXTS:
            continue
        try:
            resize_one(p, os.path.join(dst, websafe(name)), maxw, eng)
            done += 1
        except Exception:
            failed += 1
    print(json.dumps({"ok": True, "done": done, "failed": failed,
                      "engine": eng, "dst": dst}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
