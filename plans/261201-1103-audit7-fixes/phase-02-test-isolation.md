# Phase 02 — Test tự-cô-lập: test 50 restore permissions + `plan_status` default-arg

## Lý do

Hai test để lại dư chạy (test residue) — hệ quả đã verify tay:

1. **`test-bridges.py` test 50 (:1078-1081)** ghi
   `workspace/permissions.json` = grant `read-write` lên
   `os.path.dirname(wd)`. `wd` là `mkdtemp` → dirname = **cả `$TMPDIR`**.
   Không restore → mọi bridge spawn sau trên cùng `wd` (test 54,
   :1205-1208) có `_ckpt_scope` chứa `$TMPDIR` → `_checkpoint_begin`
   đồng bộ trong `/api/prompt` quét+copy cả TMPDIR (máy dev thường
   vài trăm MB / chục nghìn file) → `urlopen(timeout=8)` (:37) rớt
   → **54b/54d/54e đỏ deterministic**. CI xanh vì TMPDIR runner nhỏ —
   suite không reproducible giữa máy.
2. **`plan_status.py` default-arg binding**: `load_entries(fp=STATUS_FP)`,
   `save_entries(entries, fp=STATUS_FP)` (:38, :61) bind `STATUS_FP`
   **lúc def-time** = `plans/status.json` thật. `test-plan-status.py`
   redirect `ps.PLANS/STATUS_FP/INDEX_FP` sang temp copy (:41-43) nhưng
   `cmd_set` → `save_entries(entries)` dùng default đã bind → **vẫn
   ghi `status`+`updated` lên file repo thật** — phải revert tay sau
   mỗi lần chạy test.

## Thiết kế

Nguyên tắc: test ghi gì lên repo/TMPDIR thì phải trả về trạng thái cũ
trong `finally` — fail giữa chừng cũng không để dư.

`plan_status.py`: đổi default `fp=STATUS_FP` → `fp=None`, resolve lúc
**call-time** (`fp = fp or STATUS_FP`) — đúng idiom Python cho tham số
phụ thuộc module-global mà test monkeypatch. Call-site `cmd_set`,
`cmd_rm`, `cmd_check`, `cmd_list` không đổi signature ngoài.

## Thay đổi

### `tests/test-bridges.py`

- Test 50 (:1078): đọc `orig50 = open(permfp).read()` trước khi ghi;
  bọc `gs.build_profile(wd)` + `check(50)` trong `try/finally` restore
  — profile build là chỗ duy nhất cần grant RW (xác nhận: không dòng
  nào giữa :1082-1177 đụng permissions.json).

### `tools/plan_status.py`

- `def load_entries(fp=None): fp = fp or STATUS_FP`
- `def save_entries(entries, fp=None): fp = fp or STATUS_FP`
- `index_expect`, `plan_folders` đã đọc `INDEX_FP`/`PLANS` lúc
  call-time — không đổi.

### `tests/test-plan-status.py`

- Thêm assert chống hồi quy: `real_fp = ps.STATUS_FP` + snapshot bytes
  file thật **trước** redirect; sau block temp-copy, assert nội dung
  file thật bất biến — bắt được mọi đường ghi lách qua global còn sót.

## Bẫy đã biết

- Sau khi sửa default-arg, `cmd_set` trong test ghi **temp copy**
  (vì `STATUS_FP` đã redirect) — kỳ vọng `--check` báo lệch/sạch giữ
  nguyên nhờ copytree mang cả INDEX.md lẫn status.json. Chạy lại test
  xác nhận không đổi verdict.
- `load_entries` cũng được gọi không-arg trong `cmd_set`/`cmd_rm` —
  cả hai phải resolve call-time, không chỉ `save_entries`.
- Không "vá" bằng cách cho test chạy xong revert git — dư chạy phải
  không sinh ra ngay từ đầu.

## Test

- `python3 tests/test-bridges.py`: trên máy có `$TMPDIR` lớn, 54b/54d/
  54e xanh (trước đỏ); assert thêm: sau test 50, nội dung
  `wd/workspace/permissions.json` == `orig50`.
- `python3 tests/test-plan-status.py`: PASS + `git status --short
  plans/` sạch sau khi chạy.
