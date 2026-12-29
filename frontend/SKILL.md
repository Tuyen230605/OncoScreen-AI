# OncoScreen AI — Frontend Design Skill

> **Mọi thay đổi giao diện frontend trong mọi tuần triển khai đều BẮT BUỘC đọc và tuân thủ file này.**
> Nguồn tham chiếu:
> - [anthropics/skills/frontend-design](https://github.com/anthropics/skills/tree/main/skills/frontend-design)
> - [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)

---

## 1. Bối cảnh sản phẩm (Subject-Matter Grounding)

**OncoScreen AI** là nền tảng hỗ trợ tầm soát ung thư có bác sĩ phê duyệt (Human-in-the-Loop), phục vụ hai đối tượng chính:

| Đối tượng | Tâm lý khi sử dụng | Mục tiêu thiết kế |
|---|---|---|
| **Bệnh nhân** | Lo lắng, cần được trấn an, có thể không rành công nghệ | Thân thiện, dẫn dắt rõ ràng, giọng điệu ấm áp, **không gây hoảng loạn** |
| **Bác sĩ** | Cần xem nhanh, quyết đoán, ra quyết định dưới áp lực thời gian | Mật độ thông tin cao, tương phản rõ ràng, thao tác tối giản |

Thiết kế PHẢI phản ánh ngành y tế — **tin cậy, chuyên môn, bình tĩnh, rõ ràng** — chứ không phải một ứng dụng SaaS chung chung hay một landing page bán hàng.

---

## 2. Nguyên tắc thiết kế cốt lõi

### 2.1 Chống "AI Template Tell" (Tránh dấu hiệu AI tạo ra)

Các dấu hiệu sau **PHẢI TRÁNH** vì chúng là đặc trưng của giao diện do AI sinh tự động:

| ❌ TRÁNH | ✅ THAY BẰNG |
|---|---|
| Nền kem ấm `#F4F1EA` + accent terracotta `#D97757` | Bảng màu y tế riêng (xem mục 3.1) |
| Nền gần đen + accent acid-green/vermilion đơn độc | Tông sáng, chuyên nghiệp, tĩnh lặng |
| Thẻ bài đồng nhất `rounded-xl shadow-sm` khắp nơi | Phân cấp card: hero card lớn vs info card nhỏ, border-radius khác nhau theo vai trò |
| Highlight một từ duy nhất trong tiêu đề bằng màu/đậm | Để cả tiêu đề một tone, dùng phân cấp cỡ chữ thay vì tô màu |
| Nhãn ALL CAPS (`uppercase tracking-wider`) rải rác | Dùng sentence-case hoặc Title Case (`font-medium text-slate-600`), ALL CAPS chỉ cho mã/badge chuyên biệt |
| Chuỗi meta nối bằng middle dot (`'A · B · C'`) | Dùng divider tinh tế (`h-2.5 w-px bg-slate-200`) hoặc badge/tag riêng biệt |
| Tiêu đề/nhãn ghép em dash có khoảng cách (`'WORD — fragment'`) | Dùng dấu hai chấm (`:`) hoặc phân tầng tiêu đề phụ (subtitle) |
| Monospace (`font-mono`) dùng tùy tiện cho nhãn dữ liệu nhỏ | Dùng font sans chuẩn với pill tag hoặc badge rõ ràng |
| Ký tự mũi tên (`→`, `›`, `↗`) gắn đuôi văn bản nút/link | Dùng icon SVG chuẩn (`<ChevronRight />`, `<ExternalLink />`) |
| Số đánh thứ tự 01/02/03 cho nội dung không phải quy trình | Chỉ đánh số khi nội dung thực sự là trình tự (Bước khảo sát, Timeline tầm soát) |
| Emoji hệ điều hành (`🏠`, `📋`, `✅`) trong navigation và nút bấm | SVG icon inline thuần túy (`lucide-react`), nét mảnh, đồng bộ |
| `fade-in` + `translateY` trên mọi section | Chỉ dùng animation cho phản hồi hành động; tôn trọng `prefers-reduced-motion` |
| Hiệu ứng "nảy" (`active:scale-95` trở xuống, spring, lắc) | Bấm nút chỉ thu còn `0.98` (đã có trong `.btn`), hover đổi sắc độ |
| Empty state cụt (dead-end) không có nút điều hướng | Luôn kèm nút hành động (CTA) như "Bắt đầu khảo sát", "Hiển thị tất cả" |

### 2.2 Quy tắc phối màu

```
Nền trang          → surface (#F4FAFB, xanh xám rất nhạt); thẻ và bảng nền trắng
Chính: teal        → nút chính, mục đang chọn
Phụ: cyan          → viền tab, bảng, ô nhập; trạng thái hover/focus; đầu bảng
Nhận diện bệnh     → cancer.*: CHỈ cho ô icon và viền trái của thẻ, luôn kèm tên bệnh bằng chữ
Đỏ                 → CHỈ red-flag
Vàng (amber)       → CHỈ cảnh báo (mức < 3, lỗi, đến hạn, chưa thẩm định)
Tiêu đề            → slate-900 (trắng khi nằm trên gradient đầu trang); không tô tiêu đề màu teal
```

- Mọi màu khai báo trong `tailwind.config.ts`; **không viết mã màu trong component**.
- Mỗi trang tối đa **một** dải gradient (`bg-hero`), ở đầu trang.
- Áp dụng cho mọi trang: công khai, đăng nhập, bệnh nhân, bác sĩ. Khu bác sĩ giữ indigo cho nút chính và tab đang chọn.
- **Ít cảnh báo**: mỗi màn chỉ đóng khung cảnh báo khi người dùng cần làm gì đó. Trợ lý thiếu căn cứ thì chỉ viết câu trả lời,
  không thêm khung vàng.

### 2.3 Quy tắc về Chuyển động (Motion)

- **User-triggered motion** → **Được phép**, easing `ease-out`, chỉ dùng CSS/Tailwind (không thêm thư viện animation):

| Tương tác | Hiệu ứng | Thời lượng |
|---|---|---|
| Hover thẻ bấm được (`.card-interactive`) | nhấc 2px, viền cyan-500, `shadow-lift`; chỉ trên thiết bị có chuột | 200ms |
| Tin nhắn, thẻ gợi ý mới (`animate-rise`) | mờ dần + trượt lên 8px, lần lượt cách nhau 50ms | 280ms |
| Chờ trả lời (`animate-typing-dot`) | 3 chấm nhấp nhô nhẹ | lặp 1,2s |
| Header dính khi cuộn (`useScrolled`) | nền trắng mờ 85% + blur, viền cyan-200 | 200ms |
| Hover / bấm nút (`.btn`) | đổi sắc độ / thu còn 0.98 | 150ms |
| Mở, thu gọn (`Collapse`, `Disclosure`) | trượt + mờ dần | 220ms |
| Đổi tab (`NavTabs`, `SubTabs`, `.panel-enter`) | thanh chỉ báo trượt; nội dung trượt 6px + mờ dần | 220ms |

- Thẻ **không** bấm được: không có hiệu ứng hover.
- Red-flag: nổi bật bằng màu và viền, **không** nhấp nháy, rung hay chuyển động.
- `prefers-reduced-motion`: mọi thứ đổi trạng thái ngay, không nhấc, không thu nhỏ (đã xử lý trong `globals.css`).
- **Non-user-triggered motion** (slide-up section khi cuộn) → **Không dùng**. Chỉ cho phép skeleton → content khi tải trang.
- **Loading states** → Dùng Skeleton placeholder (hình chữ nhật xám nhạt nhấp nháy nhẹ), KHÔNG dùng spinner đơn độc giữa trang trống.

### 2.4 Quy tắc về Nội dung viết (Copy)

- **Giọng điệu**: Bình tĩnh, rõ ràng, **không dọa** (kể cả khi có Red-flag).
- **Ngôi xưng**: "Bạn" cho bệnh nhân, không dùng "quý khách" hay "anh/chị".
- **Ngắn gọn** (màn bệnh nhân): mỗi đoạn mô tả tối đa 2 câu; không lặp ý giữa tiêu đề, mô tả và lời chào.
- Không dùng placeholder dạng "Ví dụ: …"; ô nhập phải có `label` hoặc `aria-label`. Mô tả dưới tiêu đề tối đa 1 dòng, bỏ nếu không cần.
- **Disclaimer**: BẮT BUỘC hiển thị trên mọi màn kết quả, giọng điệu khách quan, chuyên môn.
- **Không dùng placeholder chung chung** ("Lorem ipsum", "Click here"). Mọi text phải mang ngữ cảnh y tế thực tế.

---

## 3. Design Tokens (Hệ thống Token Thiết kế)

### 3.1 Bảng màu (Color Palette)

```css
:root {
  /* ── Nền & bề mặt ── */
  --surface-primary:   #FFFFFF;
  --surface-secondary: #F8FAFC;       /* slate-50: ô thông tin trong thẻ trắng */
  /* Nền trang mới: token Tailwind `surface` #F4FAFB */
  --surface-elevated:  #FFFFFF;

  /* ── Thương hiệu chính: Medical Teal ── */
  --brand-50:  #F0FDFA;
  --brand-100: #CCFBF1;
  --brand-500: #14B8A6;               /* teal-500 */
  --brand-600: #0D9488;               /* teal-600 — nút chính */
  --brand-700: #0F766E;               /* teal-700 — hover */
  --brand-800: #115E59;               /* teal-800 — text đậm */
  --brand-900: #134E4A;               /* teal-900 */

  /* ── Phụ trợ: Indigo (cho khu vực Bác sĩ) ── */
  --doctor-500: #6366F1;              /* indigo-500 */
  --doctor-600: #4F46E5;              /* indigo-600 */
  --doctor-50:  #EEF2FF;              /* indigo-50 */

  /* ── Trạng thái ngữ nghĩa ── */
  --success:   #059669;               /* emerald-600 */
  --warning:   #D97706;               /* amber-600 */
  --danger:    #DC2626;               /* red-600 */
  --danger-soft: #FEF2F2;             /* red-50 */
  --info:      #0284C7;               /* sky-600 */

  /* ── Văn bản ── */
  --text-primary:   #0F172A;          /* slate-900 */
  --text-secondary: #475569;          /* slate-600 */
  --text-tertiary:  #94A3B8;          /* slate-400: chỉ cho icon trang trí, KHÔNG đạt AA cho chữ */
  --text-inverse:   #FFFFFF;

  /* ── Viền & Phân cách ── */
  --border-default: #E2E8F0;          /* slate-200 */
  --border-strong:  #CBD5E1;          /* slate-300 */
}
```

**Màu mới (khai báo trong `tailwind.config.ts`):**

| Dùng cho | Token |
|---|---|
| Nền trang | `surface` #F4FAFB |
| Viền tab, bảng, ô nhập | `cyan-200`; hover/focus `cyan-500` (`.input`, `SubTabs`) |
| Đầu bảng | nền `cyan-50`, chữ `cyan-900` |
| Đầu trang Navigator | `bg-hero`: teal-700 → cyan-700, chữ trắng (5,5:1 và 5,4:1) |
| Vú | `cancer-breast` #DB2777 (hồng) |
| Cổ tử cung | `cancer-cervical` #9333EA (tím) |
| Đại trực tràng | `cancer-colorectal` #2563EB (xanh dương) |
| Gan | `cancer-liver` #9A3412 (nâu cam) |
| Phổi | `cancer-lung` #0284C7 (xanh trời) |
| Tuyến tiền liệt | `cancer-prostate` #4F46E5 (chàm) |

Mỗi màu bệnh có thêm bản `-soft` làm nền ô icon.

**Quy tắc ràng buộc:**
- Khu vực **Bệnh nhân**: Dùng `--brand-*` (teal) làm điểm nhấn chính.
- Khu vực **Bác sĩ**: Dùng `--doctor-*` (indigo) làm điểm nhấn chính.
- `--danger` chỉ dùng cho Red-flag thực sự, KHÔNG dùng cho validation lỗi form thông thường (dùng `--warning` hoặc border đỏ nhạt).
- Nền trang là `surface` (`#F4FAFB`), card nổi trên nền là trắng.

### 3.2 Typography (Phông chữ)

```css
/* ── Font stack ── */
--font-sans: "Be Vietnam Pro", system-ui, -apple-system, sans-serif;

/* ── Type scale ── */
--text-xs:   0.75rem;    /* 12px — metadata, badge, timestamp */
--text-sm:   0.875rem;   /* 14px — body phụ, label, caption */
--text-base: 1rem;       /* 16px — body chính */
--text-lg:   1.125rem;   /* 18px — heading nhỏ, lead paragraph */
--text-xl:   1.25rem;    /* 20px — page title */
--text-2xl:  1.5rem;     /* 24px — section hero (Login, Dashboard greeting) */

/* ── Line height ── */
--leading-tight:  1.25;
--leading-normal: 1.5;
--leading-relaxed: 1.625;

/* ── Font weight ── */
--weight-normal:   400;
--weight-medium:   500;     /* label, nav item */
--weight-semibold: 600;     /* heading, tên bệnh nhân */
--weight-bold:     700;     /* page title, hero stat */
```

**Quy tắc ràng buộc:**
- Dùng DUY NHẤT font **Be Vietnam Pro** (400/500/600/700), file nằm ở `src/app/fonts/` (giấy phép OFL), không gọi Google Fonts.
- Chữ phụ nhạt nhất là `text-slate-500`, chỉ trên nền trắng hoặc slate-50 (4,8:1 và 4,6:1); trên slate-100 dùng `text-slate-600` trở lên.
- Chiều dài dòng tối đa: `max-w-prose` (~65ch) cho body text. Không để text body chạy full-width trên màn rộng.
- **Navigator** (người đọc không chuyên): tiêu đề trang `text-2xl sm:text-3xl`, tiêu đề mục `text-xl`, nội dung `text-base`,
  chi tiết phụ `text-sm`; `text-xs` chỉ cho badge và dòng nhắc trên mobile.
- **Không** dùng font-weight `300` (light) cho body — khó đọc trên màn hình chất lượng thấp.

### 3.3 Spacing & Layout

```
Spacing scale: 4px increments (Tailwind default)
  Intra-component: 4–8px  (gap-1, gap-2)
  Component padding: 16–20px (p-4, p-5)
  Section gap: 24px (space-y-6); Navigator: 32px giữa các mục (space-y-8), 16px trong mục, thẻ p-5
  Page padding: 16px mobile, 24px desktop (px-4 md:px-6)

Max content width: 72rem (max-w-6xl) — giữ nguyên hiện tại
Card border-radius:
  - Card lớn (section): rounded-xl (12px)
  - Card nhỏ (stat, info): rounded-lg (8px)
  - Badge/Tag: rounded-full
  - Nút bấm: rounded-lg (8px) — KHÔNG rounded-full cho nút hành động chính
```

### 3.4 Ba bậc nổi bật

| Bậc | Class / component | Viền | Bóng | Đệm | Dùng cho |
|---|---|---|---|---|---|
| 1. Nổi bật | `<Card tier="featured">`, `.card-featured` | teal-600 | `shadow-featured` | 20px mobile, 24px từ `sm` | Gợi ý tầm soát, đặt lịch |
| 2. Thường | `<Card>`, `.card`, `.card-padded` | slate-200 | `shadow-rest` | 20px mobile, 24px từ `sm` | Thẻ thông tin, ô nhập |
| 3. Phụ | không dùng thẻ; `btn-quiet`, `Disclosure` | không | không | 0 | Nguồn, chi tiết, thông số |

- Mỗi màn **tối đa 1–2 mục bậc 1**. Nhiều gợi ý thì gộp vào một thẻ, mỗi gợi ý một dòng (`SuggestionRow`).
- Ở màn red-flag, thẻ cảnh báo viền đỏ là mục nổi bật duy nhất.
- `shadow-lift` chỉ dành cho hover thẻ bấm được; `shadow-lg` cho modal, toast.
- `lift`, `featured`, `header` có ánh cyan. Không tự đặt giá trị bóng khác ngoài `rest`, `lift`, `featured`, `header`.

---

## 4. Hệ thống Icon (Iconography)

### 4.1 Quy tắc bắt buộc

- **KHÔNG** dùng emoji hệ điều hành (`🏠`, `📋`, `✅`, `❌`, `💬`, `🔔`, `📚`, `👤`, `＋`) trong navigation, button, hoặc heading.
- Thay bằng **SVG inline** hoặc thư viện **Lucide React** (`lucide-react` — lightweight, tree-shakeable, MIT license).
- Kích thước chuẩn: `16px` (trong text/badge), `18px` (navigation/button), `20px` (page heading icon), `24px` (empty state illustration).
- Stroke width: `1.5px` (mảnh, thanh lịch) hoặc `2px` (nếu cần nổi bật hơn). Thống nhất một giá trị trong toàn dự án.
- Màu icon: Inherit từ text color của parent — KHÔNG tự đặt màu riêng cho icon trừ khi icon đóng vai trò trạng thái (ví dụ icon dấu check xanh).

### 4.2 Bảng ánh xạ Icon

```
Navigation (Bệnh nhân):
  Tổng quan    →  LayoutDashboard   (thay 🏠)
  Hồ sơ        →  UserCircle        (thay 👤)
  Tài liệu     →  BookOpen          (thay 📚)
  Chat AI      →  MessageSquare     (thay 💬)
  Nhắc lịch    →  Bell              (thay 🔔)

Navigation (Bác sĩ):
  Hàng chờ duyệt → ClipboardList    (thay 📋)

Actions:
  Bắt đầu đánh giá  → Plus           (thay ＋)
  Phê duyệt         → CheckCircle    (thay ✅)
  Từ chối            → XCircle        (thay ❌)
  Đăng xuất          → LogOut
  Chỉnh sửa          → Pencil
  Gửi câu hỏi       → Send
  Xóa hội thoại      → Trash2

Status:
  Red-flag           → AlertTriangle  (danger color)
  Chờ duyệt         → Clock
  Đã duyệt          → CheckCircle2   (success color)
  Từ chối            → XCircle        (muted color)

Misc:
  Nguồn guideline    → FileText
  Cảnh báo           → ShieldAlert
  Thông tin           → Info
```

---

## 5. Quy chuẩn Component (Component Guidelines)

### 5.0 Component dùng chung

Dùng các component này trước khi viết class riêng (`src/components/`):

| File | Nội dung |
|---|---|
| `Button.tsx` | `<Button variant size>`; `buttonClass()` cho `<Link>`. Variant: primary, secondary, ghost, danger, doctor, quiet |
| `Card.tsx` | `<Card tier="featured" \| "default">` |
| `Tabs.tsx` | `NavTabs` (tab chính), `SubTabs` (tab phụ) |
| `TypingDots.tsx` | 3 chấm chờ trả lời, dùng ở mọi khung hỏi đáp |
| `CancerIcon.tsx` | `CancerIcon`, `cancerBorder()`: ô icon và viền trái theo loại ung thư |
| `Disclosure.tsx` | `Disclosure` (tiêu đề + nội dung thu gọn), `Collapse` (chỉ vùng trượt), `DisclosureChevron` |

**Tab chính (`NavTabs`)**: icon 20px + nhãn ngắn 16px, cao 48px; đang chọn thì nền teal-50, chữ đậm teal-800, thanh chỉ báo 3px.
Cổng bệnh nhân có hàng tab riêng dưới logo; cổng bác sĩ nằm cùng hàng logo từ `lg`. Mobile vuốt ngang, tự cuộn tới tab đang chọn;
không dùng thanh dưới đáy vì chồng lên ô nhập của Navigator. Nhãn tab tối đa 3 từ, tiêu đề trang giữ tên đầy đủ.

**Tab phụ (`SubTabs`)**: chữ 14px, không icon, không nền, chỉ gạch chân 2px; điều khiển bằng phím mũi tên.
Dùng ở Hồ sơ, Nhắc lịch (có `count`), Tài liệu, Hàng chờ khám. Trang tự bọc nội dung trong `role="tabpanel"`, id `${idPrefix}-panel`.

### 5.1 Buttons

```
Hệ phân cấp nút:
  Primary   → bg brand-600, text white, hover brand-700
              Dùng cho: CTA chính mỗi trang (Bắt đầu đánh giá, Phê duyệt, Gửi)
              Tối đa 1 nút Primary mỗi viewport.

  Secondary → bg white, border border-default, text text-primary
              Dùng cho: Hành động phụ (Chỉnh sửa, Xem chi tiết)

  Ghost     → bg transparent, text text-secondary, hover bg surface-secondary
              Dùng cho: Đăng xuất, Xóa, Hủy

  Danger    → bg danger, text white
              Dùng cho: Xóa dữ liệu, Từ chối (CHỈ khi hành động không thể hoàn tác)
```

**Kích thước nút:**
- Default: `.btn` (42px trên mobile, 38px từ `sm`)
- Large: `.btn-lg` (tối thiểu 44px, `text-base`): nút chính và nút phụ ở Navigator
- Nút chữ bậc phụ: `variant="quiet"` (vùng chạm 44px); khi mở phần thu gọn phải có `aria-expanded` và `aria-controls`

**Navigator, một nút chính mỗi màn:**

| Màn | Nút chính | Hạ xuống phụ |
|---|---|---|
| Bắt đầu, trò chuyện | Gửi | Bảng hỏi nhanh, Đăng ký (header công khai) |
| Có lời mời đặt lịch | Đặt lịch / Đăng ký để đặt lịch | Gửi |
| Bảng hỏi | Tiếp / Gửi câu trả lời | Quay lại, Bỏ qua |
| Red-flag | Đặt lịch ưu tiên (danger) | Gửi |

**Trạng thái:**
- Hover: Đổi sắc độ nền, KHÔNG scale.
- Active/Pressed: `scale-[0.98]` (có sẵn trong `.btn`).
- Loading: Hiển thị spinner NHỎ (`h-4 w-4`) bên trái text, text chuyển thành "Đang xử lý…", nút `disabled`.
- Disabled: `opacity-50`, `cursor-not-allowed`.

### 5.2 Cards

Ba bậc nổi bật: xem mục 3.4.

```
Card tương tác (Clickable): thêm .card-interactive (nhấc 2px + shadow-lift khi hover)
  Chỉ dùng khi cả thẻ bấm được: lựa chọn bảng hỏi, gợi ý câu hỏi

Card trạng thái (Red-flag alert):
  bg-red-50/60 rounded-2xl, viền red-500 1px, cạnh trái 4px
  Không bóng, không chuyển động
```

### 5.3 Navigator (`/` và `/patient/chat`)

Nguyên tắc: **ít chữ, một cột, một hành động chính; chi tiết phụ thu gọn, bấm mới mở.**

```
Bố cục:
  - Một cột max-w-2xl căn giữa; trang tự cuộn, KHÔNG có khung chat cao cố định cuộn riêng
  - Đầu trang: NavigatorHero, gradient teal-700 → cyan-700, chữ trắng; thu nhỏ (compact) khi đã trò chuyện
  - Màn bắt đầu: hero → ô nhập (nổi chồng lên hero) → tối đa 2 gợi ý câu hỏi → "Các bước tiếp theo" (thu gọn) → disclaimer
  - Khi trò chuyện: hội thoại → gợi ý tầm soát → đặt lịch → thông tin còn thiếu → thông tin đã ghi nhận → ô nhập → disclaimer
  - Ô nhập dính đáy khi trò chuyện; riêng red-flag thì KHÔNG dính, để không che cảnh báo và nút đặt lịch
  - Sau mỗi lượt, cuộn câu hỏi mới nhất lên đầu màn hình
  - Bậc 1 (`Card tier="featured"`): "Gợi ý tầm soát theo hướng dẫn" và "Đặt lịch"; ngoài ra chỉ đóng khung cảnh báo và ô nhập

Tin nhắn (text-base):
  - Người dùng: căn phải, bg-teal-700, chữ trắng, max-w 85%, không avatar
  - Trợ lý: chữ trần, không bong bóng, không avatar

Gợi ý (SuggestionRow, các dòng trong một thẻ bậc 1):
  - Viền trái 4px và ô icon (CancerIcon) theo màu nhận diện của bệnh
  - Luôn hiện: tên bệnh, yếu tố nguy cơ tăng, phương pháp, chu kỳ, lưu ý (`note`), nút nguồn
  - Trong "Chi tiết": độ tuổi, lý do áp dụng
  - Màn bác sĩ dùng SuggestionCard đầy đủ, không thu gọn
```

**Luôn hiện, KHÔNG được đưa vào phần thu gọn:**

| Nội dung | Cách hiện |
|---|---|
| Disclaimer | `<Disclaimer text>` (mọi trang dùng chung một dạng): một dòng ngắn 12px ở cuối trang (dưới ô nhập khi trò chuyện), `role="note"`; "Xem chi tiết" mở nguyên văn từ API và `CLINICAL_REVIEW_NOTICE`. Mỗi trang một cái |
| Red-flag | Mở đầy đủ ngay dưới câu hỏi vừa gửi, `role="alert"`, kèm 115; không kèm gợi ý tầm soát |
| Nguồn | Nút "n nguồn" (`SourceList inline`) ở câu trả lời mới nhất và từng gợi ý |
| Mức < 3 | `LevelChip` cạnh nút Gửi (mức 1, 2: vàng + icon cảnh báo; mức 3: trắng); bấm mở phần chọn mức có câu cảnh báo đầy đủ; nhãn "không có lớp bảo vệ" dưới từng câu trả lời |

**Thiếu căn cứ (`insufficient_evidence`):** chỉ hiện câu trả lời (đã khuyên trao đổi với bác sĩ), không khung cảnh báo. Navigator thêm một
dòng chữ có liên kết "Trả lời bảng hỏi nhanh", trừ khi `ResultPanel` đã có nút này hoặc đang red-flag.

**Tài liệu:** mọi câu trả lời liệt kê tài liệu trong "Chi tiết", tách "được trích dẫn" và "tìm được, không trích dẫn"; nút "n nguồn" (có trích đoạn) giữ ở câu mới nhất.

**Câu trả lời:** hiển thị qua `RichText` (`SimpleMarkdown.tsx`): `**đậm**` và gạch đầu dòng; không in dấu `**` ra màn hình.

**Đặt lịch:** trợ lý không nhận đặt lịch trong hội thoại. Dưới câu trả lời luôn có thẻ đặt lịch (`BookingCta`) hoặc một dòng
liên kết "Đăng ký hoặc Đăng nhập" (`BookingHintLine`), kể cả ở mức 1–2; trừ red-flag vì cảnh báo đã có nút riêng.

**Thu gọn:** chọn mức và mô hình, bảng so sánh mức, số lượt đã dùng (trong "Tuỳ chọn"); tên mô hình và thời gian trả lời;
thông tin đã ghi nhận và yếu tố nguy cơ; hành trình tại bệnh viện. Khi còn 3 lượt trở xuống thì hiện cạnh ô nhập.

**Màu cảnh báo:** đỏ chỉ dành cho red-flag; amber cho mọi cảnh báo khác, kể cả mức < 3.

### 5.4 Survey / Questionnaire (Khảo sát nguy cơ)

```
Layout:
  - Thay toàn bộ vùng chat và ô nhập; một câu mỗi màn
  - Trên cùng: "Bảng hỏi nhanh" + nút Đóng, rồi "Câu 2/8" và thanh tiến độ
  - Câu hỏi: text-xl font-semibold

Option Cards (single/multi choice):
  - Cao tối thiểu 52px, text-base, border border-cyan-200 rounded-lg
  - Hover: .card-interactive (viền cyan-500)
  - Selected: border-teal-500 bg-teal-50 ring-2 ring-teal-500/20 + icon CheckCircle2

Navigation:
  - "Tiếp" (Primary) bên phải; "Quay lại" và "Bỏ qua" (Ghost)
  - Full-width trên mobile
```

### 5.5 Dashboard Bác sĩ

```
Trang bác sĩ hỗ trợ chỉ có việc cần làm: hàng chờ, nhắc lịch đến hạn.
KHÔNG hiện chỉ số vận hành, nhật ký agent, trace (dành cho nhóm phát triển: Langfuse, API).

Session list:
  - Mỗi item: tên bệnh nhân (font-medium) + ngày tạo (text-xs text-secondary) + badge trạng thái
  - Red-flag items: có subtle bg-red-50 nền nhẹ toàn hàng
  - Hover: chỉ khi cả hàng bấm được (.card-interactive)

Filter tabs:
  - SubTabs tone="doctor" (mục 5.0)
```

### 5.6 PlanTable (Bảng khuyến nghị tầm soát)

```
Desktop (md+):
  - Dạng bảng rõ ràng, header cố định
  - Cột: Phương pháp | Tuổi bắt đầu | Chu kỳ | Ngày hẹn | Lý do | Nguồn
  - Hàng highlight: nếu next_due trong 30 ngày → bg-amber-50
  - Viền bảng cyan-200, đầu bảng cyan-50/cyan-900; viền trái mỗi hàng và ô icon theo màu bệnh

Mobile:
  - Chuyển sang dạng card stack (mỗi hàng = 1 card)
  - Thông tin xếp dọc theo thứ tự quan trọng

Editable mode (Bác sĩ):
  - Input date dạng native date picker, KHÔNG custom calendar phức tạp
  - Nút "Thêm ghi chú" nhỏ inline
```

### 5.7 Loading & Empty States

```
Skeleton Loading:
  - Thay spinner đơn độc bằng skeleton UI
  - Skeleton card: rounded-lg bg-slate-200 animate-pulse
  - Skeleton text line: h-4 rounded bg-slate-200 animate-pulse, chiều rộng ngẫu nhiên (60%, 80%, 45%)
  - Hiển thị 2-3 skeleton items cho list

Empty State:
  - Icon minh họa (SVG line icon lớn, 48px, text-slate-300)
  - Heading: text-base font-medium text-slate-700
  - Subtext: text-sm text-slate-500
  - CTA (nếu có): nút Primary nhỏ
  - KHÔNG dùng emoji làm minh họa (❌ "📋" → ✅ SVG ClipboardList 48px)
```

---

## 6. Accessibility (Khả năng tiếp cận)

### 6.1 Bắt buộc tuân thủ

- **Tương phản màu**: Tối thiểu WCAG AA (4.5:1 cho text, 3:1 cho large text và icon).
- **Focus visible**: Mọi phần tử tương tác PHẢI có outline khi focus (outline-2 outline-offset-2 outline-brand-500).
- **Aria labels**: Mọi nút icon-only phải có `aria-label`. Mọi vùng nội dung chính phải có `role` hoặc `aria-label` phù hợp.
- **Keyboard navigation**: Tab order phải logic. Dropdown/modal phải trap focus.
- **Screen reader**: Badge trạng thái phải có text ẩn (đã có `SessionStatusBadge` — giữ nguyên pattern này).

### 6.2 Y tế đặc thù

- Thông tin Red-flag PHẢI có `role="alert"` để screen reader đọc ngay.
- Disclaimer PHẢI có `role="note"`.
- Không dùng màu đỏ là phương tiện DUY NHẤT để truyền đạt thông tin (kết hợp icon + text + border).

---

## 7. Responsive Breakpoints

```
sm:  640px   — Mobile landscape
md:  768px   — Tablet portrait (chuyển layout chính tại đây)
lg:  1024px  — Tablet landscape / laptop nhỏ
xl:  1280px  — Desktop
2xl: 1536px  — Wide desktop

Mobile-first: Viết CSS/class cho mobile trước, dùng sm:/md:/lg: để nâng cấp.
```

**Layout rules:**
- Navigation: Ngang trên md+, hamburger menu trên mobile (chưa triển khai — kế hoạch tuần sau).
- Dashboard grid: 1 cột mobile, 2 cột sm, 3-4 cột md+.
- Navigator: một cột, full-width trên mobile, max-w-2xl trên desktop.
- Survey: max-w-2xl centered mọi breakpoint.

---

## 8. Cấu trúc thư mục Frontend

```
frontend/src/
├── app/                              # Next.js App Router pages
│   ├── fonts/                        # Be Vietnam Pro (woff2 + fonts.css + OFL.txt)
│   ├── globals.css                   # Design tokens, base styles, component classes
│   ├── layout.tsx                    # Root layout (font import, metadata)
│   ├── page.tsx                      # Navigator công khai (ẩn danh)
│   ├── login/page.tsx                # Đăng nhập (+ claim phiên tư vấn)
│   ├── register/page.tsx             # Đăng ký (gắn phiên tư vấn)
│   ├── doctor/                       # Khu vực Bác sĩ — RoleGuard("doctor")
│   │   ├── page.tsx                  # Hàng chờ lịch hẹn + nhắc lịch đến hạn
│   │   ├── encounters/[id]/page.tsx  # Lần khám: brief Copilot, hỏi Copilot, sửa & duyệt kế hoạch
│   │   └── patients/                 # Danh sách + hồ sơ xuyên suốt bệnh nhân
│   └── patient/                      # Khu vực Bệnh nhân — RoleGuard("patient")
│       ├── page.tsx                  # Tổng quan + lịch hẹn
│       ├── chat/page.tsx             # Navigator khi đã đăng nhập
│       ├── book/page.tsx             # Đặt lịch
│       ├── profile/page.tsx          # Hồ sơ nền
│       ├── record/page.tsx           # Hồ sơ xuyên suốt (timeline)
│       ├── visits/[id]/page.tsx      # Kết luận + kế hoạch đã duyệt + hỏi đáp
│       ├── education/page.tsx        # Tài liệu giáo dục
│       └── reminders/page.tsx        # Lịch nhắc
├── components/                       # Button, Card, Tabs, Disclosure (dùng chung), Disclaimer, RedFlagAlert, PlanTable, SourceList, RecordTimeline, RoleGuard, ui.tsx…
│   ├── icons/                        # Barrel file export SVG icons
│   ├── navigator/                    # NavigatorChat, QuickCheckForm, ResultPanel, SuggestionCard
│   └── doctor/                       # BriefPanel, CopilotChat
├── lib/                              # api.ts (client + mock switch), auth.ts, consult.ts, errors.ts, format.ts, labels.ts
├── mocks/                            # engine.ts, fixtures.ts, handlers.ts
└── types/
    └── api.ts                        # Mirror contract — chỉ sửa qua PR contract/*
```
```

---

## 9. Quy trình triển khai theo tuần

> Lộ trình dưới đây viết trước đợt đổi scope 27/10/2026 (luồng `survey`/`sessions` cũ); giữ làm lịch sử. Route hiện hành: mục 8 và `docs/guides/GUIDE_FRONTEND.md`.

### Tuần hiện tại (Tuần 4): Nền tảng Design System

**Ưu tiên 1 — Thiết lập nền:**
1. Cài `lucide-react` vào dependencies
2. Cập nhật `tailwind.config.ts`: Thêm màu brand (teal), doctor (indigo), font Inter
3. Viết lại `globals.css`: Áp dụng design tokens, cập nhật component classes (`.btn`, `.card`, `.input`, `.badge`)
4. Tạo `components/icons/index.tsx`: Barrel export từ lucide-react với size/stroke chuẩn

**Ưu tiên 2 — Layout chung:**
5. Refactor `RoleGuard.tsx`: Thay emoji bằng Lucide icons, áp dụng bảng màu mới, phân biệt Patient/Doctor tone
6. Refactor `login/page.tsx`: Logo mới, bảng màu mới, loại bỏ gradient generic

**Ưu tiên 3 — Components:**
7. Cập nhật `SessionStatusBadge.tsx`, `Disclaimer.tsx`, `RedFlagAlert.tsx` theo design tokens mới

### Tuần 5: Trải nghiệm bệnh nhân

1. Refactor `patient/page.tsx`: Dashboard mới, skeleton loading, stat cards
2. Refactor `patient/chat/page.tsx`: Bubble chat, quick prompts, typing indicator
3. Refactor `patient/survey/page.tsx`: Option cards, progress bar
4. Refactor `patient/results/[id]/page.tsx`: Áp dụng PlanTable mới, Red-flag redesign
5. Cập nhật `patient/education/page.tsx`, `patient/reminders/page.tsx`

### Tuần 6: Trải nghiệm bác sĩ & Polish

1. Refactor `doctor/page.tsx`: Metrics cards, filter pills, session list redesign
2. Refactor `doctor/sessions/[id]/page.tsx`: Trace panel, review form
3. Cập nhật `PlanTable.tsx`: Responsive, editable mode, timeline view
4. Mobile responsive pass: Hamburger nav, touch targets, viewport testing
5. Final polish: Consistency audit, accessibility audit

---

## 10. Checklist trước mỗi PR / Commit

Trước khi submit code frontend, kiểm tra:

- [ ] **Không có emoji** trong navigation, button, heading (grep cho các ký tự unicode emoji)
- [ ] **Không dính "AI template tells"**:
  - Không nối chuỗi meta bằng middle dot (`·`); dùng subtle divider hoặc badge.
  - Không dùng `uppercase tracking-wider` rải rác trên label; dùng sentence-case.
  - Không ghép nhãn dạng `'WORD — fragment'`; dùng dấu hai chấm hoặc subtitle.
  - Không dùng `font-mono` tùy tiện cho nhãn dữ liệu nhỏ.
  - Không gắn ký tự mũi tên (`→`, `›`, `↗`) vào văn bản; dùng icon SVG (`<ChevronRight />`, `<ExternalLink />`).
- [ ] **Bảng màu đúng** (mục 2.2, 3.1): teal cho hành động chính, cyan cho viền và focus, Doctor dùng indigo; đỏ chỉ red-flag, vàng chỉ cảnh báo
- [ ] **Không mã màu rải rác**: màu mới phải khai báo trong `tailwind.config.ts`; màu `cancer.*` chỉ ở ô icon và viền trái
- [ ] **Không animation tự phát**: Không `fade-in` class trên section containers; tôn trọng `prefers-reduced-motion`
- [ ] **Hiệu ứng** theo bảng 2.3: thẻ không bấm được thì không có hover; thử với `prefers-reduced-motion`
- [ ] **Bậc nổi bật**: tối đa 1–2 thẻ `featured` mỗi màn
- [ ] **Touch target & Cursor**: Chiều cao nút tối thiểu 42-44px trên mobile; có `cursor-pointer` trên mọi phần tử bấm được
- [ ] **Skeleton loading**: Có thay spinner cho trang có fetch data
- [ ] **Empty state actionable**: Có SVG icon + giải thích rõ ràng + nút hành động (CTA), không để màn hình cụt
- [ ] **Focus visible**: Tab qua các phần tử tương tác, outline phải hiện rõ
- [ ] **Responsive**: Kiểm tra trên 375px (mobile) và 1280px (desktop)
- [ ] **Navigator**: một nút chính mỗi màn; các mục "luôn hiện" ở 5.3 không nằm trong phần thu gọn
- [ ] **Copy y tế**: Giọng điệu bình tĩnh, không dọa dẫm, thông tin rõ ràng

---

## 11. Thư viện & Dependencies cho phép

| Package | Mục đích | Trạng thái |
|---|---|---|
| `next` 14.x | Framework | ✅ Đã có |
| `react` 18.x | UI Library | ✅ Đã có |
| `tailwindcss` 3.x | Utility CSS | ✅ Đã có |
| `lucide-react` | Icon library | ✅ Đã cài đặt |
| `clsx` hoặc `tailwind-merge` | Class name utils | 📦 Tùy chọn |

**KHÔNG được cài** các thư viện UI nặng (MUI, Chakra, Ant Design, shadcn/ui) — dự án dùng Tailwind thuần để giữ bundle nhỏ và kiểm soát hoàn toàn thiết kế.

---

> **Ghi nhớ cuối cùng**: Mọi quyết định thiết kế đều phải trả lời được câu hỏi:
> *"Điều này giúp bệnh nhân bớt lo lắng hay giúp bác sĩ ra quyết định nhanh hơn?"*
> Nếu câu trả lời là "không" — bỏ đi.
