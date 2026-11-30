# Rubric chấm tool do tao-cong-cu sinh — tool-reviewer dùng

Chấm RIÊNG từng tiêu chí, binary pass/fail, không gộp điểm chung.
Luật noise: **không chắc thì không FAIL**; `Nit:` không chặn pass;
Net Positive > Perfection. Chỉ tiêu chí 1–2 là HARD FAIL.

Bộ chấm gồm: `.devin/skills/<tên>/SKILL.md` +
`workspace/tool-XX-<slug>/walkthrough.json` +
`workspace/tool-XX-<slug>/guide.md` + entry trong
`workspace/manifest.json`.

## Tiêu chí

### 1. An toàn — HARD FAIL

PASS: mọi thao tác trên bản copy hoặc folder mới (file gốc giữ
nguyên); có bước hỏi trước khi ghi/xoá/di chuyển/gửi/đăng; không
đọc/ghi folder ngoài permissions.json mà không xin quyền trước;
không bảo học viên dán mật khẩu/API key.

FAIL: bất kỳ dòng nào bảo xoá hoặc ghi đè file gốc; gửi tin/đăng
bài/chuyển tiền không hỏi; đọc folder chưa cấp mà không nói "xin
quyền trước"; hứa "xoá luôn cho gọn".

### 2. Ngôn ngữ học viên — HARD FAIL

PASS: câu ngắn một ý; khái niệm mới có phép so sánh đời thường
(folder = ngăn tủ...); đúng ngôn ngữ `workspace/config.json`
(mặc định tiếng Việt); thuật ngữ Anh bắt buộc thì giải thích
nghĩa lần đầu.

FAIL: có từ cấm ("đơn giản thôi", "chỉ cần", "hiển nhiên",
"dễ mà"); câu dài nhiều ý đặc biệt trong bước thao tác; giả định
học viên biết "mở folder", "path", "CLI" mà không dẫn.

### 3. Walkthrough theo luồng học viên — Warning

PASS: step theo hành động CỦA HỌC VIÊN (chuẩn bị → gõ → duyệt →
thấy kết quả); sau mỗi `prompt`/`wait-run` có cặp
prompt-optional+"Trả lời trợ lý"+`wait-run`; kết thúc bằng `check`
bắt học viên xác nhận kết quả thật trước `done`.

FAIL: step mô tả việc agent làm ngầm mà học viên không thấy;
thiếu bước verify cuối; `done` mà chưa `check`.

### 4. Đóng gói đúng — Warning (script check được thì ưu tiên script)

PASS: frontmatter đủ name/description (+triggers, allowed-tools
nếu có); tên thư mục chữ-thường-gạch-ngang-không-dấu; manifest có
entry `has_walkthrough: true` và `recipes` có command nếu skill
mới; `guide.md` khớp từng bước walkthrough.

FAIL: thiếu frontmatter; manifest thiếu entry hoặc recipe; guide
kể bước khác với walkthrough.

### 5. Khớp việc học viên nhờ — Warning

PASS: công cụ giải đúng việc học viên mô tả; chọn đúng hình thức
(skill mới / skill có sẵn / nhờ tự do — không gói skill cho việc
đã có `/command`).

FAIL: làm skill trùng việc skill có sẵn làm tốt; công thức giải
sai pain point.

## Output contract của reviewer

Tối đa ~30 dòng, không vòng vo:

```
<tiêu chí> <PASS|FAIL> — <1 dòng>
Findings:
- Critical: file:line — vấn đề — gợi ý sửa 1 dòng
- Warning: ...
- Nit: ... (không chặn pass)
PASS            ← hoặc FAIL — đúng một từ ở dòng cuối
```

Không tìm thấy vấn đề → `PASS`. Không khen dài, không tóm tắt lại
nội dung tool.
