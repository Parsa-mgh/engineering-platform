# اجرای سناریوی Demo

این اسکریپت دو نقشهٔ P&ID آزمایشی (Rev A و Rev B) می‌سازد، اختلاف واقعی آن‌ها را با موتور Scan2CAD استخراج می‌کند و بازنگری Rev B را با وضعیت `pending` در SQLite ذخیره می‌کند. در نسخهٔ B یک تگ اضافه و یک تگ تغییر کرده است.

## پیش‌نیاز و اجرا

وابستگی تازه‌ای لازم نیست؛ همان وابستگی‌های پروژه و Tesseract موردنیاز OCR کافی‌اند. مسیر دیتابیس را خارج از پوشهٔ مخزن تنظیم کنید:

```bash
export PID_DB_PATH="$HOME/.scan2cad/demo.db"
export PID_SECRET_KEY="replace-with-a-long-random-secret"
python scripts/seed_demo.py
```

فایل‌های PDF و خروجی‌های diff فقط در یک پوشهٔ موقت ساخته می‌شوند و پس از پایان اسکریپت حذف خواهند شد. دیتابیس در مسیر `PID_DB_PATH` باقی می‌ماند. اگر کاربر `demo@example.com` از قبل وجود داشته باشد، همان شناسهٔ کاربری و پروژهٔ Demo Plant دوباره استفاده می‌شود؛ رمز عبور و API key تازه تولید و جایگزین می‌شوند.

برای اجرای فرمان‌های چاپ‌شده، API باید در حال اجرا باشد (برای نمونه با اجرای سرور FastAPI روی `http://localhost:8000`). در صورت استفاده از آدرس دیگر، متغیر `SCAN2CAD_API_URL` را تنظیم کنید.

## فرمان‌های خروجی چه می‌کنند؟

- فرمان اول با هدر `X-API-Key` بازنگری در انتظار را تأیید می‌کند. این کار وضعیت را به `approved` تغییر می‌دهد و کانال‌های اعلانِ پیکربندی‌شده را فراخوانی می‌کند.
- فرمان دوم ردیف‌های تغییرات ذخیره‌شده برای همان `revision_id` را به‌صورت JSON برمی‌گرداند.

## شکل خروجی مورد انتظار

خروجی شامل این مقادیر است (شناسه‌ها و رمز در هر اجرا متفاوت‌اند):

```text
email=demo@example.com
password=<random-password>
api_key=<new-api-key>
project_id=<uuid>
revision_id=<uuid>

# Approve the pending revision ...
curl -X POST http://localhost:8000/api/revisions/<uuid>/approve -H 'X-API-Key: ...'

# List the stored changes ...
curl http://localhost:8000/api/revisions/<uuid>/changes -H 'X-API-Key: ...'
```

فرمان تأیید معمولاً JSON با `status: approved` می‌دهد. فرمان تغییرات آرایه‌ای از ردیف‌ها شامل `tag`، `change_type`، `field`، `old_value` و `new_value` برمی‌گرداند.
