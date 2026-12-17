# استقرار و تحویل P&ID Intelligence

## دو روش استقرار

- **آنلاین / SaaS:** بک‌اند و فرانت‌اند را روی سرور دارای دسترسی شبکه مستقر کنید. مقدار `NEXT_PUBLIC_API_BASE` را به آدرس قابل‌دسترسی API تنظیم کنید (برای نمونه `https://api.example.com`) و originهای فرانت‌اند را در `PID_CORS_ORIGINS` قرار دهید؛ نمونه تنظیم در بخش پورت‌ها و تنظیمات آمده است.
- **آفلاین / On-prem:** ایمیج‌ها را روی یک ماشین متصل به اینترنت بسازید، فایل tar و فایل‌های استقرار را به سرور ایزوله منتقل کنید و بدون نیاز به اینترنت در زمان اجرا راه‌اندازی کنید.

## بسته آفلاین

روی ماشین سازنده که Docker و Docker Compose و دسترسی اینترنت دارد، در ریشه مخزن اجرا کنید:

```bash
chmod +x scripts/build_offline.sh
./scripts/build_offline.sh
```

خروجی `dist/pid-platform-images.tar` شامل imageهای `pid-api` و `pid-web` است. این فایل را به همراه مخزن (حداقل `docker-compose.yml`، پوشه `data/` و فایل تنظیمات `.env`) به سرور air-gapped منتقل کنید. اگر `.env` ندارید، از `.env.example` کپی کنید، برای `PID_SECRET_KEY` یک مقدار تصادفی قوی بسازید و مقادیر لازم را وارد کنید. روی سرور مشتری، در ریشه همان مخزن:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
# مقدار تولیدشده را در PID_SECRET_KEY داخل .env قرار دهید.
mkdir -p data
docker load -i dist/pid-platform-images.tar
docker compose up -d
```

Compose از imageهای محلی استفاده می‌کند؛ در سرور مشتری نیازی به pull یا build نیست. Tesseract و بسته زبان انگلیسی داخل image بک‌اند نصب شده‌اند؛ OCR در زمان اجرا برای Tesseract به اینترنت نیاز ندارد.

## پورت‌ها و تنظیمات

به‌صورت پیش‌فرض API روی پورت `8000` و وب روی `3000` منتشر می‌شوند. برای تغییر پورت میزبان، در فایل ریشه `.env` مقادیر `API_PORT=8080` یا `WEB_PORT=8088` را قرار دهید؛ پورت داخلی کانتینرها ثابت می‌ماند.

برای CORS، متغیر `PID_CORS_ORIGINS` را در `.env` به‌صورت فهرست originها با جداکننده کاما تنظیم کنید. فاصله‌های اطراف هر مقدار حذف و ورودی‌های خالی نادیده گرفته می‌شوند. مقدار پیش‌فرض `http://localhost:3000` است. نمونه برای دو دامنه واقعی:

```dotenv
PID_CORS_ORIGINS=https://app.example.com,https://admin.example.com
```

فقط originهای موردنیاز را وارد کنید؛ scheme و port در صورت وجود باید دقیقاً با origin مرورگر مطابقت داشته باشند.

متغیرهای اعلان مطابق `docs/notifications.md` در `.env` قرار می‌گیرند: `SMTP_HOST`، `SMTP_PORT`، `SMTP_USER`، `SMTP_PASS`، `MAIL_FROM`، `MAIL_TO`، `TELEGRAM_TOKEN`، `TELEGRAM_CHAT_ID` و `WEBHOOK_URL`. مقدار امن پیش‌فرض `NOTIFY_DRY_RUN=true` است. فایل واقعی `.env` را هرگز commit نکنید.

برای استقرار آفلاین، آدرس API فرانت‌اند هنگام build روی `/api` تنظیم می‌شود و Next.js درخواست‌ها را از طریق شبکه داخلی Compose به سرویس API هدایت می‌کند. در استقرار مستقل می‌توانید `NEXT_PUBLIC_API_BASE` را هنگام build به آدرس API موردنظر تغییر دهید.

فایل PDF هر بازنگری تأییدشده و pending در مسیر `PID_STORAGE_DIR` نگهداری می‌شود. مقدار پیش‌فرض `./data/pdfs` است؛ در Docker مسیر `/app/data/pdfs` را تنظیم کنید. این پوشه زیر `data/` قرار دارد و به‌همراه فایل‌های PDF در Git نادیده گرفته می‌شود. در استقرار سفارشی نیز مسیر ذخیره‌سازی را خارج از مخزن یا در پوشه‌ای gitignored قرار دهید.

## داده‌ها کجا ذخیره می‌شوند

پایگاه داده SQLite با مسیر `PID_DB_PATH=/app/data/pid.db` داخل کانتینر API ذخیره می‌شود. در Docker Compose این مسیر روی volume نام‌دار `pid_data` mount شده است؛ بنابراین حذف و ساخت مجدد کانتینر، به‌تنهایی دیتابیس را حذف نمی‌کند. مسیر `/data` که به `./data` روی میزبان متصل است برای فایل‌های موقت و کاری باقی می‌ماند و محل دیتابیس اصلی نیست.

برای تهیه نسخه پشتیبان از فایل دیتابیس:

```bash
mkdir -p backups
docker compose cp api:/app/data/pid.db ./backups/pid.db
```

برای آرشیو کامل volume، ابتدا نام واقعی volume را با `docker volume ls` پیدا کنید (معمولاً نام پروژه به ابتدای `pid_data` اضافه می‌شود)، سپس نام آن را جایگزین مقدار نمونه کنید:

```bash
docker run --rm \
  -v <compose-project>_pid_data:/source:ro \
  -v "$PWD/backups:/backup" \
  alpine sh -c 'tar czf /backup/pid_data.tar.gz -C /source .'
```

اگر volume نام‌دار را حذف کنید یا دیتابیس را بدون volume پایدار اجرا کنید، داده‌های SQLite با حذف کانتینر/فضای ذخیره‌سازی موقت از بین می‌روند. از `docker compose down -v` فقط وقتی استفاده کنید که حذف volume و دیتابیس را عمداً می‌خواهید.

## بررسی وضعیت و لاگ‌ها

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
```

برای مشاهده لاگ هر دو سرویس از `docker compose logs -f` استفاده کنید.
