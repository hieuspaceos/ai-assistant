# Phase 04 — Test: rewrite agent-spawn, gỡ nhánh ps1, sửa cả 2 job CI

## Lý do

Hạ tầng test parity tốn ~540 dòng riêng + nhánh/source-assert ps1
rải trong ~15 file test. Đồng thời `test-agent-spawn.ps1` phụ thuộc
`chat-bridge.ps1` hai lần (trích C# :38-43 + e2e spawn :193) — xoá
bridge.ps1 thì test này phải viết lại theo ctypes path mới.

**Dependency ngược:** `status.json` của `261201-1103-audit7-fixes`
có gate "CI Windows chạy test-ps1-behavior". Phase này xoá đúng
test đó → chỉ chạy sau khi audit7-fixes qua CI Windows, hoặc sửa
gate của audit7 thành "đã verify, test bị retire theo retire-ps1".

## Thay đổi

- `git rm tests/test-parity.py tests/test-deny-parity.py
  tests/test-ps1-behavior.py`.
- **Rewrite `test-agent-spawn.ps1` → `test-agent-spawn.py`**: test
  hành vi, không trích source nữa — gọi hàm spawn ctypes mới của
  chat-bridge.py/agent_spawn với `fakebrain.exe`: `pong:troly-agent`,
  deny-read/deny-write theo ACL, pipe 2 chiều, IsAlive + kill cây
  qua Job, sai mật khẩu → Error rõ. `fixtures/fakebrain-sleep.ps1`
  giữ (fixture, không phải parity) hoặc port sang .py 20 dòng — tuỳ
  tiện, ưu tiên port để tests/ sạch ps1.
- **Gỡ nhánh/source-assert ps1** trong: `test-bridges.py` (5 hit —
  gồm static-assert mở `chat-terminal.ps1` :574-583 và `chat-bridge
  .ps1` :628 — assert chuyển sang file `.py` tương ứng),
  `test-consent-flow.py` (6), `test-content-guard.py` (7),
  `test-fleet.py` (7), `test-gates.py` (5), `test-org-rules.py` (5),
  `test-distribution.py` (2 — :337 assert "≥3 file .ps1 trong
  tools/" phải đổi thành whitelist file giữ-lại), `test-consent-
  chain.py`, `test-approval-bind.py`, `test-habit.py`,
  `test-standing.py`, `test-task-grant.py`, `test-task-source.py`,
  `test-trust-tier.py`, `test-permissions-schema.py`. File nào chỉ
  test tồn-tại-file ps1 → xoá test đó.
- **`.github/workflows/build.yml`** — hai chỗ, không chỉ S4:
  - job `test` (ubuntu :15-17): bỏ `test-parity.py` +
    `test-ps1-behavior.py` khỏi `run:`.
  - job `test-windows` (S4):
    - `lint .ps1` (~:44): giữ — giờ chỉ lint term-gate/
      setup-agent-user/deploy, tự nhiên đúng.
    - `setup-agent-user.ps1` + build fakebrain: giữ.
    - `sandbox smoke test` (:69): `tests/test-agent-spawn.ps1` →
      `python tests/test-agent-spawn.py` (vẫn cần admin —
      windows-latest runner là admin sẵn).
    - `ps1 behavioral parity` (:70-74): XOÁ.
    - Cập nhật comment header S4 (:36-38): "e2e chat-bridge.py +
      fakebrain.exe".

## Chống hồi quy

- Sau khi gỡ: `git grep -ln "ps1" tests/` chỉ còn file liên-quan
  term-gate/setup-agent-user + docstring/data deny-list.
- CI windows job vẫn phải còn lint .ps1 — file giữ-lại là attack
  surface thật (term-gate đứng trước não).
- Không xoá mọi hit "ps1"/"powershell" trong test — deny-list data
  chứa literal `powershell` là data, không phải parity.
- Nếu audit7-fixes chưa qua gate CI Windows khi tới phase này:
  KHÔNG xoá test-ps1-behavior.py vội — lùi phase hoặc xin owner
  đổi gate.

## Test

- Full suite trên macOS xanh (entry test hiện hữu của repo).
- CI xanh: ubuntu `test` job bỏ 2 dòng parity; windows job xanh với
  `test-agent-spawn.py` mới (verify `pong:troly-agent` trên CI,
  không cần VM tay cho bước này).

- **DONE 01-12 (commit c326873):** test-agent-spawn.py mới (behavioral
  trên agent_spawn.spawn + e2e chat-bridge.py → pong:troly-agent);
  gỡ nhánh/source-assert ps1 trong 13 file test; xoá 3 test parity +
  fixture fakebrain-sleep.ps1 (consumer mất — khỏi port); CI 2 job
  đã vá. Full suite macOS: 24 file, 0 đỏ. CI windows sẽ verify khi
  push (main đang ahead 9 commit chưa push).
