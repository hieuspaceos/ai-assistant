# Phase 2 — Reveal-on-scroll + card lift + spring token

## Tokens (`tokens.css`)

```css
--ease-spring: cubic-bezier(0.3, 1.08, 0.5, 1);
--shadow-lift: 0 22px 50px -24px oklch(20% 0.02 155 / 0.25);
--dur-reveal: 1.05s;
```

## Progressive-enhancement flag (`index.html` `<head>`)

```html
<script>document.documentElement.classList.add('js')</script>
```

Đặt trước stylesheet hoặc ngay đầu body — chống FOUC ẩn: `.rv` chỉ
áp khi `html.js` có.

## Reveal system (`style.css` + inline script)

```css
.js .rv { opacity: 0; }
.js .rv.is-in { animation: rvUp var(--dur-reveal) var(--ease-out)
  var(--rd, 0s) backwards; }
@keyframes rvUp { from { opacity: 0; transform: translateY(26px); }
  to { opacity: 1; transform: none; } }
```

Observer (thêm vào inline script cuối index.html):

```js
const rvs = document.querySelectorAll('.rv');
if ('IntersectionObserver' in window) {
  const io = new IntersectionObserver((es, o) => es.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add('is-in'); o.unobserve(e.target); }
  }), { threshold: 0.15, rootMargin: '0px 0px -8% 0px' });
  rvs.forEach(el => io.observe(el));
} else { rvs.forEach(el => el.classList.add('is-in')); }
```

- `unobserve` (không disconnect) — nhiều phần tử cùng observer.
- Threshold 0.15 + rootMargin -8%: bắn trước khi vào hẳn viewport
  (cảm giác "đón" như ciiboard).

## Áp `.rv` + `--rd` (HTML)

| Chỗ | Class/đối tượng | Delay |
|---|---|---|
| `#vong-quay` | `.headblock` → rv; `.story` → rv --rd:.1s | |
| `#xem` | headblock, `.switcher-tabs` (.08s), `#p1/p2/p3 .shot` (.15s) | |
| `#cho-cty` | headblock, tabs, `.story__frame` mỗi panel (.15s), `.plugs .plug` stagger `.1+.08n`, `.cty-tech`, `.cty-contact` | |
| `#hoi` | `.faq__grid > div` (cột trái) + `.botdance` (.15s); `details` KHÔNG rv (open-state animation rườm — giữ yên) | |
| `#tai` | `.close__center` → rv | |
| `.hero` | KHÔNG rv — đã có `ld` entrance | |

Stagger `.plug`: `style="--rd:calc(var(--i)*80ms)"` hoặc tay `.05/.13/.21/.29s` —
chọn tay, rõ hơn.

## Card lift

```css
.plug, .shot, .fstat, .cty-form {
  transition: transform var(--dur-short) var(--ease-spring),
              box-shadow var(--dur-short) var(--ease-out); }
.plug:hover, .shot:hover, .fstat:hover {
  transform: translateY(-4px);
  box-shadow: var(--shadow-lift); }
```

- `.shot` hiện dùng `outline` — thêm `box-shadow` trên hover không
  xung đột (outline giữ).
- `.cty-form` KHÔNG lift (form — hover-lift trên form cảm giác kỳ);
  chỉ giữ transition nếu có.
- `.btn` nâng nhẹ: thêm `transform` vào transition + `:active
  translateY(1px)` đã có — đổi `:hover` primary thêm
  `transform: translateY(-1px)` (spring) cho cảm giác nảy ciiboard.

## Test tay

- JS tắt (DevTools): trang hiện đầy đủ — không khối trắng.
- Scroll chậm: mỗi cụm trồi lên trước khi tới mép dưới ~10%.
- Hover card: nảy -4px, bóng mềm, nhả về bật nhẹ (spring).
- reduced-motion: reveal gần-như-tức-thì (base.css ép 0.01ms —
  vẫn cần `.is-in` được observer thêm → verify observer chạy khi
  reduced-motion; nó chạy vì là JS không phải animation).
