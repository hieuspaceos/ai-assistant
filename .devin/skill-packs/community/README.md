# community — skill do cộng đồng học viên góp, đã qua curate

Mỗi folder con = một skill (`SKILL.md` bắt buộc). Luật vào kho:

- Chỉ nhận skill học viên/agent tự sinh gửi về (qua `/gom-skill`) sau
  khi chủ kho review — không nhận PR tự động.
- `name` trong frontmatter trùng tên folder, charset `a-z0-9-`, không
  trùng tên với pack `vi`/`en` (tên là namespace duy nhất trong
  `.devin/skills/`) — trùng thì đổi tên khi curate.
- Không chứa secret, path máy cá nhân, tên học viên thật.
- Merge xuống máy học viên: lần đầu qua `/api/setup`, bổ sung sau
  update qua `POST /api/skills-sync` — cả hai chỉ THÊM, không đè.
