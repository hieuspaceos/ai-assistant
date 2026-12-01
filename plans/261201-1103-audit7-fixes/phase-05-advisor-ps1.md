# Phase 05 — Advisor lane `.ps1`: warn tường minh (port = quyết trong phase)

## Lý do

`.py` có advisor lane đầy đủ (chat-bridge.py :2020+): `brain.json`
khai `advisor {cmd,args,timeout}` → spawn Acp não-phụ read-only soi
card xin quyền trước khi hiện cho học viên, verdict ghi vào audit
row (`rec.get("advisor")`).

`.ps1` chỉ giữ field `advisor` khi rewrite `brain.json` (:3398) —
**không spawn, không warn**. Học viên/cty trên Windows cấu hình
advisor theo tài liệu `.py` thì tính năng mất im lặng — kiểu lỗi tệ
nhất vì hệ thống trông "chạy bình thường".

## Thiết kế

**v1 (mặc định phase này) — warn, không port:**

- `Start-Brain` (`.ps1` :996) sau khi `Get-Brain` (:158 — bản ps1 của
  `load_brain`) trả brain hợp lệ: nếu `$brain.advisor` tồn tại →
  `Push-Event warn` **một lần mỗi boot** (flag `$script:AdvisorWarned`):
  *"não phụ advisor chưa hỗ trợ trên Windows — card xin phép vẫn hiện
  bình thường, không có bước soi trước"*.
- `Write-ConsentAudit` `.ps1` (:285) hiện có **9 tham số, không cột
  advisor** (`.py` có `advisor=None` :312 + `row["advisor"]` :326) —
  thêm `$row.advisor = "unsupported"` conditional vào ordered-dict
  khi config tồn tại — audit row không im lặng về lane vắng. Đây
  cũng là một drift schema nhỏ giữa hai audit writer — ghi vào bộ
  static-check ph-04.
- Docs: `docs/` chỗ mô tả advisor ghi rõ "chỉ .py/macOS-Linux".

**Port đầy đủ (chỉ làm nếu owner quyết trong phase):** mirror
`AdvisorAcp` — spawn process não phụ, handshake `initialize` +
`session/new`, chặn `session/request_permission` trả error
"advisor read-only" (parity `.py` :2066), `_advisor_ask` nhét verdict
vào audit + why card. Effort M — chỉ đáng nếu advisor thật sự được
cấu hình/dùng (hiện `brain.json` mặc định không có field).

## Thay đổi

### `tools/chat-bridge.ps1`

- `$script:AdvisorWarned = $false` + block warn trong `Start-Brain`
  sau load brain thành công.
- `Write-ConsentAudit` call-site của card perm: thêm advisor-marker
  `"unsupported"` khi `$brain.advisor` tồn tại (nếu signature audit
  ps1 có cột tương đương — kiểm trước khi sửa).
- (Nếu port) `$script:AdvisorProc` + `Advisor-Ask` mirror `.py`.

### `docs/`

- Ghi "advisor: chỉ bridge .py" ở file mô tả consent/advisor hiện có.

## Bẫy đã biết

- Warn **một lần mỗi boot**, không spam mỗi card — flag module-level.
- Không reject brain có advisor — chỉ warn (advisor là optional lane,
  não chính vẫn chạy).
- Static parity check ph-04 phải chấp nhận CẢ HAI trạng thái hợp lệ:
  warn-event tồn tại **hoặc** advisor lane thật — đừng viết check
  chỉ pass khi port xong (warn v1 là trạng thái khai-tường-minh hợp
  lệ).
- Nếu port: advisor process KHÔNG được hưởng `request_permission`
  (parity .py — advisor read-only), kill cùng `Stop-Brain`, không
  giữ sống khi brain chính đổi.

## Test

- Static (ph-04): `.ps1` chứa warn-string advisor hoặc
  `Advisor-Ask`/spawn lane.
- pwsh-gated (nếu có): fake `brain.json` có `advisor` → poll events
  thấy `t:"warn"` chứa "advisor".
- `.py` không đổi — `test-advisor.py` hiện hữu phải xanh nguyên.
