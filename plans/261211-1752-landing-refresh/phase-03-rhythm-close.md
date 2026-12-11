# Phase 3 — Nhịp section + eyebrow mọi headblock + close band

## Nhịp xám xen kẽ (`sec--gray`)

- `.sec--gray { background: var(--color-paper-2); }` — áp vào `#xem`
  (giữa storyband tối và ctyband accent-soft → đổi nhịp mắt) và `#hoi`
  (trước close band).
- `.storyband` (accent-2 tối) + `.ctyband` (accent-soft) giữ nguyên —
  nhịp cuối: xem(gray) → cty(soft) → hoi(gray) → tai(close band).
- Chú ý `#xem` hiện là `.container` — full-bleed gray cần tách giống
  masthead: `<section class="section sec--gray"><div class="container">…`
  cho `#xem` và `#hoi`.

## Eyebrow mọi headblock

Mỗi `.headblock` thêm một dòng eyebrow (copy ngắn, accent):

| Section | Eyebrow |
|---|---|
| `#vong-quay` | Cách trợ lý học |
| `#xem` | Quay thật |
| `#cho-cty` | Cho công ty |
| `#hoi` | Hỏi đáp |
| `#tai` | Bắt đầu |

- `.storyband .eyebrow` (nền tối): `color: oklch(82% 0.08 155)` —
  sáng hơn accent-2 để đủ tương phản.
- `.ctyband .eyebrow` (nền accent-soft): `color: var(--color-accent-2)`
  — đậm hơn accent trên nền nhạt.
- `.eyebrow--sm`: variant cho section (text-md thay text-lg) nếu
  eyebrow to quá trên h2 section — quyết khi so mắt; mặc định dùng
  text-md 600 cho section, text-lg cho hero.

## Close band (`#tai`)

```css
.close-band { background: linear-gradient(180deg, var(--color-paper),
  var(--color-accent-soft)); text-align: center; }
.close-band h2 { font-size: var(--text-display-s); max-width: none; }
```

- Đổi h2 "Tải về. Mở. Học." → giữ copy (đừng đổi content vô cớ —
  chỉ nhịp). Thêm eyebrow "Bắt đầu" phía trên.
- `.close__actions` giữ; `.hero__note` giữ — chỉ restyle container.
- Colophon giữ nguyên.

## Polish phụ

- `.faq details p` thêm `animation: faqIn .3s var(--ease-out)` — fade
  nội dung khi mở (`from{opacity:0}`); marker `+` → `−` đã có.
- `.switcher-tab` transition thêm transform; tab active đổi
  `transform: scale(1.03)`? — thử, bỏ nếu gượng.
- Links `.masthead__side a` underline offset mượt hơn:
  `text-underline-offset: .22em`.

## Test tay — pass so mắt toàn trang

- Cuộn đầu→cuối: nhịp nền trắng/xám/teal-tối/soft/xám/gradient không
  có mảng "xám dính xám" xấu.
- Eyebrow đủ tương phản trên cả 3 nền (paper, accent-2, accent-soft)
  — check WCAG AA 4.5:1 cho text nhỏ: accent(48% 0.14) trên
  paper(98.5%) ~ 5.9:1 OK; trên accent-2 (40%) cần tone sáng —
  `oklch(85% 0.09 155)` đo lại.
- `#tai` cuối: gradient mềm, CTA nổi rõ.
- Bump version: `style.css?v=16` + `story.css` không đổi (giữ v=8);
  nếu đụng story.css thì bump `?v=9`.
