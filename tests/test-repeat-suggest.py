#!/usr/bin/env python3
"""test-repeat-suggest.py — chip "lưu thành công cụ" (no-llm-macro
ph-02). Unit-level như test-checkpoint: import chat-bridge như module,
redirect HIST_FP/REPEAT_FP/SKILLS_DIR/MANIFEST sang tmp — không đụng
workspace thật, không spawn server.

1. _repeat_key: lowercase + collapse ws + bỏ path/số/quoted — giữ động
   từ + skill-name + loại file.
2. Đếm: user_msg ≥3 → có gợi ý; <3 → không; sample_prompt = text gốc.
3. Lọc: dismissed không ra; prompt gọi skill có sẵn không ra;
   tao-cong-cu (chính flow lưu tool) không ra; wf_run đếm theo
   workflow_id (kind=workflow).
4. Dismiss: _repeat_dismiss ghi file, key bị lọc khỏi stats.
5. Giới hạn: ts cũ >30 ngày không đếm; top 3.

Chạy: python3 tests/test-repeat-suggest.py"""
import importlib.util, json, os, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

fails, passed = [], []
def check(name, cond, extra=""):
    (passed if cond else fails).append(name)
    if not cond:
        print(f"  FAIL {name} {extra}")

spec = importlib.util.spec_from_file_location(
    "cb", os.path.join(ROOT, "tools", "chat-bridge.py"))
cb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb)

# ---------- redirect sang tmp ----------
TMP = tempfile.mkdtemp(prefix="repeat-test-")
cb.HIST_FP = os.path.join(TMP, ".logs", "chat-history.jsonl")
cb.REPEAT_FP = os.path.join(TMP, ".logs", "repeat-dismissed.json")
os.makedirs(os.path.dirname(cb.HIST_FP), exist_ok=True)
cb.SKILLS_DIR = os.path.join(TMP, ".devin", "skills")
cb.SKILL_PACKS = os.path.join(TMP, ".devin", "skill-packs")
cb.MC_DIR = os.path.join(TMP, "workspace")
os.makedirs(os.path.join(cb.SKILLS_DIR, "doc-zalo"), exist_ok=True)
os.makedirs(os.path.join(cb.SKILL_PACKS, "vi", "nen-anh"),
            exist_ok=True)
os.makedirs(cb.MC_DIR, exist_ok=True)
with open(os.path.join(cb.MC_DIR, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"recipes": [{"command": "/loc-khach",
                            "meaning": "tách khách theo tỉnh"}]}, f)

def hist(*events):
    with open(cb.HIST_FP, "w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

def um(text, ts=None):
    ev = {"t": "user_msg", "text": text}
    if ts is not None:
        ev["ts"] = ts
    return ev

NOW = int(time.time())

# ---------- 1. _repeat_key ----------
check("key lowercase+collapse",
      cb._repeat_key("  Nén   ẢNH  Web  ") == "nén ảnh web")
k = cb._repeat_key("nén ảnh ở /Users/me/Downloads/anh-canva")
check("key bỏ path", "/users/me/downloads/anh-canva" not in k and
      "nén ảnh" in k, k)
k2 = cb._repeat_key('gửi báo cáo "doanh thu 12" lúc 14:30')
check("key bỏ quoted+số", 'doanh thu' not in k2 and
      "14:30" not in k2 and "gửi báo cáo" in k2, k2)
check("key giống nhau dù số/path khác",
      cb._repeat_key("nén ảnh tháng 1 ở /tmp/a") ==
      cb._repeat_key("nén ảnh tháng 2 ở /tmp/b"))

# ---------- 2. đếm ----------
hist(um("nén ảnh web cho tôi"), um("nén ảnh web cho tôi"))
check("<3 lần → không gợi ý", cb._repeat_stats() == [])
hist(*[um("nén ảnh web cho tôi") for _ in range(4)])
out = cb._repeat_stats()
check("≥3 lần → có gợi ý", len(out) == 1 and
      out[0]["count"] == 4 and out[0]["kind"] == "prompt", out)
check("sample_prompt = text gốc",
      out and out[0]["sample_prompt"] == "nén ảnh web cho tôi", out)

# ---------- 3. lọc ----------
# dismissed
cb._repeat_dismiss(out[0]["key"])
check("dismissed → không gợi lại", cb._repeat_stats() == [])
os.remove(cb.REPEAT_FP)

# prompt gọi skill có sẵn
hist(*[um("/doc-zalo đọc hộ tin chưa đọc") for _ in range(5)])
check("prompt gọi skill → không gợi", cb._repeat_stats() == [])
# recipe command trong manifest
hist(*[um("dùng /loc-khach tách file này") for _ in range(5)])
check("prompt gọi recipe → không gợi", cb._repeat_stats() == [])
# tao-cong-cu prompt
hist(*[um("dùng /tao-cong-cu gói việc nén ảnh") for _ in range(5)])
check("prompt tao-cong-cu → không gợi", cb._repeat_stats() == [])

# wf_run
hist(*[{"t": "wf_run", "wf": "nhap-don-hang", "title": "Nhập đơn hàng",
        "source": "portal"} for _ in range(3)])
out = cb._repeat_stats()
check("wf_run ≥3 → gợi kind workflow",
      len(out) == 1 and out[0]["kind"] == "workflow" and
      out[0]["key"] == "wf:nhap-don-hang" and
      out[0]["sample_prompt"] == "Nhập đơn hàng", out)

# ---------- 4. lọc ts + top3 ----------
old = NOW - 31 * 86400
evs = [um("việc cũ ba mươi ngày", ts=old) for _ in range(9)]
evs += [um("việc mới hôm nay", ts=NOW) for _ in range(3)]
hist(*evs)
out = cb._repeat_stats()
check("ts >30 ngày không đếm",
      len(out) == 1 and "việc mới" in out[0]["sample_prompt"], out)

# top 3
evs = []
for i in range(5):
    evs += [um(f"việc lặp số {chr(97+i)} nè") for _ in range(3 + i)]
hist(*evs)
out = cb._repeat_stats()
check("top 3 theo count",
      len(out) == 3 and out[0]["count"] == 7 and
      out[0]["count"] > out[1]["count"] > out[2]["count"], out)

# ---------- 5. dismiss persist ----------
cb._repeat_dismiss(out[0]["key"])
with open(cb.REPEAT_FP, encoding="utf-8") as f:
    d = json.load(f)
check("dismiss ghi file", out[0]["key"] in d, d)
check("dismissed key biến mất",
      all(out[0]["key"] != s["key"] for s in cb._repeat_stats()))

# history file không tồn tại → []
os.remove(cb.HIST_FP)
check("không history → []", cb._repeat_stats() == [])

# ---------- kết ----------
print(f"{len(passed)} PASS, {len(fails)} FAIL")
sys.exit(1 if fails else 0)
