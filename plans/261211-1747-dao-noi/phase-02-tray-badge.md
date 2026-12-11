# Phase 2 — Badge khay: icon đổi khi có card chờ + menu "Mở đảo"

`tools/tray.py` (pythonw + ctypes Shell_NotifyIconW) hiện là icon tĩnh
Mở/Khởi động lại/Thoát. Phase này cho nó biết "có việc chờ học viên" —
rẻ nhất để hết cảnh card TTL 10 phút hết hạn vì không ai nhìn tab portal.

## Luồng dữ liệu

- Tray là process riêng → poll `GET http://127.0.0.1:7682/api/agent-state`
  (endpoint phase 1) mỗi **5s**, kèm `X-Bridge-Token` đọc từ
  `.devin/bridge.token` (y luật bridge-token của AGENTS.md).
- Chỉ parse 2 field: `state` + `pending[].length` → đổi icon.
- Bridge chưa lên (app đang khởi động) → timeout ngắn 1.5s, icon
  bình thường, không crash, không spam log.

## Icon — 3 trạng thái

- Icon khay dùng `troly.ico` trong `web/` qua `LoadImageW` (đã có sẵn
  path trong tray.py — kiểm lại đúng file icon hiện dùng).
- Cần 2 biến thể: thường + "chờ" (chấm cam góc). **Không nhờ asset
  ngoài**: vẽ chấm lên icon trong memory — `GetDC` + `Ellipse` +
  `BitBlt` qua ctypes, hoặc chuẩn bị `troly-wait.ico` build sẵn trong
  `web/` (chọn cách file sẵn — ctypes vẽ bitmap dễ sai DPI; một file
  .ico thêm vào repo rẻ hơn).
- `busy` (não đang chạy, chưa chờ) → icon thường (không nhiễu);
  `awaiting` → icon chờ + nhấp nháy chậm (toggle NIM_MODIFY 1s/lần,
  tối đa 60s rồi dừng nhấp — nhấp mãi là anti-pattern Windows).
- Tooltip (`szTip`) đổi: "Trợ Lý AI — đang chờ bạn duyệt 1 việc".

## Menu chuột phải

- Thêm mục **"Mở đảo"** trên "Mở": `os.startfile(portal_island_url)`
  → URL `http://127.0.0.1:8080/web/island.html?token=<t>` — token lấy
  qua file (tray đọc được, process local).
- Khi `awaiting` → menu mặc định double-click (IDM_OPEN) đổi hành vi:
  mở thẳng đảo thay vì portal index.

## Vòng đời

- Poll chỉ chạy khi `state` thay đổi mới NIM_MODIFY — không gọi icon
  API liên tục.
- Thoát: thread poll daemon + `WM_DESTROY` dừng — tray hiện đã có
  vòng message loop, poll gắn vào `time.sleep` thread gửi `WM_APP`
  custom về hidden window (không đụng ctypes từ thread phụ — chỉ gửi
  message, GUI thread tự NIM_MODIFY).

## Test

- Unit (non-Windows): tách hàm `state_to_icon(payload) -> icon|tip`
  thuần → test mapping 3 trạng thái + bridge-down.
- Tay trên VM Win11 (sau win-firstclass gate): tạo card perm → icon
  đổi + tooltip đúng; duyệt trong portal → icon về thường; kill
  bridge → icon thường, tray sống.
- Đếm handle: `GetGuiResources` trước/sau 5 phút poll — không rò icon
  (DeleteObject sau BitBlt/LoadImage reuse).

## Không làm trong phase này

- Cửa sổ đảo on-top — "Mở đảo" chỉ mở trong browser mặc định.
- OS toast khi có card mới — `silent-worker` ph-03 có `/api/notify`;
  nếu phase đó xong trước thì tray chỉ badge, toast do notify lo.
