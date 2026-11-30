---
name: tao-cong-cu
description: Gói một việc lặp lại thành công cụ riêng — sinh skill /command mới kèm walkthrough.json (hướng dẫn tương tác từng-bước trong portal) + guide.md bản đọc trong workspace/, cập nhật manifest. Dùng khi học viên mô tả một việc muốn trợ lý làm sẵn công thức, hoặc muốn "biến việc vừa làm thành công cụ cho lần sau".
triggers:
  - user
  - model
allowed-tools:
  - read
  - write
  - exec
  - grep
  - find_file_by_name
  - ask_user_question
---

Bạn biến một việc cụ thể của học viên thành một CÔNG CỤ dùng lại được,
kèm hướng dẫn từng-bước. Giống viết món ăn vào sổ công thức của nhà —
lần sau chỉ cần gọi tên món.

## Đầu vào — spec-grade intake

Học viên mô tả một việc (VD: "mỗi tuần phải nén ảnh Canva, đổi tên, đăng
web"), hoặc chỉ vào việc trợ lý vừa làm xong ("gói việc này thành công cụ
cho lần sau"), hoặc được `/phong-van` bàn giao một pain entry từ
`workspace/learner.json` (đọc nó trước — nhiều field đã có sẵn).

Spec đủ-để-build gồm — hỏi trong mạch làm việc khi tự nhiên chạm tới,
KHÔNG dồn thành form trước khi làm:

- **File/app nguồn**: xin peek 1 file thật qua folder đã cấp quyền
  (`file_example` trong learner.json, hoặc xin đường dẫn) — đọc header/
  vài dòng đầu để biết cấu trúc thật, không đoán tên cột.
- **Output mong muốn**: ra file gì, đặt tên thế nào, nằm đâu.
- **1-2 edge case**: "thiếu dữ liệu ở một dòng thì sao?", "file rỗng
  thì sao?" — hỏi đúng những gì peek file gợi ra.
- **Người nhận kết quả**: file này gửi lại cho ai/qua kênh nào — ảnh
  hưởng format output.

**Routing theo `freq`** (từ learner.json hoặc hỏi học viên): việc chỉ
làm MỘT lần/rất hiếm → KHÔNG làm skill — `nhờ tự do` + guide là đủ
(luật "Không làm" bên dưới). `freq` lặp đều → mới tính đến skill.

## Quy trình

1. **Chọn hình thức công cụ** — đúng một trong ba, theo `freq`:
   - *Skill mới* `.devin/skills/<ten-tool>/SKILL.md` — việc có quy trình
     cố định, lặp lại nhiều lần.
   - *Skill có sẵn* — đã có `/nen-anh`, `/loc-khach`... khớp việc →
     không tạo mới, chỉ sinh guide dạy cách gọi.
   - *Nhờ tự do* — việc đặc thù không đáng làm skill → chỉ sinh guide
     dạy cách diễn đạt lời nhờ.
2. **Viết SKILL.md** (nếu skill mới): frontmatter đủ `name`/`description`/
   `triggers`/`allowed-tools`; thân là công thức — các bước làm, cần hỏi
   gì trước, luật an toàn (không đụng file gốc, báo trước khi chạy). Tên
   skill: chữ thường, gạch ngang, không dấu (VD `nen-anh-facebook`).
   **Bước đầu của mọi skill sinh ra là TỰ-KIỂM**: đọc file/app trước,
   xác nhận cấu trúc với học viên ("file có đúng cột tên, tỉnh, sđt
   không?"), hỏi lại nếu lệch giả định — đẩy độ bền vào tool thay vì
   dồn hết vào buổi phỏng vấn. Nếu được, chạy thử một lần trên folder
   đã được cấp quyền để chắc công thức đúng.
3. **Viết walkthrough.json** theo `templates/walkthrough.json` — màn
   hướng dẫn TƯƠNG TÁC trong portal (modal từng bước, nhiều bước làm
   được luôn trong đó). Đây là sản phẩm chính. Tư duy theo chuỗi hành
   động CỦA HỌC VIÊN (không phải của agent): việc nào họ phải chuẩn bị/
   gõ/duyệt thì thành step tương ứng —
   - cần app mở sẵn (Zalo, Canva, web đăng nhập) → `open-url`
   - cần thông tin riêng của họ (tên shop, link, số) → `input` lưu biến
   - cần chỉ file/folder nguồn → `pick-file` lưu biến
   - gõ lệnh/trả lời trợ lý → `prompt` (prefill điền sẵn chạy được)
   - hộp thoại xin phép sẽ hiện → `wait-perm`
   - cần họ bấm đúng chỗ trên portal → `spotlight` + `click_target`
   - mở file/folder kết quả → `open`
   - kiểm kết quả trước khi xong → `check` (kỳ vọng + nút "Chưa thấy —
     nhờ trợ lý")
   **Sau MỖI prompt/wait-run luôn xếp một `prompt` optional "Trả lời trợ
   lý" rồi một `wait-run`** — trợ lý hay hỏi lẻ giữa run (xác nhận, hỏi
   nghĩa dữ liệu) và không đoán được bao nhiêu lượt; vòng này gánh hết.
   Mở đầu bằng `say` giới thiệu, kết thúc bằng `done` chốt "lần sau gõ
   lệnh gì". Đặt trong `workspace/tool-XX-<slug>/` (XX = số tiếp theo
   trong manifest).
4. **Viết guide.md** theo `templates/lesson.md` — bản đọc của chính
   walkthrough đó (cùng các bước, dạng trang để đọc lại nhanh / in ra).
5. **Tự soát trước khi xong**:
   - chạy `python3 tests/test-walkthrough.py` — phải PASS
   - skill mới: chạy `python3 tools/skill_lint.py
     .devin/skills/<ten-tool>/SKILL.md` — **phải PASS** (exit 0). Fail
     thì SỬA skill cho qua, hoặc nếu sửa không được thì báo học viên
     và KHÔNG ghi vào `.devin/skills/` — skill lỗi lint mà vẫn ghi là
     đưa lỗi vào bank, lan sang máy khác khi gom-skill.
   - mỗi step đúng MỘT hành động; `prefill`/`placeholder` chạy được
   - `{{bien}}` trong prefill phải khớp `var` của step input/pick-file
     đứng trước
   - guide.md: mỗi `### Bước` có 1 thao tác + 1 dòng ✅, không từ cấm
   Sai chỗ nào sửa chỗ đó rồi mới qua bước 6.
   - **Chấm độc lập**: gọi subagent `tool-reviewer` chấm bộ 3 file
     vừa sinh (nói rõ đường dẫn folder skill + folder tool-XX).
     `FAIL` → đọc findings, sửa, gọi chấm lại — tối đa 2 vòng; vẫn
     FAIL thì báo học viên "công cụ còn vấn đề X, bạn xem giúp mình"
     và KHÔNG nói đã xong. `PASS` → qua bước 6.
6. **Cập nhật `workspace/manifest.json` + `learner.json`**: thêm entry
   lesson với `"has_slides": false, "has_video": false,
   "has_exercise": false, "has_walkthrough": true`; nếu là skill mới
   thì thêm vào `recipes`: `{"command": "/<ten>", "meaning":
   "<ý nghĩa một dòng>"}` — và ghi nguồn gốc: thêm `"<ten>":
   {"origin": "agent", "ts": <epoch>}` vào `.devin/skill-origins.json`
   (provenance cho trust-tier — skill do trợ lý sinh, tier giữa user
   và org). Nếu `workspace/learner.json` tồn tại, tìm pain entry có
   `desc` khớp việc này → đặt `status:"built"` + `tool:"tool-XX"`;
   sau khi tool chạy thật với học viên thì đổi sang `status:"ran"`.
7. **Ghi habit nếu công cụ lái trình duyệt** (mo-web): sau khi run
   đầu xong và học viên xác nhận kết quả đúng ý, trích lại trace —
   action đã làm + nhãn nút/ô đã bấm + host — rồi
   `POST :7682/api/habit/save {"tool": "tool-XX-<slug>",
   "steps": [{"op": "click", "target_label": "Gửi",
   "host": "chat.zalo.me"}, ...]}`. Chỉ ghi SAU run verify; KHÔNG ghi
   chữ đã gõ hay nội dung đọc được — bridge chỉ nhận op + label +
   host. Habit là gợi ý thứ tự cho lần sau, không phải macro.
8. **Báo học viên** (câu ngắn, lời thường): công cụ tên gì, gõ `/command`
   ở đâu, guide nằm ở mục nào trên portal. Kèm: *"lần sau quên thì mở
   lại guide, hoặc gõ `/huong-dan` để mình dẫn từng bước"*.

## Không làm

- Không sinh slide, video, bài tập, file mẫu.
- Không ghi đè skill có sẵn — trùng tên thì hỏi học viên muốn đổi tên
  hay cập nhật.
- Không tạo skill cho việc chỉ làm MỘT lần rồi thôi — guide là đủ.
