# Brand Interview Guide (Adaptive 4–6 Turns)

Keep the discovery conversation warm, fast, and focused. Aim for **4–6 turns total** before presenting the Brand Direction Brief. Never dump a rigid 20-question checklist.

## Adaptive Skip Rules

Before asking each turn, skip anything already answered by the user's message, brand guide, or `extract_logo_palette.py` output:

| Already provided | Skip |
|---|---|
| Logo file (`.svg` / `.png` / `.jpg` / `.webp`) | Asking for brand colors from scratch — confirm the extracted candidates instead |
| App name + tagline | Asking what the app is called or its one-line purpose |
| Screenshot or existing site URL/hexes | Asking light vs. dark mode if obvious — confirm in one line |
| Explicit language/RTL statement ("Arabic app", "RTL") | Asking audience script/direction — jump straight to proposing a proven Arabic OFL font pairing |
| Domain + tone in opening message ("modern dark BI dashboard") | Re-asking domain or mood — jump straight to confirming palette + density |

## Conversational Prompts (English & Arabic)

Ask **1–2 tightly related questions per turn**, offering concrete choices so the user can reply in a few words.

### Turn 1 — Domain & Purpose
- **EN**: "What does your app do, and who uses it day to day (for example: finance ops, restaurant staff, clinical portal, customer e-commerce, internal BI)?"
- **AR**: "ما هو مجال التطبيق ومن هم مستخدموه اليوميون؟ (مثل: نظام مالي، مطعم وضيافة، بوابة طبية، متجر إلكتروني، لوحة تحليلات)"

### Turn 2 — Personality, Tone & Mode
- **EN**: "If the app had a personality in 2–3 words, what fits best — e.g. calm & formal, warm & welcoming, sharp & technical, or bold & editorial? And do you prefer **light**, **dark**, or let me recommend?"
- **AR**: "لو وصفت شخصية التطبيق بكلمتين أو ثلاث، أي اتجاه يناسبه أكثر: هادئ ورسمي، دافئ وودود، تقني ودقيق، أم جريء ومميز؟ وهل تفضل الوضع **الفاتح** أم **الداكن**؟"

### Turn 3 — Audience, Region & RTL
- **EN**: "Will users work mostly in English/Latin, Arabic (RTL), or bilingual? Any preference on density — **compact** for power users/reports, **balanced**, or **spacious** for clients/mobile?"
- **AR**: "هل سيستخدم التطبيق بالعربية (RTL) أم الإنجليزية أم باللغتين؟ وهل تفضل كثافة العرض **مضغوطة** للتقارير المكثفة، أم **متوازنة**، أم **رحبة** للعملاء والجوال؟"

### Turn 4 — Assets & Brand Constraints (skip if logo already provided)
- **EN**: "Do you have a logo file (SVG/PNG/JPG), brand hex colors, or anything you definitely want to avoid? If not, I'll propose a fresh WCAG AA-checked palette for you."
- **AR**: "هل لديك شعار (SVG/PNG/JPG) أو ألوان هوية محددة أو ألوان تريد تجنبها؟ إذا لم تتوفر، سأقترح لك لوحة ألوان متناسقة ومطابقة لمعيار WCAG AA."

## Taste & Contrast Pushback Scripts

When a user requests a clashing or low-contrast combination, **refuse that specific pairing politely**, cite the WCAG AA ratio (**>= 4.5:1** text, **>= 3:1** large text & UI borders/focus rings), and offer **2 harmonized alternatives** that keep their brand hue.

### Example 1 — Red Buttons on Yellow Canvas
- **EN**: "Bright red buttons on a saturated yellow canvas create harsh glare and strain readability during daily data entry, and pure red text on yellow falls below **4.5:1** contrast. Let's keep your warm energy without hurting usability:
  1. **Warm cream canvas** (`#FFFBEB`) with **deep crimson buttons** (`#991B1B`, white text `~8.3:1`) and soft amber accents for highlights.
  2. **Soft stone canvas** (`#FAFAF9`) with **deep golden-ochre primary** (`#92400E`, white text `~6.9:1`) and red reserved strictly for errors/danger.
  Which direction feels closer to your brand?"
- **AR**: "الأزرار الحمراء الفاقعة فوق خلفية صفراء مشبعة تُرهق العين أثناء الاستخدام اليومي وقد تفشل في تحقيق تباين **4.5:1**. لنحافظ على حيوية الهوية مع وضوح القراءة أقترح خيارين:
  1. **خلفية كريمية هادئة** (`#FFFBEB`) مع **أزرار قرمزية داكنة** (`#991B1B` بنص أبيض بتباين `~8.3:1`) ولمسات كهرمانية خفيفة.
  2. **خلفية حجرية دافئة** (`#FAFAF9`) مع **لون كهرماني-ذهبي داكن** (`#92400E` بتباين `~6.9:1`) وحصر الأحمر في رسائل الخطأ والتنبيه فقط.
  أي الخيارين أقرب لهويتك؟"

### Example 2 — Light Pastel / Neon Primary with White Text
- **EN**: "Pure neon cyan/lime/yellow with white text drops below **3:1** contrast (WCAG AA requires **>= 4.5:1**). I can keep that exact brand hue in two accessible ways:
  1. Use **dark ink text** (`#111827`) on the bright button fill (`>= 10:1`).
  2. Keep **white text** and deepen the button fill slightly so it stays recognizably your color while clearing **4.5:1**.
  Which do you prefer?"
- **AR**: "الألوان الفاتحة أو الفسفورية مع نص أبيض تنخفض عن **3:1** (بينما يتطلب WCAG AA **4.5:1** على الأقل). يمكننا الحفاظ على نفس درجة اللون بطريقتين واضحتين:
  1. استخدام **نص داكن** (`#111827`) فوق الزر الفاتح (`>= 10:1`).
  2. الإبقاء على **نص أبيض** مع تغميق درجة الزر قليلاً لتتجاوز **4.5:1**.
  أيهما تفضل؟"

### Example 3 — Same Color for Primary Action and Danger
- **EN**: "Using the exact same red for both **Save / Submit** and **Delete / Error** makes destructive actions hard to distinguish. Let's keep your signature red for headers/accents and give primary actions either a **deep charcoal/navy** (`#0F172A`) or shift `accent` slightly (e.g., burgundy `#7F1D1D`) while keeping bright crimson (`#DC2626`) strictly for errors and delete confirmations."
- **AR**: "استخدام نفس الدرجة الحمراء لأزرار **الحفظ** وأزرار **الحذف/الأخطاء** يصعّب التمييز بين الإجراء الآمن والخطير. أنصح بإبقاء الأحمر كهوية في العناوين واللمسات، واعتماد **رمادي فحمي/كحلي داكن** (`#0F172A`) للإجراء الأساسي مع حصر الأحمر القرمزي للتنبيهات والحذف."

## Adjective → `theme.recipe.json` Mapping Table

All mapped values are valid schema v2 enums from `lib/theme_factory/recipe.py`.

| User Adjective | Recipe Fields to Adjust |
|---|---|
| **classic** | `borderStyle: "hairline"`, `shadowStyle: "none"`, `components.navigation: "editorial"`, `components.buttons: "square"`, `components.reports: "ruled"`, `interaction.motion: "none"` |
| **modern** | `borderStyle: "hairline"`, `shadowStyle: "soft"`, `components.navigation: "pill"`, `components.buttons: "rounded"`, `rhythm.spacing: "soft"`, `interaction.motion: "smooth"` |
| **authoritative / deep** | `borderStyle: "strong"` or `"technical"`, `shadowStyle: "layered"`, `components.navigation: "editorial"`, `components.cards: "flat"`, `interaction.selected: "rail"`, `interaction.motion: "precise"` |
| **fresh / fast** | `borderStyle: "hairline"`, `shadowStyle: "none"`, `components.navigation: "minimal"`, `components.buttons: "rounded"`, `rhythm.density: "compact"`, `interaction.hover: "shift"`, `interaction.motion: "precise"` |
| **warm** | `borderStyle: "soft"`, `shadowStyle: "soft"`, `components.cards: "buoyant"`, `components.buttons: "pill"`, `components.forms: "soft"`, `components.reports: "spacious"`, `rhythm.spacing: "soft"`, `interaction.hover: "lift"` |
| **dense** | `rhythm.density: "compact"`, `rhythm.spacing: "technical"`, `rhythm.typeScale: "compact"`, `components.forms: "dense"`, `components.reports: "ruled"`, `responsive.strategy: "compress"`, `responsive.compactControlsAt: 1024` |
| **playful** | `borderStyle: "soft"`, `shadowStyle: "offset"`, `components.navigation: "pill"`, `components.cards: "buoyant"`, `components.buttons: "pill"`, `rhythm.spacing: "playful"`, `rhythm.typeScale: "display"`, `interaction.hover: "lift"`, `interaction.motion: "buoyant"` |
