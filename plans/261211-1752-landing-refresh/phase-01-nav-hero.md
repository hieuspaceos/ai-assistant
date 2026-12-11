# Phase 1 — Nav sương + hero entrance + đảo sống

## Masthead → sticky frosted (`style.css`)

```css
.masthead { position: sticky; top: 0; z-index: var(--z-sticky-nav);
  padding-block: var(--space-sm);
  background: color-mix(in oklab, var(--color-paper) 72%, transparent);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  border-bottom: var(--rule-hair) solid color-mix(in oklab, var(--color-ink) 8%, transparent); }
```

- `.masthead` hiện là `.container` (max-width + padding) → tách: header
  full-bleed `position:sticky`, bên trong giữ layout flex hiện có —
  đổi HTML: `<header class="masthead"><div class="masthead__in container">…`.
- Link giữ size `text-sm`; thêm pill CTA bên phải: `<a class="nav-cta"
  href="#tai">Tải về</a>` — `border-radius:999px; background:accent;
  color:accent-ink; padding:6px 14px; font-size:text-sm; font-weight:600`.
- `scroll-padding-top` trong base.css: `--space-3xl` (96px) → đổi
  thành `calc(64px + var(--space-lg))` cho nav ~64px — anchor `#xem`
  không bị nav che.
- Mobile wrap hiện có (`@media 40rem`) giữ nguyên — sticky vẫn ok khi
  wrap 2 dòng; test lại.

## Eyebrow + hero entrance staggered

- HTML: thêm `<p class="eyebrow">Trợ lý AI — chạy trong máy bạn</p>`
  trên h1.
- CSS:
```css
.eyebrow { margin: 0 0 var(--space-sm); font-size: var(--text-lg);
  font-weight: 600; letter-spacing: -0.01em; color: var(--color-accent); }
.ld { animation: ldUp 1.1s var(--ease-out) both;
  animation-delay: var(--d, 0s); }
@keyframes ldUp { from { opacity: 0; transform: translateY(28px); }
  to { opacity: 1; transform: none; } }
```
- Áp class `ld` + inline `style="--d:.05s"`: eyebrow .05 → h1 .15 →
  lead .3 → actions .4 → note .5 → mapwell .55. Bỏ `.settle` (bị ld
  thay — xoá class, giữ keyframe không dùng hoặc xoá luôn).
- `h1` bump nhẹ: `--text-display` max 5.25rem → giữ; ciiboard 96px
  chỉ là tham chiếu — đừng phóng quá vì copy mình dài hơn.

## Đảo sống — `.islpill` trong mapwell

Markup (trong `.mapwell`, trước `.mapscroll`, `aria-hidden="true"`):

```html
<div class="islpill" aria-hidden="true">
  <span class="islpill__dot"></span>
  <span class="islpill__txt">Trợ lý · đang rảnh</span>
  <span class="islpill__act" hidden>
    <b>Duyệt</b><i>Để sau</i>
  </span>
</div>
```

- `.mapwell` thêm `position: relative` (hiện chưa có → `data-slot`
  đã relative nhưng mapwell không phải data-slot — thêm tay).
- `.islpill`: `position:absolute; top:var(--space-sm); left:50%;
  transform:translateX(-50%); z-index:var(--z-raised); width:17em;
  height:3.6em; border-radius:2em; background:var(--color-island);
  color:var(--color-island-ink); display:flex; align-items:center;
  gap:.6em; padding:0 1.4em; box-shadow:0 .8em 2.4em -.6em
  rgb(0 0 0 / .5); overflow:hidden` — tokens mới trong tokens.css:
```css
--color-island: oklch(18% 0.012 155);       /* pill đen ngả teal */
--color-island-ink: oklch(96% 0.008 155);
--color-island-mut: oklch(68% 0.012 155);
```
- `.islpill__dot`: chấm 8px `var(--color-accent)` — state "working"
  pulse (`@keyframes islpulse`), "done" đổi success.
- `.islpill__act`: hai chip mini — `b` accent bg, `i` outline — chỉ
  hiện state "awaiting" (unhide qua JS).
- Chu kỳ (inline script cuối file, ~25 dòng): mảng states
  `[{t:'Trợ lý · đang rảnh',m:'idle'},{t:'đang đọc Zalo…',m:'work'},
  {t:'cập nhật Sheet — xin phép?',m:'await'},{t:'đã xong — sheet đã cập
  nhật',m:'done'}]`, đổi mỗi 2.6s, transition `.islpill__txt` fade/slide
  (opacity+translateY qua `.is-swap` class 150ms), `prefers-reduced-motion`
  → hiện state đầu, không loop (`matchMedia` check trước khi setInterval).
- Map node trên cùng (File&folder/Trình duyệt ở y=20-76) sẽ bị che một
  phần trên desktop — pill nằm TRÊN map (z cao hơn): chấp nhận che phần
  đỉnh (đúng ý "đảo nổi trên màn hình"), nhưng map scroll-x nên không
  mất nội dung. Mobile (<40rem): pill `position:static; width:100%;
  margin-bottom:var(--space-md)` — nằm trên map, không che.

## Test tay

- Nav: cuộn xuống → nav dính trên, nền mờ thấy nội dung qua; bấm
  `#xem` → section không bị che.
- Entrance: hard reload → 6 phần tử lần lượt trồi lên (không flash).
- Pill: 4 states quay vòng ~10s/lượt; DevTools emulate
  reduced-motion → đứng state đầu.
- Mobile 375px: pill nằm trên map, map kéo ngang được.
