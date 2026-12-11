---
title: "Landing refresh theo phong cách ciiboard — nav sương, entrance staggered, reveal-on-scroll, card lift, 'đảo sống' trong hero"
description: "site/ (troly.hieuspace.com) mượn NGÔN NGỮ THIẾT KẾ của ciiboard.com — không copy nội dung, màu, hay font. Giữ tokens hiện có (accent teal 155, Instrument Sans, oklch): port motion (ldUp staggered, rv reveal, spring easing), chrome (sticky frosted nav), card-lift hover, nhịp section xám, và chữ ký 'đảo sống' — pill đen trạng-thái-trợ-lý đặt trong mapwell, xem trước tính năng đảo nổi (plan dao-noi)."
status: pending
priority: P2
effort: M
branch: main
tags: [site, landing, css, motion, ux]
created: 2026-12-11
depends-on: —
---

# Landing refresh theo phong cách ciiboard

## Bối cảnh

Chủ thấy ciiboard.com "đẹp và thú vị". Audit trang họ (Next.js, Be Vietnam
Pro, Apple-style): thứ làm nó hay không phải màu/font — mà là **ngôn ngữ
chuyển động và chrome**:

| Yếu tố ciiboard | Chi tiết đo được |
|---|---|
| Nav sương sticky | `blur(20px) saturate(180%)`, nền `.72`, hairline, link 12.5px, CTA pill |
| Entrance hero | `ldUp` 1.1s `cubic-bezier(.16,1,.3,1)`, stagger `--d` .05/.15/.3s |
| Reveal scroll | `.rv` opacity:0 → `.is-in` `rvUp`, stagger `--rd` |
| Easing riêng | `--spring-soft: cubic-bezier(.3,1.08,.5,1)` — nảy nhẹ |
| Card lift | hover `translateY(-4px) scale(1.01)` + bóng `0 22px 50px -24px` |
| Nhịp section | xám `#F5F5F7` xen trắng; eyebrow accent 21px 600 trước h2 |
| Chữ ký | đảo mock SỐNG trong hero — morph, đổi nội dung theo trạng thái |
| Kết trang | band CTA lớn "Đảo đang chờ bạn" |

Site mình (`site/`) đã có nền tốt: tokens oklch + Instrument Sans, mapwell
SVG, storyband, ctyband. Thiếu: nav tĩnh không sương, entrance chỉ có
`.settle` (fade đơn), không reveal-on-scroll ngoài mapwell, card không
lift, không eyebrow, close band đơn giản.

## Quyết định thiết kế

1. **Mượn ngôn ngữ, không mượn chất liệu** — giữ accent teal + Instrument
   Sans + oklch tokens. Port: motion values (easing/duration/delay),
   chrome pattern (frosted sticky nav), hierarchy (eyebrow→h2→lead),
   nhịp section, và hình ảnh "đảo sống".
2. **Đảo sống = pill trạng thái trong mapwell** — viên thuốc đen
   (~17em × 3.6em, radius 2em — đúng tỉ lệ ciiboard) nổi mép trên
   mapwell, tự chuyển: `đang rảnh` → `đang đọc Zalo…` → `xin phép —
   cập nhật Sheet?` → `đã xong ✓`. Vừa là chữ ký thị giác, vừa xem
   trước tính năng thật (plan `dao-noi`). CSS+JS nhỏ, không video.
3. **Progressive enhancement** — `.rv` chỉ ẩn khi `html.js` (script
   thêm class sớm): tắt JS = trang hiện đầy đủ, mở JS = có motion.
   `prefers-reduced-motion` đã handle global trong base.css.
4. **Bump `style.css?v=`** mọi lần đổi CSS (luật deploy gh-pages) —
   15→16.
5. **Không đụng story.js/story.css** ngoài reveal classes — storyband
   đã có hệ animation riêng, chỉ thêm reveal vào khung.

## Phases

| # | Phase | Nội dung | Link |
|---|-------|----------|------|
| 1 | Nav + hero | Masthead sương sticky + CTA pill; eyebrow; hero `ld` stagger; đảo sống trong mapwell | [phase-01](./phase-01-nav-hero.md) |
| 2 | Reveal + lift | `html.js` + `.rv`/`rvUp` + observer + `--rd`; lift cho plug/shot/fstat; `--ease-spring` token | [phase-02](./phase-02-reveal-lift.md) |
| 3 | Nhịp + kết | `sec--gray` xen kẽ; eyebrow mọi headblock; close band lớn; polish nút | [phase-03](./phase-03-rhythm-close.md) |

Một PR/commit được — 3 phase là 3 cụm file-logic, làm tuần tự trong
cùng session này (user duyệt plan trước).

## Rủi ro chính

- **R1**: `.rv` ẩn nội dung khi JS chết → scope dưới `html.js`;
  observer fail-open (không có IO → thêm `is-in` luôn).
- **R2**: đảo sống làm mapwell rối → đặt absolute top-center, z cao,
  kích thước cố định, `aria-hidden` (trang trí), nội dung thật không
  bị che lâu dài — map vẫn đọc được.
- **R3**: masthead sticky che anchor links → `scroll-padding-top` đã
  có trong base.css (`--space-3xl`), chỉnh lại cho nav ~64px.
- **R4**: performance nền tảng yếu → motion chỉ transform/opacity,
  `will-change` hạn chế, không box-shadow animation.
- **R5**: tone "quá Apple" lạc brand → giữ accent teal + copy hiện có,
  chỉ mượn cơ chế — critique pass này khi so mắt thật.

## Out of scope

- Nội dung/copy mới, section mới, i18n EN.
- Pricing band (sản phẩm chưa thu phí — ciiboard có, mình chưa cần).
- Story/botdance rebuild, video mới, asset mới.
- Deploy lên gh-pages (đổi local + bump version; deploy do chủ).
