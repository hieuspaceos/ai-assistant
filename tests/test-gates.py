#!/usr/bin/env python3
"""test-gates.py — mọi endpoint POST /api/* phải được KHAI TƯỜNG MINH một
trong hai: GATED (handler gọi gate_local/New-Gate → thẻ xác nhận của học
viên), hoặc OPEN_OK (chủ đích không gate — lý do ghi kèm trong dict).

Vì sao: bridge API không phân biệt được "học viên bấm portal" và "agent
tự gọi HTTP" — một write đặc quyền thiếu gate là agent tự sửa trạng thái
âm thầm. Audit đợt 4 bắt được /api/bot activate-delete + /api/bot-import-
confirm mở trần đúng lỗ hổng này. Thêm endpoint POST mới mà quên khai →
test FAIL — ép quyết định bảo mật lúc viết code, không phải lúc audit vớ.

Giới hạn: chỉ soi POST (GET hiện toàn read-only — thêm GET-ghi-state thì
phải tự khai). Không chứng minh được gate ĐÚNG — chỉ chứng minh có lời
gọi gate trong block handler; logic điều kiện vẫn phải tự đọc.

Chạy: python3 tests/test-gates.py"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# GATED: block handler PHẢI chứa lời gọi gate (được phép đặt trong điều
# kiện — vd /api/connections chỉ gate khi open_url mới/đổi; điều kiện ghi
# trong chú thích để người đọc sau không tưởng là gate mọi request).
GATED = {
    "/api/brain":              "mọi lần — kể cả preset (agent tự kill session/spawn churn)",
    "/api/delete-lesson":      "mọi lần — xoá vào .trash, khôi phục được",
    "/api/permissions":        "mọi lần — đồ chìa khoá",
    "/api/remove-permission":  "mọi lần — mất grant âm thầm",
    "/api/connections":        "chỉ khi open_url mới/đổi (card hiện đích)",
    "/api/remove-connection":  "mọi lần — mất nút âm thầm",
    "/api/secrets":            "mọi lần — credential là payload nhạy nhất",
    "/api/setup":              "chỉ khi config đã tồn tại (re-run cài đè)",
    "/api/bot":                "activate/delete — ghi bots.json (deny-write) + bot.md; create/rename mở (không kích hoạt gì; instructions preview ở card activate — audit-3 M2)",
    "/api/bot-import-confirm": "mọi lần — cài skill + instruction từ ngoài",
    "/api/install-brain":     "chỉ khi máy đã onboard/fleet — cài phần mềm lên máy; máy chưa onboard chưa có agent nào giả nút bấm nên chạy luôn (y hệt setup lần đầu)",
    "/api/support-bundle":    "mọi lần — nhật ký rời máy (zip ra Desktop); nhật ký có thể chứa tên file học viên đã xử lý",
}

# OPEN_OK: đã xét kỹ — không cần gate. Khai endpoint POST mới vào đây
# thì BẮT BUỘC ghi lý do — "vì sao agent tự gọi được mà không sao".
OPEN_OK = {
    "/api/prompt":           "chức năng chính — gửi tin cho não",
    "/api/cancel":           "notification session/cancel không-id — không ghi file/quyền; không có lượt thì no-op, idempotent",
    "/api/respond":          "tự vệ: pending-id + optionId + Origin + one-shot",
    "/api/save-page":        "ghi .html dưới workspace/; CSP sandbox đè lên",
    "/api/check-connection": "chỉ ghi status probe vào connections.json",
    "/api/bot-import":       "stage zip vào temp + trả preview; ghi thật ở -confirm",
    "/api/emit-event":       "append-only, whitelist event type — chỉ inflate được đếm dashboard",
    "/api/new-task":         "đổi session não + marker cleared vào history — prompt_lock serialize, não chết thì respawn y prompt-thường; không ghi file user, không chạy lệnh; mất context là việc user tự bấm",
    "/api/upload-paste":     "ghi ảnh vào workspace/inbox tên do server đặt; whitelist mime + cap 10MB — y save-page, file nằm trong vùng não đọc được sẵn",
    "/api/pick-folder":      "mở hộp chọn folder native (macOS osascript / Windows WinForms / Linux zenity) — chỉ trả path user tự chọn trong dialog; serialized + 1 dialog/lần, không ghi gì",
    "/api/reveal":           "`open -R`/`explorer /select,` = chỉ highlight, không thực thi file; path giới hạn dưới ~ + deny-list nhạy cảm như check-path",
    "/api/config":           "whitelist merge — chỉ key `terminal` (bool) + `language` (vi|en); spawn ttyd đi qua term-gate đòi mã kết nối, agent đã có mã nên không leo thang; reversible",
    "/api/standing":         "xoá rule tự-làm = GIẢM quyền — agent xoá được cũng chỉ làm trợ lý hỏi nhiều hơn (fail-safe); thêm rule thì không qua endpoint này (chỉ qua tick card)",
    "/api/habit/save":       "ghi habit vào walkthrough.json trong workspace/ — sanitize op whitelist + không chứa nội dung; chỉ là hint-data, execution vẫn qua mọi gate",
    "/api/habit/fail":       "đếm fail + retire habit trong workspace/ — giảm độ tin công thức, fail-safe",
    "/api/fs-op":            "macro không-tốn-não: write/move/delete siết trong perm_allows_write + path_sensitive + deny-entry (realpath trước so); delete → workspace/.trash hoàn tác được; tool op chỉ chạy tools/*.py whitelist + brain-deny + argv metachar + scrub_env — quyền ngang file-write não đã có trong vùng được cấp; mọi op ghi audit",
    "/api/undo":             "hoàn tác = ghi lại file trong cùng vùng não đã có quyền ghi (workspace + read-write grants) — quyền ngang file-write; file tạo-mới → .trash không xoá hẳn; used-flag + 409 khi lượt đang chạy chặn trả đè",
    "/api/repeat-dismiss":   "no-llm-macro ph-02: ghi key vào .logs/repeat-dismissed.json — file log nội bộ (agent vốn ghi được .logs), cap 200 entry, key sanitize ≤200 chars; không đụng file người dùng, không đổi quyền",
    "/api/skills-sync":      "keep-moat ph-02: merge pack community/ vào .devin/skills — CHỈ THÊM không đè (skill tự tạo an toàn), nguồn = pack trong release zip đã verify ed25519 (không phải input mạng); recipes append idempotent — quyền ngang file-write trong .devin agent vốn có",
    "/api/grants/revoke":    "trust-harness ph-04: xoá task_grants trong memory bridge — THU HỒI quyền không thể leo quyền; kẻ xấu gọi xấu nhất là card xin phép hỏi lại (fail-closed về mặc định an toàn)",
}

fail = False
found = set()

# --- chat-bridge.py: enumerate POST_ROUTES dict → quét source của method
# đích cho gate_local(. Chính xác hơn parse elif chain cũ: gate trong
# helper (_apply closure…) vẫn match, không bị nhiễu code endpoint kề.
src_py = open(os.path.join(ROOT, "tools", "chat-bridge.py"),
              encoding="utf-8-sig").read()
rt = re.search(r'POST_ROUTES = \{(.*?)\}', src_py, re.S)
assert rt, "không thấy POST_ROUTES dict trong chat-bridge.py"
routes = dict(re.findall(r'"(/api/[^"]+)":\s*"(_h_[a-z_]+)"', rt.group(1)))
def _method_src(name):
    i = src_py.index(f"    def {name}(")
    j = src_py.find("\n    def ", i + 1)
    k = src_py.find("\ndef ", i + 1)          # method cuối của class
    end = min(x for x in (j, k) if x > 0)
    return src_py[i:end]
for ep, mn in sorted(routes.items()):
    found.add(ep)
    blk = _method_src(mn)
    if ep in GATED:
        if "gate_local(" not in blk:
            print(f"FAIL — chat-bridge.py: {ep} khai GATED nhưng {mn} "
                  f"không gọi gate_local(")
            fail = True
    elif ep not in OPEN_OK:
        print(f"FAIL — chat-bridge.py: endpoint POST mới {ep} chưa khai "
              f"GATED hay OPEN_OK trong tests/test-gates.py")
        fail = True

# --- chat-bridge.ps1: vẫn elif-style, pattern đã tự lọc POST ---
src_ps = open(os.path.join(ROOT, "tools", "chat-bridge.ps1"),
              encoding="utf-8-sig").read()
ms = list(re.finditer(
    r'HttpMethod -eq "POST" -and \$path -eq "(/api/[^"]+)"', src_ps))
blocks = {m.group(1): src_ps[m.start():ms[i+1].start()
                            if i+1 < len(ms) else len(src_ps)]
          for i, m in enumerate(ms)}
for ep, blk in sorted(blocks.items()):
    found.add(ep)
    if ep in GATED:
        if "New-Gate" not in blk:
            print(f"FAIL — chat-bridge.ps1: {ep} khai GATED nhưng handler "
                  f"không gọi New-Gate")
            fail = True
    elif ep not in OPEN_OK:
        print(f"FAIL — chat-bridge.ps1: endpoint POST mới {ep} chưa khai "
              f"GATED hay OPEN_OK trong tests/test-gates.py")
        fail = True

# ngược chiều: endpoint đã xoá mà khai còn → nhắc dọn (không fail —
# /api/bot* chỉ có .py nên hợp lệ vắng mặt trong .ps1)
for ep in sorted((set(GATED) | set(OPEN_OK)) - found):
    print(f"  warn — {ep} khai trong test-gates.py nhưng không còn "
          f"endpoint nào mang tên đó")

if fail:
    sys.exit(1)
print(f"PASS — {len(found)} endpoint POST đều đã khai "
      f"({sum(1 for e in found if e in GATED)} GATED, "
      f"{sum(1 for e in found if e in OPEN_OK)} OPEN_OK)")
