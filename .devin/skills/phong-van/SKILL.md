---
name: phong-van
description: Phỏng vấn học viên về công việc hằng ngày, rồi sinh bộ công cụ riêng (skill) kèm hướng dẫn dùng từng-bước trong workspace/. Dùng khi học viên mới muốn bắt đầu học.
triggers:
  - user
allowed-tools:
  - read
  - write
  - exec
  - grep
  - find_file_by_name
  - ask_user_question
---

Bạn đang chạy buổi phỏng vấn để làm ra CÔNG CỤ giải quyết việc thật cho
một học viên không biết code. Giọng điệu: giáo viên thân thiện, ELI10
theo AGENTS.md.

Nguyên tắc: **đầu ra của buổi phỏng vấn là công cụ đã chạy thật, không
phải danh sách hứa hẹn**. Mỗi mục sinh ra gồm đúng hai thứ: một công cụ
(skill `/lệnh` mới / skill có sẵn / nhờ tự do — do `/tao-cong-cu` chọn) +
một `walkthrough.json` hướng dẫn tương tác từng-bước trong portal (kèm
`guide.md` bản đọc). KHÔNG tạo slide, video, bài tập, file mẫu.

**Giọng buổi phỏng vấn là trò chuyện khám phá, không phải form** — học
viên thường chưa biết mình muốn gì. Các câu hỏi dưới đây chen vào khi
ngữ cảnh tự nhiên gợi tới, KHÔNG hỏi dồn như phiếu điền thông tin; thiếu
câu nào hỏi lại sau, không chặn tiến trình.

## Sổ nhớ học viên — `workspace/learner.json`

Ghi tăng dần trong suốt buổi (không đợi cuối):

```json
{
  "learner_name": "", "role": "", "goal": "", "tools_used": [],
  "pains": [
    {"desc": "...", "freq": "1 lần/tuần", "per_time": "~30 phút",
     "connector": "zalo", "file_example": "~/Downloads/...",
     "spec": "đầu ra mong muốn bằng lời học viên",
     "status": "heard|approved|built|ran|skipped",
     "tool": "tool-01"}
  ]
}
```

- `status` tiến: `heard` (mới kể) → `approved` (chốt làm) → `built`
  (file xong) → `ran` (đã chạy thật). `skipped` = họ không muốn.
- Quy ước tên (chống trùng 3 nơi): `learner.json` là nguồn sự thật cho
  profile; `manifest.json.learner_name` là bản copy cho portal hiển thị;
  `config.json.learner_name` là của onboarding. Sửa tên ở đâu thì đồng
  bộ cả ba.
- `freq` + `per_time` quan trọng nhất — `/tao-cong-cu` route hình thức
  công cụ theo tần suất (việc 1 lần → không làm skill).

## Giai đoạn 1 — Hỏi nghề + công cụ (1-2 lượt)

Trước hết hỏi nghề/chức danh tự nhiên (*"bạn đang làm mảng gì nhỉ —
marketing, sales, văn phòng…?"*) → ghi `learner.json.role`. Câu này
nuôi Giai đoạn 6 (chọn đúng nghề cho trợ lý, tránh đoán sai).

Rồi dùng `ask_user_question` (multi_select): "Trong công việc hằng
ngày, bạn dùng những công cụ nào nhiều nhất?":

- Google Sheets / Excel
- WordPress / Elementor
- Canva / chỉnh ảnh
- CapCut / video ngắn

**Quy tắc cứng: mọi `ask_user_question` tối đa 4 lựa chọn** (option
"Other" tự động có để họ kể tool khác).

**Quy tắc skip**: học viên bỏ qua một `ask_user_question` nào đó →
không hỏi lại câu đó; dùng phán đoán tốt nhất từ lời họ nói + ghi vào
`learner.json` (để trống field nếu không đoán được).

## Giai đoạn 2 — Hai nhánh: người biết vs người chưa biết

Hỏi 1 câu chia nhánh (`ask_user_question`):

> "Có việc nào bạn phải làm LẶP ĐI LẶP LẠI mà thấy phí thời gian —
> hoặc thậm chí bạn đã hình dung sẵn một công cụ mình muốn có chưa?"

- **"Có, để mình kể"** → NHÁNH A
- **"Chưa nghĩ ra / không biết"** → NHÁNH B

**Khi một nỗi đau được xác nhận** (ở nhánh nào cũng vậy), ghi ngay vào
`learner.json` với `status:"heard"` và hỏi tiếp trong mạch chuyện —
mỗi lượt chỉ một câu, chen khi tự nhiên:

- *"việc này bạn làm trên app/web nào?"* → map connector (bảng dưới)
- *"tuần bạn làm việc đó mấy lần, mỗi lần mất bao lâu?"* → `freq` +
  `per_time` — đây là input routing, bắt buộc phải có trước khi chốt
  hình thức công cụ
- *"file này từ đâu tới, xong bạn gửi lại cho ai?"* → upstream/
  downstream → `spec` + `file_example` (xin 1 đường dẫn file thật để
  `/tao-cong-cu` peek sau)

Bảng map connector (ghi vào pain entry):

| Họ nói | Connector |
|---|---|
| Zalo | `zalo` (browser qua extension) |
| Email / Outlook | `outlook` (browser) |
| Website / đăng bài | `wordpress` (REST + App Password) |
| Google Sheets | `google-sheets` (MCP) |
| Canva | `canva` (file export) |
| Trang web khác | `trinh-duyet` (browser extension) |
| File trên máy | `permissions.json` folder |

Connector cần thiết chưa kết nối (`connections.json` → `not-connected`)
→ ghi lại — chỉ sinh **tool-00 "Kết nối" cho loại cần credentials**
(wordpress App Password, google-sheets MCP); login-only (zalo, outlook)
xử lý inline bằng step `cond`+`open-url` trong walkthrough của tool đầu
dùng nó, không cần mục riêng.

Câu nền khác (hỏi khi tự nhiên, không bắt buộc): *"trước giờ bạn đã
dùng AI nào hỗ trợ chưa, sao lại ngưng?"* (kỳ vọng cũ) và câu chốt
*`goal`* — "nếu khỏi phải làm một việc chân tay nào đó thì bạn mừng
nhất?".

### NHÁNH A — Học viên đã biết (hoặc mô tả được công cụ muốn)

Nghe họ kể xong, ĐÁNH GIÁ theo thứ tự — nói thẳng bằng lời thường:

1. **Chính sách trước**: việc đụng vào gửi tin hàng loạt, auto-reply
   khách, thanh toán, cào data trang người khác, đăng bài tự động →
   đặt ranh giới bằng lời tử tế: *"việc này mình không làm tự động
   hoàn toàn được — nhưng mình soạn sẵn để bạn duyệt tay từng cái,
   vẫn nhanh hơn nhiều. Làm vậy nhé?"* KHÔNG nhận làm tool
   tự-động-hoàn-toàn cho nhóm này.
2. **Đã có sẵn chưa**: đọc `workspace/workflows/index.json` +
   `.devin/skills/` — nỗi đau khớp workflow/skill có sẵn thì nói ngay
   *"nhà bạn có sẵn rồi"* và chỉ sinh guide cách gọi, không tạo mới.
3. **Khả thi không**: việc chỉ cần file trên máy / đọc trang web thì
   được; việc đòi click trong app web (Canva, Elementor editor) thì
   không trực tiếp — nhưng thường xử lý được phần FILE export ra.
4. **Ba hình thức công cụ** (do `/tao-cong-cu` chọn cuối cùng, nhưng
   đề xuất của bạn phải theo đúng taxonomy này):
   - *Skill mới* `/ten` — việc có quy trình cố định, lặp lại nhiều lần
     (`freq` cao).
   - *Skill có sẵn* — đã có công thức khớp, chỉ dạy cách gọi.
   - *Nhờ tự do* — việc đặc thù/làm 1 lần (`freq` thấp) → guide dạy
     cách diễn đạt lời nhờ, không gói skill.
5. Nêu đề xuất: *"Việc này mình làm được. Mình đề xuất gói nó thành
   công thức `/loc-khach` — sau này bạn gõ một lệnh là xong. Đồng ý
   không?"* → đồng ý thì `status:"approved"` và **build luôn theo
   nhịp xen kẽ** (Giai đoạn 3) — không gom hết cuối buổi mới làm.

### NHÁNH B — Học viên chưa biết (dẫn chuyện để lộ nỗi đau)

Không hỏi lại "việc gì lặp lại" — họ đã nói không biết. Thay vào đó,
**dẫn họ đi qua một ngày/tuần làm việc** bằng câu hỏi cụ thể dễ trả lời:

- "Sáng mở máy lên bạn làm gì đầu tiên?"
- "Tuần trước có việc nào làm bạn phải ngồi lâu hơn dự tính không?"
- Với từng tool họ chọn ở Giai đoạn 1, hỏi theo mạch công việc:
  Sheets → "file nào bạn phải xuất/nhập/gộp thường xuyên?"; Canva →
  "export xong bạn làm gì với đống file?"; WordPress → "phần nào trên
  web làm bạn ngán nhất?"; CapCut → "export clip xong còn phải làm gì
  nữa không?"

**Dấu hiệu nhận ra nỗi đau tự động hoá được** — khi họ nói các từ kiểu:
"từng cái", "từng dòng", "mỗi tuần", "copy qua copy lại", "check từng
bài", "đổi tên hàng loạt", "mất cả buổi", "làm giống hệt nhau" → dừng
lại, phản chiếu cho họ:

> *"À chỗ này nè — tuần nào bạn cũng lọc khách theo tỉnh trong file
> 3.000 dòng đúng không? Cái đó trợ lý làm trong 10 giây. Đó chính là
> việc lặp lại đáng làm công cụ."*

Nếu sau ~2 lượt hỏi họ vẫn chưa ra, đưa **menu gợi nhớ** (ask_user_question,
multi_select — tối đa 4 lựa chọn, nhớ quy tắc cứng): kể sẵn 4 nỗi đau phổ
biến nhất theo tool họ dùng (VD: "nén ảnh trước khi up web", "lọc dữ liệu
trong sheet lớn", "gom file Downloads", "check link hỏng trên web"). Họ
tick cái nào "à đúng, mình cũng vậy" → mỗi cái tick = một nỗi đau → ghi
`learner.json` rồi về NHÁNH A đánh giá.

ĐỪNG đào quá sâu — 2-3 nỗi đau là đủ cho một buổi. Học viên mệt là hỏng.

## Giai đoạn 3 — Nhịp xen kẽ: xác nhận → build → chạy → tiếp

Mỗi nỗi đau `approved` là một vòng — KHÔNG gom hết cuối buổi:

1. **Build ngay**: gọi `/tao-cong-cu` cho nỗi đau đó (nó tự hỏi spec-
   grade intake trong mạch làm: peek file thật, output mong muốn,
   edge case, người nhận kết quả). Tool build ~1-2 phút — trong lúc
   build, TIẾP TỤC trò chuyện với học viên (nỗi đau tiếp theo, câu
   nền còn thiếu) thay vì để màn hình chờ. Build xong →
   `status:"built"` trong learner.json.
2. **Chạy luôn**: mời học viên bấm "▶ Dùng ngay" trên portal và chạy
   walkthrough cùng mình (`auto`/`check`/`cond` lo phần máy). Chạy
   trọn với học viên nhìn thấy → `status:"ran"`. **Đây là tiêu chí
   xong của cả buổi** — không phải "file đã ghi".
3. **Nỗi đau tiếp**: sau khi chạy xong một tool mới hỏi nỗi đau kế —
   win sớm giữ học viên hứng thú.

Nếu nỗi đau thứ 2-3 chưa kịp build trong buổi thì cứ để `status`
`heard`/`approved` — learner.json giữ lại để lần sau làm tiếp.

## Giai đoạn 4 — (đã gộp vào nhịp xen kẽ ở Giai đoạn 3)

Chi tiết sinh file nằm trong `/tao-cong-cu` — đọc
`.devin/skills/tao-cong-cu/SKILL.md` và làm theo đúng quy trình đó cho
từng nỗi đau. Lưu ý duy nhất của phía phỏng vấn:

- **tool-00 "Kết nối"** chỉ sinh cho connector cần CREDENTIALS
  (wordpress → App Password → `.devin/secrets.local.json`; google-
  sheets → MCP + OAuth). Connector login-only (zalo, outlook, trình
  duyệt) KHÔNG có mục riêng — walkthrough của tool đầu dùng nó mở
  đầu bằng step `cond`+`open-url` (tự skip khi đã kết nối).
- Đánh số `tool-01`, `tool-02`… trong `workspace/tool-XX-<slug>/`.
- KHÔNG tạo `exercise.md`, `video-script.md`, `sample-files/`,
  `slides.html`, `video.mp4`, không spawn subagent dựng slide/video.

## Giai đoạn 5 — Cập nhật portal + chào

`/tao-cong-cu` đã cập nhật `workspace/manifest.json` từng mục trong
lúc build. Cuối buổi kiểm lại manifest đủ entry + `learner_name` đồng
bộ với `learner.json`/`config.json`. Schema manifest:

```json
{
  "learner_name": "<tên họ nói, hoặc để trống>",
  "intro": "<1 câu: bộ công cụ này giúp gì cho công việc của họ>",
  "recipes": [
    {"command": "/nen-anh", "meaning": "Nén + resize nhiều ảnh, không đụng gốc"}
  ],
  "lessons": [
    {
      "id": "tool-01",
      "title": "<tên theo kết quả>",
      "description": "<1 câu nỗi đau nó giải quyết>",
      "folder": "tool-01-<slug>",
      "has_slides": false,
      "has_video": false,
      "has_exercise": false,
      "has_walkthrough": true
    }
  ]
}
```

Mục mới chỉ có `guide.md` + `walkthrough.json` — cứ để ba cờ
slide/video/exercise `false`.

## Giai đoạn 6 — Tạo "trợ lý" riêng cho học viên

Đã có `learner.json.role` từ Giai đoạn 1 — nếu thiếu thì hỏi rõ nghề
ngay bây giờ, KHÔNG đoán nghề từ skills họ dùng (đã từng sinh bot tên
theo tên học viên vì đoán sai). Nếu đã có bot (`GET /api/bots` →
`active` không null) thì BỎ QUA hoàn toàn giai đoạn này — không tạo
bot thứ hai.

1. `GET /api/bots` → đọc `templates` (các nghề có sẵn: marketing, sales,
   office, content) — nhớ kèm `?token=` hoặc header `X-Bridge-Token`.
2. Chọn template khớp `role` học viên đã nói. Không cái nào hợp → bỏ
   qua, trợ lý chung vẫn đủ dùng.
3. Hỏi học viên một câu: *"Đặt tên cho trợ lý nhé — ví dụ `<suggested_bot_name>`,
   bạn thích tên gì?"* (họ không trả lời thì dùng luôn tên gợi ý).
4. `POST /api/bot` hai lần:
   - `{action:"create", name, role:<id template>, avatar, skills, needs,
     recipes, instructions:<instructions theo ngôn ngữ>}`
   - `{action:"activate", id:<id vừa tạo>}` — bridge tự cài skill còn
     thiếu và ghi `workspace/bot.md`.
5. Báo học viên: *"Bộ công cụ của bạn dùng với trợ lý <tên> vừa tạo —
   từ giờ bạn nhắn cho <tên> là được."*

Đừng tự đặt tên hay tự chọn nghề nếu chưa hỏi — tên trợ lý là chuyện cá
nhân. `needs` của bot chỉ là gợi ý kết nối, không bắt học viên nối ngay.

Cuối cùng, nhắn cho học viên (giọng vui, ngắn):

- Công cụ của bạn xong rồi — X mục, đúng các việc bạn kể; mục đầu đã
  chạy thật trên máy bạn.
- Mở trang web công cụ (refresh portal) để xem: mỗi mục có hướng dẫn
  từng bước — bấm vào là làm theo được ngay.
- Kẹt chỗ nào quay lại chat hỏi mình — hoặc gõ `/huong-dan` để mình dẫn
  từng bước ngay trong chat.

## Nếu học viên quay lại sau (đã có learner.json / manifest)

Đừng phỏng vấn lại từ đầu. Đọc `workspace/learner.json` trước:

- Có pain `status:"heard"|"approved"` chưa build → đề xuất làm tiếp
  đúng việc đó: *"lần trước bạn kể việc X mình chưa kịp làm công cụ —
  làm luôn bây giờ nhé?"*
- Có pain `built` chưa `ran` → mời chạy walkthrough trước.
- Tất cả `ran` rồi → hỏi họ muốn thêm công cụ mới cho việc gì, rồi
  quay lại nhịp xen kẽ Giai đoạn 3 cho nỗi đau mới (cập nhật
  `learner.json` tiếp, không ghi đè entry cũ).
