# FigJam handoff | Local MVP v0.3 | 2026-11-22

**وضعیت ثبت:** این فایل به‌عنوان handoff محلی تهیه شده است، نه به‌معنی ثبت خودکار روی FigJam.

## 1. وضعیت فعلی
- اجرا شده: UI محلی در `localhost:8765`، review، validation و report قانون‌محور شش‌بخشی.
- کد آماده (نیازمند کلید): AI Coach با OpenRouter و Profile Extractor بر مبنای گفتگو و Schema.
- محدودیت: کلید واقعی نداریم، پس اجرای زنده OpenRouter هنوز تست نشده است.

## 2. دیاگرام اجرایی
Student (بدون PII) → Backend session → OpenRouter Coach (حداکثر ۶ سؤال) → Extractor JSON → Schema + evidence validation → Student Review (confirmed/corrected/rejected/extracted) → Server review event → Deterministic Report 6 sections.

## 3. Release gate
- هیچ گزارش AI session بدون review واقعی همان session صادر نشود.
- کلیه `direct_statement` دارای شواهد عیناً موجود در پاسخ دانش‌آموز.
- اطلاعات rejected وارد evidence report نشود.
- تفاوت برداشت از شغل با ترجیح واقعی دانش‌آموز حفظ شود.
- نباید امتیاز تناسب یا تضمین اشتغال/پذیرش تولید شود.
- APIهای legacy صرفاً demo و برای production ممنوع‌اند.

## 4. تست‌ها
- ۱۴ تست خودکار به‌صورت محلی پاس شده‌اند (mock؛ بدون OpenRouter).
- کار باقی: تست API واقعی و QA زبان فارسی/تعصب/سناریوهای ضدنمونه، سپس تست واقعی دانش‌آموزان.

## 5. مرجع طراحی
- Design: `Hsv5bLLdZSg4CznsAj9iOn`, frame `4119:1986`.
- FigJam: `wznBX7IM1oXjTEdAn63vLu`, section `3:248` («فرناز»).
