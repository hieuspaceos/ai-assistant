# Phase 3 — Cửa sổ đảo luôn-on-top (Windows-first), opt-in

`web/island.html` thành một "viên thuốc" nổi mép trên màn hình — đúng
hình ảnh ciiboard nhưng nội dung là state bridge. Mặc định TẮT; bật
trong Cài đặt.

## Kiến trúc — tách rõ vai trò

```
launcher/tray ──spawn──▶ msedge --app=http://127.0.0.1:8080/web/island.html?token=…
                              │  (cửa sổ không chrome, có taskbar entry riêng)
ctypes helper ──▶ FindWindow(title) → SetWindowPos(HWND_TOPMOST) + MoveWindow(mép trên)
island.html   ──▶ nội dung HTML (đã xong ph-01); tự thu-gọn khi idle
```

Native code chỉ lo **định vị + topmost** — render vẫn HTML, không
webview control, không dep mới.

## Bật/tắt — `config.json` + Cài đặt

- `workspace/config.json` thêm `island: false` (default) — onboarding
  không hỏi thêm (giữ flow gọn); toggle trong panel Cài đặt
  (`web/app.js` + `POST /api/config` đã có).
- Khi bật: launcher (`tools/launcher.py` hoặc `win_integrate.py`
  helper `start_island()`) spawn Edge; khi tắt hoặc app Thoát → kill
  theo PID đã track (ghi `.devin/island.pid` hoặc giữ trong
  `win-integrate.json` STATE_FILE hiện có).

## Spawn — Windows

- Đường Edge: `msedge.exe` nằm sẵn `Program Files (x86)\Microsoft\Edge\
  Application\` — probe `shutil.which("msedge")` → fallback
  `chrome` → không có cả hai thì nút toggle báo "cần Edge hoặc
  Chrome" (không cài hộ).
- Args: `--app=<url> --window-size=340,120 --window-position=<x>,0`
  (x = mép phải màn hình chính — `GetSystemMetrics SM_CXSCREEN`).
- Tìm HWND sau spawn: `EnumWindows` + `GetWindowTextW` khớp title
  (đặt `<title>Trợ Lý AI — đảo</title>` cố định trong island.html để
  khớp duy nhất) → `SetWindowPos(hwnd, HWND_TOPMOST, …)` +
  `MoveWindow` về mép trên, chiều cao theo trạng thái.
- Poll HWND một lần sau spawn (chờ tối đa ~5s); mất cửa sổ (user đóng)
  → trạng thái "đảo tắt tạm", menu tray "Mở đảo" mở lại.

## Thu gọn / kéo

- v1: island.html tự co chiều cao nội dung; cửa sổ giữ nguyên
  (340×~140 idle / ~220 awaiting) — resize cửa sổ theo nội dung cần
  postMessage/quay lại `MoveWindow` từ một poller nhỏ trong helper
  (đọc state endpoint, 2 kích thước cố định — KHÔNG free-size).
- Kéo đảo sang ngang: giữ `WS_EX_TOPMOST` + cho kéo title-bar
  (Edge --app vẫn có thanh tiêu đề nhỏ); lưu toạ độ vào
  `win-integrate.json` để lần sau mở đúng chỗ.
- Không làm: auto-hide khi app toàn màn hình (v2 — cần hook
  foreground window, nặng).

## macOS — giới hạn phase này

- `NATIVE_GATE` → đảo mac chỉ hiển thị + nút "Mở portal" (ph-04 chi
  tiết). Cửa sổ: `open -na "Google Chrome" --args --app=<url>`
  không topmost được bằng cách tương tự (AX-level float cần app
  bundle) → v1 mac chỉ có island.html trong tab + native dialog.
  Ghi rõ trong docs để không hứa quá.

## Test

- Unit: `find_island_hwnd` mock EnumWindows; `state_to_size` map 2
  mức; arg-builder spawn.
- Tay trên VM Win11: bật toggle → cửa sổ nổi mép trên, không chiếm
  focus (Edge --app mặc định focus 1 lần khi mở — chấp nhận lần đầu);
  đổi Cài đặt tắt → đóng; đóng cửa sổ tay → toggle bật lại mở được.
- Kiểm không chiếm chuột: cửa sổ chỉ đọc, không `SetFocus` — click
  vào đảo mới focus (đúng hành vi muốn).

## Không làm trong phase này

- Equalizer/theme/skin, đảo đổi hình theo nhạc — không liên quan.
- Đa màn hình (luôn màn hình chính v1).
- Snap mép dọc/trái-phải tùy chọn — cố định mép trên giữa-phải.
