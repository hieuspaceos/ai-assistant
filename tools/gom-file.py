#!/usr/bin/env python3
"""gom-file.py — dọn một folder: chuyển file lẻ vào folder con theo loại.
Không xoá gì; file trùng tên thêm hậu tố -2, -3…; folder con đã có thì
dùng luôn. Dùng cho workflow macro (no-llm-macro ph-01).

  python3 tools/gom-file.py <folder>

In JSON một dòng: {"moved": n, "skipped": n, "dirs": {"Loai": n…}}.
Exit 0 = xong (kể cả moved=0); 2 = folder lỗi."""
import json, os, shutil, sys

TYPES = {
    "hinh-anh":   {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp",
                   ".heic", ".svg", ".tiff"},
    "tai-lieu":   {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt",
                   ".pptx", ".txt", ".csv", ".md", ".rtf"},
    "file-nen":   {".zip", ".rar", ".7z", ".tar", ".gz"},
    "video":      {".mp4", ".mov", ".avi", ".mkv", ".webm"},
    "am-thanh":   {".mp3", ".wav", ".aac", ".m4a", ".flac"},
    "cai-dat":    {".exe", ".msi", ".dmg", ".pkg", ".apk"},
}
KEEP = {"gom-file.py"}


def main():
    if len(sys.argv) != 2:
        print(json.dumps({"ok": False, "err": "gom-file.py <folder>"}))
        return 2
    folder = os.path.realpath(os.path.expanduser(sys.argv[1]))
    if not os.path.isdir(folder):
        print(json.dumps({"ok": False, "err": "không phải folder"}))
        return 2
    moved, skipped, by_type = 0, 0, {}
    for name in sorted(os.listdir(folder)):
        src = os.path.join(folder, name)
        if not os.path.isfile(src) or name in KEEP or name.startswith("."):
            skipped += 1
            continue
        ext = os.path.splitext(name)[1].lower()
        kind = next((k for k, exts in TYPES.items() if ext in exts),
                    "khac")
        dst_dir = os.path.join(folder, kind)
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, name)
        base, e2 = os.path.splitext(name)
        n = 2
        while os.path.exists(dst):      # trùng tên → hậu tố, không ghi đè
            dst = os.path.join(dst_dir, f"{base}-{n}{e2}")
            n += 1
        try:
            shutil.move(src, dst)
            moved += 1
            by_type[kind] = by_type.get(kind, 0) + 1
        except OSError:
            skipped += 1
    print(json.dumps({"ok": True, "moved": moved, "skipped": skipped,
                      "dirs": by_type}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
