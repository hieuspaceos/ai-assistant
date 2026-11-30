# Phase 04 — Rule `justification` + `match`/`not_match` tự-test lúc load

## Lý do

Rule hiện nằm ở `tools/cmd_deny.py` (deny patterns) +
`.devin/rules.local.md` (luật công ty). Hai thiếu sót so với Codex
`execpolicy`:

1. **Không có lý-do-đi-kèm** — consent card/deny message phải tự
   sinh chữ giải thích cho người không đọc được lệnh. Execpolicy
   bắt mỗi rule khai `justification="..."` → card hiện sẵn câu
   ELI10 ("lệnh này xoá file ngoài thư mục được phép").
2. **Rule không tự-test** — execpolicy `match=[...]`/`not_match=[...]`
   là unit-test của chính rule, validate **lúc load**: công ty
   viết rule sai pattern thì biết ngay, không đợi vấp thật.

## Thay đổi

- `tools/cmd_deny.py`: rule schema thêm `why` (bắt buộc) +
  optional `match`/`not_match` lists; loader chạy ví dụ qua
  matcher ngay khi init → rule fail-self-test thì báo lỗi
  file+dòng, không âm thầm ignore.
- Rules loader cho `rules.local.md` (hoặc file rule mới
  `.devin/rules/*.json`): cùng schema — để pack công ty viết
  rule kèm justification hiện trong consent card.
- Portal consent card: hiện `why` dưới tên hành động.

## Test

- Rule deny `rm -rf ~` khai `not_match=["rm file.txt"]` và
  `match=["rm -rf ~"]` → load pass; viết sai pattern → load
  fail chỉ rõ ví dụ nào gãy.
- Consent card cho lệnh bị gate hiện câu `why` tiếng Việt.
- Rule thiếu `why` → loader cảnh báo (bắt buộc cho rule mới,
  warn cho rule legacy).
