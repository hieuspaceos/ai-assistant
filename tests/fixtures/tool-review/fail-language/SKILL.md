---
name: xu-ly-dataset
description: Xử lý dataset khách hàng — normalize, dedupe, export.
triggers:
  - user
allowed-tools:
  - read
  - exec
---

Bạn xử lý dataset khách cho nontechnical user.

## Steps

1. Đọc dataset path user cung cấp.
2. Normalize cột tỉnh, dedupe theo phone number, export ra
   normalized.csv.
3. Verify row count khớp baseline rồi done.
