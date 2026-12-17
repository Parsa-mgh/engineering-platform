# منابع نمونه‌های P&ID و وضعیت مجوز

## منابع عمومی دارای مجوز روشن

| منبع | نوع فایل ورودی | مجوز | نحوه استفاده |
|---|---|---|---|
| [Realistic instrumentation diagrams](https://www.ibiblio.org/kuphaldt/socratic/sinst/output/realistic_diagrams.pdf) | PDF آموزشی شامل چند P&ID | اثر Tony Kuphaldt؛ Creative Commons Attribution 1.0 (CC BY 1.0)، طبق صفحه اول خود PDF | در CI به‌صورت مستقیم به samples/realistic_diagrams.pdf دریافت می‌شود. صفحه اول PDF فقط جلد/متن مجوز است؛ صفحه دوم (اولین صفحه دارای P&ID) جدا می‌شود و برای baseline کالیبره می‌شود. |
| [P&ID.JPG – Wikimedia Commons](https://commons.wikimedia.org/wiki/File:P%26ID.JPG) | تصویر P&ID یک crystallizer | اثر Ub (تاریخ درج‌شده: 2001)؛ Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0)؛ صفحه منبع همچنین GFDL 1.2+ را ارائه می‌کند. | CI فایل اصلی را از [upload.wikimedia.org](https://upload.wikimedia.org/wikipedia/commons/f/fc/P%26ID.JPG) دریافت و با PyMuPDF به samples/pid_commons.pdf تبدیل می‌کند. مشتق PDF تحت همان مجوز سازگار CC BY-SA 3.0 استفاده می‌شود. |

CI دریافت منابع را best-effort انجام می‌دهد: اگر میزبان بیرونی در دسترس نباشد، نمونه حذف می‌شود و baseline مصنوعی همچنان تولید می‌شود. فایل‌های PDF/JPG در samples/ قرار می‌گیرند و به‌دلیل قواعد .gitignore هرگز commit نمی‌شوند. گزارش‌های عددی بدون تصویر در docs/calibration/ نگهداری می‌شوند.

## مجموعه مصنوعی پشتیبان

فایل‌های مصنوعی با tests/make_synthetic_pid.py در زمان CI ساخته می‌شوند:

- basic: نقشه مصنوعی raster که در PDF با تصویر 200 DPI ذخیره و برای baseline با 400 DPI رندر می‌شود.
- hard_150dpi: نقشه مصنوعی سخت‌تر با 150 DPI، متن چرخیده، خطوط سیگنال dashed، دو حباب هم‌پوشان و annotation سایز لوله 2 اینچ.
- Ground truth در زمان اجرا از آرایه tagهای معلوم ساخته می‌شود.

این نمونه‌ها برای regression و بررسی رفتار pipeline هستند؛ جایگزین نقشه واقعی کارخانه یا benchmark مستقل صنعتی نیستند. هیچ مجوز شخص ثالثی برای فایل‌های مصنوعی لازم نیست.
