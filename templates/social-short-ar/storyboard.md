# لوحة القصة — [[عنوان الفيديو]]

1080×1920 (9:16) · 30 fps · TikTok / Instagram Reels · RTL · الناشر: [[معرف الناشر]]

> القاعدة: النص يشرح الصورة، وليس هو الصورة. مشهد نصي واحد على الأكثر، ولا يكون الخطاف.
> لا تشكيل في أي نص عربي ظاهر. راجع CONTENT_RULES.md و templates/social-short-ar/CONTENT_RULES.md.
> لا شعار ولا تقديم للشعار قبل الثانية 2.0. الخطاف بصري ويظهر من الإطار الأول.

## Hook
<!-- مطلوب. الخطاف البصري في أول ثانيتين. يتحقق منه Hook Gate (المرحلة C). -->
HOOK_TYPE:   [[question | stake | number | contrast | visual-reveal | consequence]]
HOOK_VISUAL: [[ما على الشاشة عند 0.0s: لقطة، منتج، شيء، بيانات — ليس نصا]]
HOOK_LINE:   [[سطر الخطاف، 9 كلمات على الأكثر، أو none]]
HOOK_CLAIM:  [[C# من research.md أو none]]
LANDS_BY:    [[ثوان، 2.0 على الأكثر]]
PAYOFF_AT:   [[الثانية التي يجيب فيها الفيديو عن الخطاف]]

## Duration
<!-- مطلوب. القيم من meta.json → outputs.platforms.<p>.duration: الهدف 25s، المفضل 15–30s، الحد 30s.
     الطول يتبع الفكرة: لا تمدد فكرة قصيرة لتصل إلى 25s، ولا تسرع السرد أو تحذف سياقا ضروريا لتلتزم بـ 30s.
     أكثر من 30s يحتاج مبررا تحريريا هنا وموافقة المستخدم في meta.json → duration_exception. -->
PLANNED_S:   [[25]]
FITS_IDEA:   [[سطر واحد: لماذا هذا الطول يحمل الفكرة بلا حشو ولا استعجال]]
EXCEPTION:   none

## Source assets
<!-- من research.md §8: الأصول المقبولة فقط، بمعرفها ومسارها المحلي، أو: none usable — السبب.
     اللقطات الحقيقية أصل مثل غيرها: مصدرها وحقوقها في sources.md، وتستخدم صامتة. -->
[[A1 — assets/<file> — الناشر — ماذا يظهر — أين يستخدم … أو: none usable — السبب]]

## Brand
<!-- brand = هوية الموضوع (الناشر نفسه لمحتواه الخاص، أو ملف الشركة صاحبة المنتج).
     publisher = ملف الناشر في assets/brand/<id>/: الخط، الحساب، شريط الترجمة، البطاقة الختامية، الغلاف. -->
- brand: [[<publisher id> | <subject profile>]]
- publisher: [[<publisher id>]]

## Visual direction
<!-- 3–6 أسطر: ما الذي يحمل الفيديو بصريا ولماذا. -->
[[الاتجاه البصري]]

## Visual story
<!-- لكل مشهد: CLAIM / EVIDENCE / ASSET / SEE / DOES / READ. حدث بصري جديد كل 1.5–3 ثوان. -->
BEATS:        [[اوقات كل مقاطعة بصرية بالثوان، مثل: 0.0، 2.5، 4.3، 6.4، 8.8 …]]
CADENCE CHECK: [[اصغر فاصل X s، اكبر فاصل Y s؛ الفواصل ليست متساوية (فرق ≥ 0.3 s)]]
NUMBERS SOURCE: [[اسم مصفوفة البيانات في index.html التي تشتق منها كل الارقام الظاهرة، مثل ITEMS — لا رقم مكتوب مرتين]]

### 1 — [[الخطاف]] · [[0.0–0.0s]] · data-visual: [[role — ليس text]]
- CLAIM: [[C# أو none]]
- EVIDENCE: [[S# — ما الذي يثبته على الشاشة]]
- ASSET: [[A# — assets/<file> أو none — السبب]]
- SEE: [[ما الذي يراه المشاهد عند 0.0s]]
- DOES: [[الحركة التي تصنع السؤال أو الرهان]]
- READ: [[سطر الخطاف أو لا شيء]]
- Transition out: [[...]]
- Audio cue: [[none | حسب BRIEF.md]]

### 2 — [[...]] · [[0.0–0.0s]] · data-visual: [[role]]
- CLAIM: [[C# أو none]]
- EVIDENCE: [[S# — ...]]
- ASSET: [[A# — ... أو none — السبب]]
- SEE: [[...]]
- DOES: [[...]]
- READ: [[...]]
- Transition out: [[...]]
- Audio cue: [[...]]

### 3 — [[الإجابة / الخلاصة]] · [[0.0–0.0s]] · data-visual: [[role]]
- CLAIM: [[C# أو none]]
- EVIDENCE: [[S# — ...]]
- ASSET: [[A# — ... أو none — السبب]]
- SEE: [[...]]
- DOES: [[...]]
- READ: [[...]]
- Transition out: [[...]]
- Audio cue: [[...]]

### End card (optional, ≤ 2.5s) · data-visual: object
- SEE: شعار الناشر (ملف معتمد من مجلده، data-brand-logo) + فعل دعوة واحد + حساب الناشر
- READ: [[فعل دعوة واحد محدد]]
- أو: `End card: none`

## عناصر ثابتة
- النص والعناصر الثابتة داخل المنطقة الآمنة للمنصة (`lib/social.css` → `--safe-*`، وقيمها في meta.json).
- حساب الناشر ظاهر داخل المنطقة الآمنة.
- عنصر إبراز واحد في الإطار بلون `--pub-highlight-color`؛ الزوايا والظلال حسب ملف الناشر.
