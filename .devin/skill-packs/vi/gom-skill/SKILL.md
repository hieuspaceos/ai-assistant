---
name: gom-skill
description: Gói các skill tự sinh trong .devin/skills/ thành file nén để gửi lại cho người quản kho — skill bank. Dùng khi học viên muốn chia sẻ "công thức" trợ lý vừa tạo cho đồng nghiệp khác.
triggers:
  - user
  - model
allowed-tools:
  - exec
  - read
  - ask_user_question
---

Skill hay sinh ra trên máy học viên nằm trong `.devin/skills/<tên>/`.
Để lan ra kho chung: gói thành file nén → học viên gửi cho người quản kho
(qua mail/Zalo), người quản kho merge vào `.devin/skill-packs/<lang>/`.

## Các bước

1. Liệt kê skill trong `.devin/skills/` kèm mô tả (dòng `description:`
   trong mỗi SKILL.md) → hỏi học viên chọn cái nào muốn chia sẻ
   (`ask_user_question`, multi_select — tối đa 4 lần chọn nếu nhiều).
   **Bỏ qua** các skill mặc định của hệ thống (đã có sẵn trong
   skill-packs) — chỉ gói skill MỚI sinh ra.
2. Nói trước: *"mình sẽ gói 2 skill bạn chọn vào file
   `workspace/skill-exports/skills-<ngày>.zip` để bạn gửi cho người quản
   kho. Gốc trong `.devin/skills/` không động vào. Nhé?"*
3. Gói:
   ```bash
   mkdir -p workspace/skill-exports
   cd .devin/skills && zip -r ../../workspace/skill-exports/skills-$(date +%Y%m%d).zip <skill1> <skill2>
   # Windows PowerShell:
   # Compress-Archive .devin\skills\<skill1>,.devin\skills\<skill2> workspace\skill-exports\skills-<ngày>.zip
   ```
4. Báo đường dẫn file nén + hướng dẫn gửi: *"gửi file này cho người quản
   kho (mình không tự gửi)"*.
5. Người quản kho review (không secret, không lệnh phá hoại, đúng
   format SKILL.md, `name` trùng folder + `a-z0-9-` ≤64 + không trùng
   tên pack vi/en — trùng thì đổi tên khi curate) rồi cho vào
   `.devin/skill-packs/community/<tên>/`. Skill cộng đồng tới máy học
   viên: lần đầu qua `/api/setup`, bổ sung sau update release qua
   `POST /api/skills-sync` — cả hai chỉ THÊM, không đè skill tự tạo.
   Recipes cộng đồng ghi trong `skill-packs/recipes/community.json`.

## Mode gói BOT — "chia sẻ cả trợ lý"

Ngoài skill lẻ, có thể gói một **bot** trong `workspace/bots.json`
(trợ lý có tên riêng + bộ skill nó dùng). File ra đời mở được trên máy
khác bằng mục "Nhập trợ lý" trong menu chip trợ lý.

1. Đọc `workspace/bots.json` → liệt kê `bots[]` (tên + role) → hỏi học
   viên chọn bot nào muốn chia sẻ.
2. Lấy đúng object bot đó, viết `bot.json` — chỉ các trường schema:
   `name, avatar, role, skills, needs, recipes, instructions`
   (KHÔNG kèm `id`, `triggers`).
3. Viết `README.txt` 3 dòng: bot làm gì, cần nối app nào, và câu nhắc
   "đọc lời dặn (instructions) trước khi nhập".
4. Copy từng skill trong `bot["skills"]` từ `.devin/skills/<tên>/` vào
   `skills/<tên>/` trong bundle (skill hệ thống cũng gói — file nhỏ,
   bên nhận không đè skill đang có).
5. **Lint từng skill trước khi gói**: chạy `python3 tools/skill_lint.py
   skills/<tên>/SKILL.md` cho mỗi skill sẽ xuất — FAIL thì bỏ skill đó
   ra khỏi gói và báo học viên (skill lỗi lint gửi đi = đưa lỗi sang
   máy người khác). Skill ship sẵn của app (mo-web, doc-zalo…) có thể
   fail lint do từ vựng đã-review — những skill đó vẫn cho vào gói.
6. Nén thành `workspace/skill-exports/bot-<slug>.zip` đúng layout:

   ```
   bot-hang.zip
   ├── bot.json
   ├── README.txt
   └── skills/<tên>/SKILL.md (+ file kèm)
   ```

   Dùng python `zipfile` (Windows không chắc có `zip`):
   ```bash
   python3 -c "import zipfile,glob,os
   z=zipfile.ZipFile('workspace/skill-exports/bot-<slug>.zip','w')
   z.write('bot.json'); z.write('README.txt')
   [z.write(f,os.path.relpath(f,'.')) for f in glob.glob('skills/**/*',recursive=True) if os.path.isfile(f)]
   z.close()"
   ```
   (chạy từ một folder tạm đã bung bot.json + README.txt + skills/)
7. Báo đường dẫn file — học viên tự gửi cho bạn bè, mình không tự gửi.
