# AI Major Clarity Coach | MVP v0.4

این نسخه **روی کد اجرایی v0.3 موجود** توسعه یافته و دو قابلیت افزوده دارد:

1. آداپتور LLM برای **Gemini / OpenRouter / Ollama**. رابط و بک‌اند یکسان‌اند و تنها تنظیم متغیرهای محیطی تغییر می‌کند.
2. دو فعالیت آزمایشی **A01 صنایع** و **A02 کامپیوتر** که دانش‌آموز می‌تواند **پس از مصاحبه و پیش از Mirror** انجام دهد. پاسخ و بازتاب دانش‌آموز به‌عنوان «گفته مستقیم در یک سناریوی فرضی» به پروفایل اضافه می‌شود؛ مهارت اثبات‌شده تلقی نمی‌شود.

مسیر: مصاحبه تطبیقی (حداکثر ۶ سؤال) → استخراج پروفایل JSON → فعالیت اختیاری → بازبینی Mirror → گزارش شش‌بخشی.

## قدم ۱ | اجرا روی Mac

Python 3.10 یا بالاتر لازم است. در Terminal به پوشه استخراج‌شده `major_clarity_mvp` برو:

```bash
cd /path/to/major_clarity_mvp
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

**یک ارائه‌دهنده** را انتخاب کن. نمونه‌های زیر را در Terminal اجرا کن، کلیدها را داخل فایل یا گفتگو قرار نده.

### روش A: Gemini API (در صورت پشتیبانی منطقه و حساب)

کلید را از https://aistudio.google.com/app/apikey دریافت کن و برای همان حساب/منطقه از قوانین دسترسی سرویس اطمینان پیدا کن.

```bash
export LLM_PROVIDER=gemini
export GEMINI_API_KEY="$(python3 -c 'import getpass;print(getpass.getpass("Gemini API key: "))')"
export GEMINI_MODEL=gemini-2.5-flash
python3 server.py
```

مدل `gemini-2.5-flash` پیش‌فرض پیشنهادی است، نه تضمین دسترسی یا سهمیه. خطای 403 می‌تواند از محدودیت منطقه/حساب باشد، 404 از مدل یا دسترسی آن، و 429 از محدودیت درخواست.

### روش B: OpenRouter

```bash
export LLM_PROVIDER=openrouter
export OPENROUTER_API_KEY="$(python3 -c 'import getpass;print(getpass.getpass("OpenRouter API key: "))')"
export OPENROUTER_MODEL='نام-دقیق-مدل-قابل-دسترسی-شما'
python3 server.py
```

اگر قبلاً Cloudflare 403 داشته‌ای، این مسیر **بدون حل محدودیت دسترسی** ممکن است همچنان کار نکند.

### روش C: Ollama محلی (بدون API ابری)

Ollama را نصب کن، مدل مناسبی با توان فارسی و JSON دانلود کن و مطمئن شو سرویس محلی فعال است. مدل و اندازه آن به سخت‌افزار بستگی دارد.

```bash
ollama pull qwen2.5:7b
export LLM_PROVIDER=ollama
export OLLAMA_MODEL=qwen2.5:7b
python3 server.py
```

اگر سرویس Ollama اجرا نمی‌شود، `ollama serve` را در یک Terminal دیگر اجرا کن. محدودیت نسخه محلی: آدرس Ollama فقط localhost پذیرفته می‌شود. تولید JSON معتبر و رعایت پرامپت با همه مدل‌های محلی تضمین‌شده نیست.

## قدم ۲ | باز کردن رابط

`http://127.0.0.1:8765`

از «شروع مصاحبه واقعی» شروع کن. در بالای صفحه نام ارائه‌دهنده و مدل تنظیم‌شده نشان داده می‌شود، ولی **تنظیم بودن به معنی موفقیت اتصال نیست**. اولین فراخوانی واقعی وضعیت را روشن می‌کند.

بعد از سؤال ششم، JSON استخراج و اعتبارسنجی می‌شود. می‌توانی فعالیت A01 یا A02 را انجام دهی، سپس تمام برداشت‌ها را مرور و دست‌کم یکی را تأیید/اصلاح/رد کنی. بعد گزارش تولید می‌شود.

## قدم ۳ | تست

```bash
python3 -m unittest discover -s tests -v
```

`GET /api/health` وضعیت تنظیم را نشان می‌دهد؛ `GET /api/activities` داده فعالیت‌ها را برمی‌گرداند؛ `POST /api/ai/activity` با `{session_id,activity_id,answer,reflection}` پاسخ فعالیت را قبل از Mirror ثبت می‌کند.

## واقعیت‌های اجرای فعلی

- **تست‌شده با تست خودکار:** قواعد سرور، محدودیت شش سؤال، بازبینی، استخراج با Mock، ساخت گزارش و دو فعالیت (بدون درخواست ابری).
- **تست اتصال واقعی ابری انجام نشده:** هیچ کلید API کاربر در این محیط موجود نیست. اتصال فقط بعد از تنظیم کلید و اجرای اولین درخواست روی کامپیوتر تو قابل تأیید است.
- داده‌ها فعلاً در حافظه فرایند نگهداری می‌شوند؛ با بستن سرور حذف می‌شوند. لاگین، پایگاه‌داده و دیپلوی عمومی پیاده‌سازی نشده است.
- گزارش **قانون‌محور** است، نه پیش‌بینی پذیرش یا تطبیق درصدی. دو رشته فقط صنایع و کامپیوتر هستند.
- فایل دانش شغلی واقعی JobVision/O*NET هنوز به موتور گزارش متصل نشده؛ از ادعای واقعی بودن اطلاعات شغلی خودداری کن.
- استفاده از دانش‌آموز واقعی تنها پس از توافق درباره رضایت و حریم خصوصی مناسب است؛ داده شناسایی‌کننده وارد نکن.

## اتصال به FigJam

- User Journey: https://www.figma.com/board/wznBX7IM1oXjTEdAn63vLu/survey-1?node-id=17-571
- AI Rules: https://www.figma.com/board/wznBX7IM1oXjTEdAn63vLu/survey-1?node-id=18-571
- Activities: https://www.figma.com/board/wznBX7IM1oXjTEdAn63vLu/survey-1?node-id=19-571
- Mirror: https://www.figma.com/board/wznBX7IM1oXjTEdAn63vLu/survey-1?node-id=20-571
- Decision Profile: https://www.figma.com/board/wznBX7IM1oXjTEdAn63vLu/survey-1?node-id=20-606

این برنامه فقط یک MVP آموزشی روی کامپیوتر شخصی است؛ نه یک سامانه انتخاب‌رشته آماده استفاده عمومی.
