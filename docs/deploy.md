# راهنمای استقرار Production

این راهنما دو مسیر پشتیبانی‌شده دارد: اجرای محلی با Docker Compose یا میزبانی آنلاین فرانت‌اند روی Vercel و API روی یک میزبان دارای دیسک پایدار.

## پیش‌نیاز امنیتی

برای هر محیط یک secret یکتا تولید کنید:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

مقدار را فقط در متغیر محیطی یا فایل `.env` محلی قرار دهید. مقدار placeholder موجود در `.env.example` عمداً توسط API رد می‌شود. هیچ secret واقعی را در Git commit نکنید.

## مسیر A: اجرای محلی با Docker Compose

در ریشه repository:

```bash
cp .env.example .env
```

مقدار `PID_SECRET_KEY` را در `.env` با خروجی دستور تولید secret جایگزین کنید. برای دسترسی محلی، مقدارهای زیر کافی‌اند:

```dotenv
PID_DB_PATH=/data/pid.db
PID_STORAGE_DIR=/data
TMPDIR=/data/tmp
PID_CORS_ORIGINS=http://localhost:3000
NEXT_PUBLIC_API_BASE=/api
API_INTERNAL_URL=http://api:8000
```

سپس اجرا کنید:

```bash
docker compose -f docker-compose.prod.yml up --build
```

- Web: `http://localhost:3000`
- API: `http://localhost:8000`
- Health: `http://localhost:8000/health`

Compose از دو production image استفاده می‌کند. API با Uvicorn بدون `--reload` اجرا می‌شود و وب با `next start` اجرا می‌شود. هیچ source directory از میزبان داخل کانتینر bind-mount نمی‌شود. volume نام‌دار `pid_data` در مسیر `/data` هم SQLite و هم فایل‌های revision و project reference را نگه می‌دارد؛ حذف و ساخت مجدد کانتینرها این volume را حذف نمی‌کند. برای حذف عمدی داده‌ها از `docker compose down -v` استفاده نکنید.

فایل `docker-compose.yml` برای توسعه محلی موجود است و در این مرحله تغییر نکرده است.

## مسیر B: استقرار آنلاین، Vercel + API host

### 1. API روی Fly.io یا Railway

یک سرویس Docker از repository بسازید و برای آن یک persistent volume/disk متصل به مسیر `/data` تعریف کنید. دیسک باید در تمام restartها و deployهای جدید به همان سرویس متصل بماند. پورت داخلی سرویس `8000` است و health check را روی `/health` قرار دهید.

متغیرهای محیطی API:

| Variable | Value |
|---|---|
| `PID_GIT_SHA` | اختیاری | شناسه commit مستقرشده؛ در پاسخ `GET /api/version` نمایش داده می‌شود. |
| `PID_SECRET_KEY` | خروجی یک secret تصادفی جدید، حداقل 48 بایت entropy |
| `PID_DB_PATH` | `/data/pid.db` |
| `PID_STORAGE_DIR` | `/data` |
| `TMPDIR` | `/data/tmp` |
| `PID_CORS_ORIGINS` | origin دقیق Vercel، مانند `https://your-project.vercel.app` |
| `PORT` | `8000` در صورتی که پلتفرم برای تعیین پورت به آن نیاز دارد |

در صورت استفاده از اعلان‌ها، متغیرهای اختیاری `PID_NOTIFY_ON_PENDING`، `SMTP_HOST`، `SMTP_PORT`، `SMTP_USER`، `SMTP_PASS`، `MAIL_FROM`، `MAIL_TO`، `TELEGRAM_TOKEN`، `TELEGRAM_CHAT_ID`، `WEBHOOK_URL` و `NOTIFY_DRY_RUN` را نیز مطابق نیاز تنظیم کنید.

**دیسک پایدار الزامی است.** هر دو `PID_DB_PATH` و `PID_STORAGE_DIR` باید روی همان persistent volume قرار بگیرند؛ فضای filesystem موقت یا ephemeral برای این سرویس مناسب نیست.

### 2. Web روی Vercel

پروژه را از repository به Vercel متصل کنید. Root Directory را `web` قرار دهید و این متغیر را در Vercel Project Settings → Environment Variables برای Production (و Preview در صورت نیاز) تنظیم کنید:

```dotenv
NEXT_PUBLIC_API_BASE=https://your-api-host.example.com
```

این متغیر هنگام build فرانت‌اند مصرف می‌شود؛ پس بعد از تغییر آن باید redeploy انجام شود. مقدار آن باید URL عمومی API و بدون مسیر اضافی باشد.

در API host مقدار `PID_CORS_ORIGINS` را دقیقاً برابر origin فرانت‌اند Vercel قرار دهید، برای مثال:

```dotenv
PID_CORS_ORIGINS=https://your-project.vercel.app
```

اگر دامنه سفارشی متصل کردید، origin دامنه سفارشی را جایگزین یا به فهرست comma-separated اضافه کنید. فقط originهای واقعی موردنیاز را مجاز کنید.

### چرا API روی Vercel مستقر نمی‌شود؟

**Vercel محل میزبانی API این پروژه نیست.** API به SQLite و فایل‌های مرجع پروژه و اسناد آپلودشده نیاز دارد که باید روی دیسک پایدار باقی بمانند. محیط serverless و filesystem موقت Vercel جایگزین persistent disk نیست. بنابراین Vercel فقط برای Next.js web استفاده می‌شود و API باید روی Fly.io، Railway یا میزبان دیگری با persistent volume اجرا شود.

## پشتیبان‌گیری و نگهداری

پشتیبان‌گیری منظم از کل volume شامل `pid.db` و فایل‌های زیر `projects/` ضروری است. پشتیبان SQLite و پوشه فایل‌ها را در یک چرخه سازگار تهیه کنید. پیش از هر upgrade مهم، یک snapshot از volume بگیرید.

در Compose محلی:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api
docker compose -f docker-compose.prod.yml logs -f web
```

برای توقف سرویس‌ها بدون حذف داده‌ها:

```bash
docker compose -f docker-compose.prod.yml down
```


## Backup and restore

Run the backup script on the API host while the service is running. SQLite is
copied with its online backup API, and `PID_STORAGE_DIR/projects/` is copied
into the same backup directory.

```bash
python scripts/backup.py --db /data/pid.db --storage /data --out /tmp/backup
```

The output contains `pid.db`, `storage/projects/`, and `manifest.json`.
Verify the manifest and retain the complete backup directory off-host.

To restore, stop the API first, replace the database, restore the project
storage tree from that same backup, and restart the API:

```bash
# Stop the API service/container first.
cp /tmp/backup/pid.db /data/pid.db
mkdir -p /data/projects
cp -a /tmp/backup/storage/projects/. /data/projects/
# Restart the API service/container.
```

Restore the database and storage files from the same backup set. Do not restore
while the API is running, and preserve ownership and permissions required by
the service account.
