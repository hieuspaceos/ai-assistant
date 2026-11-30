# Spike 00 — findings (30-11, Brave/Chromium trên macOS, CDP thô)

Môi trường: Brave Browser + `--remote-debugging-port`, temp profile,
CDP trực tiếp bằng websocket-client (không qua extension — cùng tầng
`chrome.debugger` bọc). Cửa sổ "agent" đặt trùng rect với cửa sổ "user"
đang active → agent window **occluded thật** (native occlusion).

## 00a — CDP input trên tab nền: **PASS**

- `Emulation.setFocusEmulationEnabled{enabled:true}` +
  `Input.dispatchMouseEvent` + `Input.insertText` → `contenteditable`
  (kiểu Zalo `#richInput`) nhận "Xin chào nền" + `char` event, ô
  `document.activeElement` đúng, KHÔNG cần activate tab.
- `<input>` thường cũng nhận `insertText`.
- Chưa test trực tiếp Zalo Web / Sheets (cần login thật — giữ cho gate
  e2e), nhưng câu hỏi platform "CDP input có vào được tab nền không"
  đã trả lời: **có**.

## 00b — Screenshot tab nền: **PASS**

`Page.captureScreenshot{format:'png',fromSurface:true}` trên tab occluded
→ PNG 1800×1238 đúng nội dung trang (không đen/rỗng). Kích thước file
nhỏ chỉ vì trang test chủ yếu nền trắng.

## 00c — Window không focus: **chưa test (manual)**

`windows.create{focused:false}` là extension API — cần extension load
sẵn mới thử được; không mô phỏng qua raw CDP. Rủi ro thấp (hành vi
`focused:false`/`windows.update` đã là API chuẩn Chrome) — kiểm tay khi
phase-01 có extension chạy. Nhớ test cả Win11 VM vì một số Windows
raise window khi `tabs.update(active)`.

## 00d — Coverage nút nền (UIA/AX): **chưa test (cần môi trường)**

- Windows: cần Win11 VM (UTM) + `uiautomation` — làm khi có session VM.
- macOS: máy này chưa có `pyobjc`; và AX API đòi quyền Accessibility
  cho process gọi (user phải cấp trong System Settings) — không tự
  động được. Ghi chú cho phase-02: uia-bridge trên mac cần hướng dẫn
  cấp quyền Accessibility lần đầu.

## 00e — Throttling tab nền (A1): **XÁC NHẬN — throttle thật, và rất mạnh**

Trên tab trong cửa sổ **occluded**:

| Chỉ số | Kết quả |
|---|---|
| `requestAnimationFrame` | **0 tick/4s** — dừng hẳn |
| `setInterval(50ms)` | **~1 tick/s** (clamp) |
| `Page.setWebLifecycleState{state:'active'}` | **KHÔNG cứu được** — rAF vẫn 0 |
| Scroll → list nạp item (scroll listener sync) | **hoạt động** (8→28 items) |
| DOM click/type/screenshot | **hoạt động** (00a/00b) |

Kết luận: thao tác agent cần (DOM event, CDP input, capture, scroll
programmatic) **không bị ảnh hưởng** vì không dựa rAF/timer. Rủi ro
còn lại: logic CỦA TRANG chạy bằng rAF/timer (virtualized list render
bằng rAF, polling nội bộ của app) sẽ chậm/đứng trong cửa sổ occluded.

### Mitigation cho phase-01 (chọn 1, test tay khi e2e)

1. **Giữ cửa sổ agent lộ một dải nhỏ** (vài chục px mép màn hình) —
   Chrome chỉ throttle khi occluded kín; một dải lộ ra vẫn tính visible.
2. Đặt cửa sổ agent trên **Space/desktop riêng** — cần verify còn
   throttle không (macOS coi window trên Space khác là occluded hay
   không — chưa đo được tự động).
3. Flag `--disable-backgrounding-occluded-windows` chỉ dùng được khi
   trợ lý tự launch Chrome — không áp được cho Chrome user đang chạy.
   Ghi nhận, không dùng.

Khuyến nghị: **mặc định (1) — lộ một dải ~80px**; document trong
agent-home.html + AGENTS.md.

## Go/No-Go

**GO** — premise chính chứng minh được trên môi trường thật:

- t* nền không cần activate (00a), screenshot nền được (00b) → cửa sổ
  agent + silent `t*`/`screenshot` khả thi đúng thiết kế.
- Throttle (00e) là constraint thiết kế, không phải blocker — mitigated
  bằng "lộ một dải".

Còn lại cho e2e/manual khi phase-01 có build thật: 00c window focus,
00d UIA coverage, Zalo/Sheets thật trên cửa sổ agent.

Script spike giữ ở `/tmp/silent-spike/` (không commit — dùng lại được:
`spike.py` = 00a/b + scroll, `throttle.py` = 00e timer/rAF).
