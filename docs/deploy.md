# استقرار و تحویل P&ID Intelligence

## دو روش استقرار

- **آنلاین / SaaS:** بک‌اند و فرانت‌اند را روی سرور دارای دسترسی شبکه مستقر کنید. مقدار `NEXT_PUBLIC_API_BASE` را به آدرس قابل‌دسترسی API تنظیم کنید (برای نمونه `https://api.example.com`) و CORS بک‌اند را متناسب با دامنه فرانت‌اند پیکربندی کنید. تنظیم فعلی CORS در این مخزن برای localhost است؛ برای دامنه عمومی باید جداگانه تنظیم شود.
- **آفلاین / On-prem:** ایمیج‌ها را روی یک ماشین متصل به اینترنت بسازید، فایل tar و فایل‌های استقرار را به سرور ایزوله منتقل کنید و بدون نیاز به اینترنت در زمان اجرا راه‌اندازی کنید.

## بسته آفلاین

روی ماشین سازنده که Docker و Docker Compose و دسترسی اینترنت دارد، در ریشه مخزن اجرا کنید:

```bash
chmod +x scripts/build_offline.sh
./scripts/build_offline.sh
```

خروجی `dist/pid-platform-images.tar` شامل imageهای `pid-api` و `pid-web` است. این فایل را به همراه مخزن (حداقل `docker-compose.yml`، پوشه `data/` و فایل تنظیمات `.env`) به سرور air-gapped منتقل کنید. اگر `.env` ندارید، از `.env.example` کپی کنید و مقادیر لازم را وارد کنید. روی سرور مشتری، در ریشه همان مخزن:

```bash
cp .env.example .env && mkdir -p data
docker load -i dist/pid-platform-images.tar
docker compose up -d
```

Compose از imageهای محلی استفاده می‌کند؛ در سرور مشتری نیازی به pull یا build نیست. Tesseract و بسته زبان انگلیسی داخل image بک‌اند نصب شده‌اند؛ OCR در زمان اجرا برای Tesseract به اینترنت نیاز ندارد.

## پورت‌ها و تنظیمات

به‌صورت پیش‌فرض API روی پورت `8000` و وب روی `3000` منتشر می‌شوند. برای تغییر پورت میزبان، در فایل ریشه `.env` مقادیر `API_PORT=8080` یا `WEB_PORT=8088` را قرار دهید؛ پورت داخلی کانتینرها ثابت می‌ماند.

متغیرهای اعلان مطابق `docs/notifications.md` در `.env` قرار می‌گیرند: `SMTP_HOST`، `SMTP_PORT`، `SMTP_USER`، `SMTP_PASS`، `MAIL_FROM`، `MAIL_TO`، `TELEGRAM_TOKEN`، `TELEGRAM_CHAT_ID` و `WEBHOOK_URL`. مقدار امن پیش‌فرض `NOTIFY_DRY_RUN=true` است. فایل واقعی `.env` را هرگز commit نکنید.

برای استقرار آفلاین، آدرس API فرانت‌اند هنگام build روی `/api` تنظیم می‌شود و Next.js درخواست‌ها را از طریق شبکه داخلی Compose به سرویس API هدایت می‌کند. در استقرار مستقل می‌توانید `NEXT_PUBLIC_API_BASE` را هنگام build به آدرس API موردنظر تغییر دهید.

## بررسی وضعیت و لاگ‌ها

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
```

برای مشاهده لاگ هر دو سرویس از `docker compose logs -f` استفاده کنید. داده‌های موقت و فایل‌های کاری در مسیر bind شده `./data` قرار می‌گیرند.
