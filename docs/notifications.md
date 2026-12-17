# اعلان تغییرات نقشه (Notifications)

ماژول اعلان Scan2CAD پس از تولید گزارش مقایسه، خلاصه تغییرات را از طریق ایمیل،
تلگرام و یک Webhook عمومی ارسال می‌کند. هیچ کانالی بدون تنظیمات مربوط به خودش فعال نیست.

## متغیرهای محیطی

| متغیر | کاربرد |
|---|---|
| `SMTP_HOST`, `SMTP_PORT` | سرور و پورت SMTP |
| `SMTP_USER`, `SMTP_PASS` | نام کاربری و رمز SMTP |
| `MAIL_FROM`, `MAIL_TO` | فرستنده و گیرندگان؛ گیرنده‌ها با ویرگول جدا شوند |
| `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` | توکن ربات و شناسه چت تلگرام |
| `WEBHOOK_URL` | نشانی Webhook با ورودی JSON (مانند Slack، Bale یا Teams) |
| `NOTIFY_DRY_RUN` | مقدار پیش‌فرض فعال است؛ فقط `0` یا `false` ارسال واقعی را مجاز می‌کند |

## دو زمان ارسال اعلان

اعلان درخواست بررسی فقط هنگام ایجاد بازنگری در وضعیت pending و با تنظیم
`PID_NOTIFY_ON_PENDING=true` فعال می‌شود؛ موضوع آن با پیشوند `[REVIEW]`
از اعلان تأیید متمایز است. مقدار پیش‌فرض `false` است و در این حالت هنگام
ثبت بازنگری اعلانی ارسال نمی‌شود. اعلان تأیید پس از تأیید بازنگری همچنان
طبق رفتار قبلی ارسال می‌شود.

## نمونه فایل .env

```dotenv
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=scan2cad
SMTP_PASS=replace-with-real-secret
MAIL_FROM=scan2cad@example.com
MAIL_TO=engineer@example.com, supervisor@example.com
TELEGRAM_TOKEN=
TELEGRAM_CHAT_ID=
WEBHOOK_URL=
NOTIFY_DRY_RUN=true
```

## اجرا و فعال‌سازی ارسال واقعی

مقادیر را در محیط اجرای برنامه تنظیم کنید و سپس اجرا کنید:

```bash
python scan2cad.py diff old.pdf new.pdf --out out --notify --project "Unit 100" --revision "B"
```

برای ارسال واقعی، کانال موردنظر را کامل پیکربندی کنید و
`NOTIFY_DRY_RUN=0` یا `NOTIFY_DRY_RUN=false` قرار دهید. گزینه
`--dry-run` در خط فرمان، حتی در صورت تنظیم متغیر محیطی، ارسال را متوقف می‌کند.

**ایمنی:** `dry_run` به‌صورت پیش‌فرض `True` است؛ بنابراین اجرای معمولی هیچ
اتصالی برقرار نمی‌کند. رمزها و توکن‌ها فقط از متغیرهای محیطی خوانده می‌شوند.
فایل `.env` از قبل در `.gitignore` قرار دارد؛ آن را هرگز commit نکنید.
