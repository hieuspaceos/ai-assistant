# Phase 03 — Test: xoá parity suite, gỡ nhánh ps1, rewrite CI S4

## Lý do

Hạ tầng test parity tốn ~540 dòng riêng + nhánh ps1 rải trong ~15
file test — mỗi test mới đều phải viết/duyệt hai lần. Bỏ parity phải
bỏ luôn chi phí này, không chỉ xoá 3 file.

## Thay đổi

- `git rm tests/test-parity.py tests/test-deny-parity.py
  tests/test-ps1-behavior.py`.
- **Gỡ nhánh ps1** trong: `test-bridges.py` (5 hit), `test-consent-
  flow.py` (6), `test-content-guard.py` (7), `test-fleet.py` (7),
  `test-gates.py` (5), `test-org-rules.py` (5), `test-distribution.py`
  (2), `test-consent-chain.py`, `test-approval-bind.py`,
  `test-habit.py`, `test-standing.py`, `test-task-grant.py`,
  `test-task-source.py`, `test-trust-tier.py`,
  `test-permissions-schema.py`. Pattern dự kiến: parametrize/fixture
  chọn `chat-bridge.ps1` khi `os.name == 'nt'` — bỏ nhánh đó, giữ
  nhánh `.py`. File nào chỉ test tồn-tại-file ps1 → xoá test đó.
- **Giữ** `test-agent-spawn.ps1` + `fixtures/fakebrain-sleep.ps1`
  (test AgentSpawn cross-user — tính năng thật của
  `setup-agent-user.ps1`).
- **`.github/workflows/build.yml` job S4** rewrite:
  - `lint .ps1` (dòng ~44-47): giữ, nhưng giờ chỉ còn lint
    term-gate/setup-agent-user/deploy — tự nhiên đúng vì lint quét
    `tools,deploy -Filter *.ps1`.
  - `setup-agent-user.ps1` + `test-agent-spawn.ps1` (:58, :69): giữ.
  - `ps1 behavioral parity` (:70-74 chạy test-ps1-behavior.py): XOÁ.
  - Step e2e `chat-bridge.ps1` nếu có trong S4 → đổi sang `.py` qua
    `python\python.exe` hoặc xoá (e2e .py đã có nhánh khác).

## Chống hồi quy

- Sau khi gỡ nhánh: `git grep -ln "ps1" tests/` chỉ còn
  `test-agent-spawn.ps1` + fixture + (có thể) docstring.
- CI windows job phải còn lint .ps1 — 3 file giữ-lại vẫn là attack
  surface (term-gate đứng trước não).
- Không xoá chung mọi hit "ps1" trong test — vài test kiểm deny-list
  có literal `powershell`/`ps1` trong dữ liệu, đó là data không phải
  parity.

## Test

- Full suite trên macOS xanh (entry point test hiện hữu của repo).
- CI xanh: linux/mac job không đổi; windows job xanh với S4 mới.
