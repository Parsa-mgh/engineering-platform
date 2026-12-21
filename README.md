# Scan2CAD | Instrument Engineering Platform

Scan2CAD یک پلتفرم مهندسی برای استخراج و مدیریت اطلاعات نقشه‌های P&ID است؛ از خواندن PDF تا مقایسه revisionها و آماده‌سازی خروجی قابل تحویل به کارفرما. وضعیت فعلی پروژه شامل چهار قابلیت اصلی است:

- **Extract:** پردازش PDFهای اسکن‌شده و برداری، استخراج تگ‌های ابزاردقیق و متن‌های آزاد، و تولید خروجی‌های JSON، Excel و DXF.
- **Diff:** مقایسه دو نسخه نقشه و گزارش تگ‌های اضافه‌شده، حذف‌شده و اصلاح‌شده.
- **Approval workflow:** مدیریت پروژه و revisionها با وضعیت pending، تأیید یا رد revision و ارسال اعلان پس از تأیید.
- **Company deliverable:** تولید فایل Excel قابل تحویل بر اساس قالب پیش‌فرض یا قالب سفارشی شرکت.

## شروع سریع

### روش پیشنهادی: Docker Compose

پیش‌نیاز: Docker و Docker Compose.

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

مقدار تولیدشده را در `PID_SECRET_KEY` داخل فایل `.env` قرار دهید. سپس:

```bash
docker compose up --build -d
```

- داشبورد وب: http://localhost:3000
- API: http://localhost:8000
- بررسی سلامت API: http://localhost:8000/health

Compose دیتابیس SQLite را در volume نام‌دار `pid_data` نگه می‌دارد. جزئیات پشتیبان‌گیری و جزئیات اجرای Production محلی و استقرار آنلاین Vercel + API host در [راهنمای استقرار](docs/deploy.md) آمده است.

### توسعه محلی: API و وب

پیش‌نیازها: Python 3.11، Tesseract OCR به‌همراه بسته زبان انگلیسی، و Node.js 20.

در ریشه پروژه:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data
export PID_DB_PATH="$HOME/.local/share/scan2cad/pid.db"
mkdir -p "$(dirname "$PID_DB_PATH")"
export PID_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
uvicorn api.main:app --reload
```

در ترمینال دوم:

```bash
cd web
npm install
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev
```

برای اجرای وب و API در دو ترمینال جدا، هر دو فرایند را فعال نگه دارید.

## متغیرهای محیطی

| متغیر | نیاز | توضیح |
|---|---|---|
| `PID_SECRET_KEY` | الزامی برای صدور token | کلید تصادفی قوی برای امضای tokenهای ورود؛ در Compose اجباری است. |
| `PID_DB_PATH` | توصیه‌شده | مسیر فایل SQLite؛ در Compose برابر `/app/data/pid.db` است. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` | اختیاری | تنظیم اتصال SMTP برای اعلان ایمیلی. |
| `MAIL_FROM`, `MAIL_TO` | اختیاری | فرستنده و گیرندگان ایمیل؛ چند گیرنده با کاما جدا می‌شوند. |
| `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` | اختیاری | ارسال اعلان به Telegram. |
| `WEBHOOK_URL` | اختیاری | مقصد webhook با payload از نوع JSON. |
| `NOTIFY_DRY_RUN` | اختیاری، پیش‌فرض امن | تا وقتی `true` است ارسال واقعی انجام نمی‌شود؛ برای ارسال واقعی `false` یا `0` قرار دهید. |

برای جزئیات اعلان‌ها [docs/notifications.md](docs/notifications.md) را ببینید. مقادیر واقعی و secretها را در Git commit نکنید.

## نمونه دستورات CLI

### استخراج از یک PDF

```bash
python scan2cad.py drawing.pdf --out out --dpi 300 --ocr auto
```

### مقایسه دو revision

```bash
python scan2cad.py diff revision_A.pdf revision_B.pdf --out out/diff
```

### مقایسه و تولید گزارش Excel کارفرما

```bash
python scan2cad.py diff revision_A.pdf revision_B.pdf \
  --out out/diff \
  --deliverable company_template.xlsx \
  --project "Methanol Unit" \
  --revision B \
  --author "Instrumentation Engineering" \
  --drawing-no P-ID-001
```

### گزارش کالیبراسیون صفحه اول PDF

```bash
python scripts/calibrate.py drawing.pdf --dpi 300 --out out/calib
```

### بررسی ترکیب پارامترهای تشخیص حباب (Hough sweep)

```bash
python scripts/sweep.py drawing.pdf --dpi 300
```

### ساخت داده نمایشی و revision در انتظار تأیید

`PID_DB_PATH` باید به یک مسیر پایدار خارج از پوشه مخزن اشاره کند:

```bash
export PID_DB_PATH="$HOME/.local/share/scan2cad/demo.db"
mkdir -p "$(dirname "$PID_DB_PATH")"
python scripts/seed_demo.py
```

این اسکریپت کاربر نمایشی `demo@example.com` را ایجاد یا بازنشانی می‌کند و اطلاعات ورود و API key را در خروجی چاپ می‌کند. آن اطلاعات را عمومی نکنید.

## API

تمام endpointهای زیر به‌جز `GET /health` و endpointهای ثبت‌نام/ورود، به احراز هویت نیاز دارند.

| متد و مسیر | کاربرد |
|---|---|
| `POST /api/auth/register` | ثبت‌نام کاربر |
| `POST /api/auth/login` | ورود و دریافت token |
| `GET /api/projects`، `POST /api/projects` | فهرست پروژه‌های کاربر و ساخت پروژه |
| `GET /api/projects/{project_id}/revisions` | فهرست revisionهای پروژه |
| `POST /api/revisions` | مقایسه دو PDF و ثبت revision در وضعیت pending |
| `POST /api/revisions/{revision_id}/approve` | تأیید revision و اجرای اعلان‌ها |
| `POST /api/revisions/{revision_id}/reject` | رد revision |
| `GET /api/revisions/{revision_id}/changes` | دریافت جزئیات تغییرات |
| `POST /api/extract` | استخراج تگ‌ها و متن آزاد از PDF |
| `POST /api/diff` | مقایسه دو PDF و دریافت نتیجه |
| `POST /api/template` | پرکردن قالب Excel ارسالی |
| `GET /api/template/default` | دریافت قالب Excel پیش‌فرض |
| `POST /api/deliverable` | تولید فایل گزارش شرکتی از دو PDF و قالب Excel |

راهنمای تکمیلی endpointها: [docs/api.md](docs/api.md).

## تست و CI

اجرای تست‌های Python از ریشه مخزن:

```bash
pytest -q
```

GitHub Actions سه job مستقل اجرا می‌کند:

- **test:** نصب وابستگی‌ها، بررسی importها و CLI، اجرای تست‌های Python.
- **web:** نصب وابستگی‌های frontend، بررسی TypeScript و build برنامه Next.js.
- **docker:** ساخت image بک‌اند و فرانت‌اند.

## مستندات

- [نمای کلی معماری](docs/architecture.md)
- [احراز هویت](docs/auth.md)
- [API](docs/api.md)
- [داشبورد وب](docs/dashboard.md)
- [کالیبراسیون و تنظیم پارامترها](docs/calibration.md)
- [گزارش قابل تحویل به کارفرما](docs/deliverable.md)
- [اجرای demo](docs/demo.md)
- [استقرار، Docker و پشتیبان‌گیری](docs/deploy.md)
- [اعلان‌ها](docs/notifications.md)
- [گردش‌کار revision و تأیید](docs/workflow.md)
- [محدودیت‌های فعلی سامانه](docs/limitations.md)

فهرست دسته‌بندی‌شده مستندات: [docs/README.md](docs/README.md).

## Operations

- [استقرار، نگهداری و Backup/Restore](docs/deploy.md)
- [تشخیص و گزارش‌های diagnostics](docs/diagnostics.md)
- اطلاعات نسخه و provenance استقرار از endpoint عمومی `GET /api/version` قابل دریافت است.

## محرمانگی

نقشه‌ها و مدارک واقعی پروژه را در مخزن Git قرار ندهید. فایل‌های ورودی مهندسی و داده‌های عملیاتی باید خارج از repository و در فضای ذخیره‌سازی کنترل‌شده نگهداری شوند.


Out of scope: DXF/CAD drawing generation.
