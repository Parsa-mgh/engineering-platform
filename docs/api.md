# API سرویس Scan2CAD

سرویس FastAPI یک لایه سبک روی هسته Scan2CAD است. فایل‌های ورودی و خروجی در
پوشه‌های موقت پردازش می‌شوند و پس از پایان درخواست پاک خواهند شد. حداکثر اندازه
هر فایل ۵۰ مگابایت است. برای PDF و Excel هم پسوند و هم Content-Type و امضای
محتوا بررسی می‌شود.

## راه‌اندازی

وابستگی‌ها را نصب کنید و از ریشه مخزن اجرا کنید:

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8000
```

CORS فقط برای مبدأ `http://localhost:3000` مجاز است.

## Endpointها

| متد و مسیر | ورودی | خروجی |
|---|---|---|
| `GET /health` | ندارد | وضعیت سرویس و نسخه |
| `POST /api/extract` | فایل `file` با PDF | فهرست تگ‌ها و تعداد |
| `POST /api/diff` | فایل‌های `old_pdf` و `new_pdf` | خلاصه و تگ‌های اضافه/حذف/تغییر |
| `POST /api/template` | فایل `template.xlsx` و فیلد متنی JSON به نام `context` | فایل Excel تکمیل‌شده |

برای گسترش ردیف‌های ابزارها در endpoint قالب، آرایه ردیف‌ها را با کلید
`ROWS` در JSON context بفرستید.

## نمونه درخواست‌ها

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/api/extract \
  -F "file=@drawing.pdf"

curl -X POST http://localhost:8000/api/diff \
  -F "old_pdf=@old.pdf" -F "new_pdf=@new.pdf"

curl -X POST http://localhost:8000/api/template \
  -F "template.xlsx=@customer.xlsx" \
  -F 'context={"PROJECT":"Unit 100","REV":"B"}' \
  -o filled_template.xlsx
```

خطای `400` برای نوع فایل نامعتبر و `413` برای فایل بزرگ‌تر از ۵۰ مگابایت
برگردانده می‌شود. endpoint استخراج برای اجرا به موتور OCR قابل‌استفاده در محیط
نیاز دارد؛ تست CI عمداً PDF واقعی ارسال نمی‌کند.
