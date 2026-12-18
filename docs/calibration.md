# راهنمای تنظیم آستانه‌های Scan2CAD

از این نسخه، مرجع یگانهٔ تنظیمات قابل تغییر پردازش در فایل `core/config.py` و کلاس immutable به نام `Config` است. مقدارهای پیش‌فرض با رفتار واقعی شاخهٔ قبلی `main` تطبیق داده شده‌اند؛ مقادیر اختصاصی مرحلهٔ تشخیص خط و مرحلهٔ طبقه‌بندی خط جدا هستند.

## مقدارهای پیش‌فرض

| پارامتر | مقدار پیش‌فرض | کاربرد |
|---|---:|---|
| `dpi` | 300 | وضوح رندر |
| `px_per_mm` | 0.0847 | تبدیل مختصات پیکسل به میلی‌متر در DXF |
| `min_line_len_px` | 15.0 | حداقل طول کاندید LSD |
| `classify_min_line_len_px` | 25.0 | حداقل طول خط برای تحلیل dashed |
| `line_merge_tol_px` | 4.0 | تلورانس ادغام خطوط هم‌راستا |
| `line_merge_gap_factor` | 12.0 | ضریب فاصلهٔ طولی مجاز برای ادغام |
| `dash_duty_min / dash_duty_max` | 0.15 / 0.75 | بازهٔ duty cycle سیگنال dashed |
| `dash_min_runs` | 3 | حداقل تعداد شروع run روشن |
| `bubble_r_min / bubble_r_max` | 11 / 45 | حداقل و حداکثر شعاع حباب |
| `hough_dp` | 1.2 | ضریب تفکیک accumulator در Hough |
| `hough_min_dist` | 28 | حداقل فاصلهٔ مراکز حباب |
| `hough_param1 / hough_param2` | 120 / 26 | آستانه‌های Hough |
| `hough_blur_sigma` | 1.2 | sigma بلور پیش از Hough |
| `ocr_window_w_factor / ocr_window_h_factor` | 4.0 / 1.2 | عرض و ارتفاع کامل crop برحسب شعاع |
| `ocr_psm` | 7 | حالت segmentation در Tesseract؛ با مقایسهٔ 7/8/10 انتخاب می‌شود |
| `ocr_min_crop_height_px` | 80 | حداقل ارتفاع crop OCR در مرجع 300 DPI؛ متناسب با DPI مقیاس می‌شود |
| `ocr_try_otsu_variant` | true | پس از crop خام بزرگ‌شده، نسخهٔ Otsu-binarized را امتحان می‌کند |
| `ocr_try_original_fallback` | true | اگر دو variant بزرگ‌شده تگ معتبر ندهند، crop اصلی را امتحان می‌کند |
| `ocr_whitelist` | `ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/ ` | نویسه‌های مجاز OCR تگ‌های حبابی |
| `text_aspect_min / text_aspect_max` | 1.5 / 12.0 | نسبت عرض به ارتفاع ناحیهٔ متن آزاد |
| `text_height_min_px / text_height_max_px` | 8 / 40 | بازهٔ ارتفاع اجزای متنی، مقیاس‌شونده با DPI |
| `text_area_min_px / text_area_max_ratio` | 6 / 0.95 | حداقل مساحت جزء و حداکثر نسبت پوشش ناحیه |
| `text_merge_gap_factor` | 1.5 | حداکثر فاصلهٔ افقی اجزای یک baseline برحسب ارتفاع |
| `text_baseline_tolerance_factor` | 0.75 | تلورانس اختلاف baseline |
| `text_ocr_padding_factor` | 0.15 | حاشیهٔ crop و گسترش عمودی نواحی باریک |
| `text_region_horizontal_padding_factor` | 0.1 | گسترش افقی نواحی فشرده مانند سایز `2"` |
| `text_ocr_psm` | 7 | حالت OCR متن آزاد |
| `text_ocr_whitelist` | شامل حروف، ارقام، `-_/."' ` و فاصله | نویسه‌های مجاز OCR متن آزاد |

مقادیر پیکسلی متناسب با `dpi / 300` مقیاس می‌شوند. تابع `scaled(cfg, value)` این تبدیل را انجام می‌دهد.

## Override از CLI

همهٔ فلگ‌های قبلی `--dpi` و `--ocr` حفظ شده‌اند. برای تغییر آستانه‌ها می‌توان فلگ‌های زیر را به فرمان افزود:

```bash
python scan2cad.py input.pdf --dpi 400 --min-line-len 18 \
  --dash-duty-min 0.12 --dash-duty-max 0.80 --dash-min-runs 4 \
  --bubble-r-min 13 --bubble-r-max 48 --hough-min-dist 30 \
  --hough-param2 28 --ocr-window-w-factor 4.2 --ocr-window-h-factor 1.3 \
  --ocr-psm 7 --ocr-whitelist 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/'
```

برای دستور مقایسهٔ نسخه‌ها نیز همین overrideها قابل استفاده‌اند:

```bash
python scan2cad.py diff old.pdf new.pdf --dpi 400 --hough-param2 28
```

## Override از API پایتون

کاربرانی که pipeline را از Python فراخوانی می‌کنند، یک نمونهٔ `Config` می‌سازند و آن را به `run` یا `run_diff` می‌دهند:

```python
from dataclasses import replace
from core.config import DEFAULT, Config
from scan2cad import run

cfg = replace(DEFAULT, dpi=400, bubble_r_min=13, dash_min_runs=4)
page_data, tags = run("drawing.pdf", "out", dpi=cfg.dpi, cfg=cfg)

# یا ساخت مستقل:
custom = Config(dpi=400, hough_param2=28, ocr_psm=7)
```

به دلیل frozen بودن dataclass، تغییر مستقیم فیلدها مجاز نیست؛ از `dataclasses.replace` یا ساخت نمونهٔ جدید استفاده کنید.

## نتیجهٔ مقایسهٔ PSM و کف اندازهٔ crop

مقایسه روی cropهای یکسان با بزرگ‌نمایی و variant خام/Otsu انجام شد:

| نمونه | PSM 7 | PSM 8 | PSM 10 |
|---|---:|---:|---:|
| Wikimedia، 300 DPI | 3 | 0 | 2 |
| Synthetic-hard، 150 DPI | 1 | 0 | 1 |

PSM 7 بیشترین تعداد candidate معتبر را در مجموع داشت و در `core/config.py` باقی ماند. در hard، candidate تنها `ZU01` بود و با هیچ‌یک از 6 تگ truth match نشد؛ بنابراین افزایش candidate به‌معنی افزایش recall نیست.

در نمونهٔ synthetic-basic، هر 6 تگ ground-truth با ورودی Tesseract به ارتفاع 131 px (پس از بزرگ‌نمایی و احتساب حاشیهٔ سفید) درست خوانده شدند. این کمترین ارتفاع اندازه‌گیری‌شده برای تگ‌های تأییدشده در مجموعهٔ فعلی است؛ Wikimedia در 104 px فقط candidateهای بدون ground truth داشت و hard در 64 px یک false positive داد. این مقدار یک کف مشاهده‌شده در این مجموعه است، نه حد تضمین‌شده برای همهٔ نقشه‌ها. جزئیات خام در `docs/calibration/diagnostics.md` آمده است.

## دسته‌بندی متن آزاد

متن‌های خارج از مرکز حباب‌ها در لایهٔ DXF به نام `ANNOTATIONS` ذخیره می‌شوند و در API با کلید `free_text` برمی‌گردند. مقدار `kind` یکی از این چهار حالت است:

- `line_number`: شماره‌خط مانند `100-P-1201-A1B`
- `pipe_size`: سایز لوله مانند `2"`، `3/4"`، `DN50` یا `6 IN`
- `piping_class`: کلاس پایپینگ مانند `A1B`، `150#` یا `CL300`
- `note`: سایر متن‌ها

## روش کالیبراسیون

1. یک نقشهٔ واقعی و نماینده انتخاب کنید و DPI پردازش را ثابت نگه دارید.
2. شعاع و پارامترهای Hough را برای پوشش حباب‌های واقعی و کمینه‌کردن تشخیص کاذب تنظیم کنید.
3. حداقل طول LSD و تلورانس ادغام را با خطوط کوتاه و شکستگی‌ها بسنجید.
4. duty و حداقل run را با چند خط سیگنال واقعی و پیوسته بررسی کنید.
5. برای OCR حبابی، crop با حاشیهٔ سفید ابتدا به حداقل ارتفاع تنظیم‌شده در ocr_min_crop_height_px (مقیاس‌شده با DPI) بزرگ می‌شود. روی نسخهٔ خاکستری بزرگ‌شده، sweep قطعی زاویه‌های 15- تا 15+ درجه با گام 3 درجه (حداکثر 11 تلاش، با expand=True و زمینهٔ سفید) انجام می‌شود؛ اولین خروجی معتبر parse_tag پذیرفته می‌شود. اگر هیچ زاویه‌ای معتبر نبود، نتیجهٔ صفر درجه حفظ و مسیرهای قبلی Otsu و سپس crop اصلی به همان ترتیب اجرا می‌شوند. crop خام قبل از OCR باینری نمی‌شود.
6. PSMهای 7، 8 و 10 را روی همان cropها مقایسه کنید؛ تعداد تگ‌های معتبر را ثبت و PSM برنده را در `core/config.py` نگه دارید.
7. precision و recall حباب، خط و تگ را جداگانه ثبت کنید؛ افزایش تعداد تشخیص‌ها به‌تنهایی معیار بهبود نیست.

**محدودیت:** PDF مصنوعی فقط مسیر نرم‌افزار و رگرسیون را می‌آزماید. برای دقت قابل اتکا در تولید، نمونهٔ واقعی P&ID با کیفیت اسکن، علائم، فونت‌ها و قرارداد تگ همان پروژه الزامی است.

## گردش‌کار کالیبراسیون

1. گزارش و overlay را از یک نقشهٔ نماینده بسازید:
   `python scripts/calibrate.py drawing.pdf --dpi 300 --out out/calib`
2. تصویر `out/calib/overlay.png` را بررسی کنید؛ کادر آبی حباب‌ها، سبز متن آزاد و خاکستری نواحی متنیِ حذف‌شده به‌دلیل قرارگرفتن داخل حباب را نشان می‌دهد.
3. در `out/calib/report.md` و `report.json` رشته‌های OCR حبابیِ parse‌نشده را بخوانید؛ این رشته‌ها هدف‌های اصلی تنظیم OCR و crop هستند.
4. برای بررسی سریع حساسیت تشخیص حباب، فقط روی همان صفحه اجرا کنید:
   `python scripts/sweep.py drawing.pdf --dpi 300`
   این ابزار شبکهٔ کوچک `bubble_r_min={8,11,14}` و `hough_param2={22,26,30}` را بدون اجرای بقیهٔ pipeline مقایسه می‌کند.
5. با توجه به تصویر و جدول، مقدارهای پیش‌فرض را در `core/config.py` تغییر دهید و سپس تست‌ها را دوباره اجرا کنید:
   `pytest -q`

فایل‌های `out/` خروجی محلی هستند و نباید commit شوند.

## PDFهای برداری و دقت متن

اگر PDF لایهٔ متن بومی داشته باشد (حداقل پنج span متنی)، Scan2CAD متن و مختصات را مستقیماً از PyMuPDF می‌خواند و OCR را برای همان صفحه اجرا نمی‌کند. این مسیر خطاهای تشخیص شکل حروف، اشتباه‌گرفتن نویسه‌های مشابه و افت کیفیت ناشی از rasterization را کاهش می‌دهد؛ مختصات نیز با DPI خروجی رستر مقیاس می‌شوند تا جای‌گذاری DXF هم‌راستا بماند. صفحات فاقد لایهٔ متن به مسیر OCR فعلی برمی‌گردند. مسیر انتخاب‌شده برای هر صفحه در فایل summary.json ثبت می‌شود.


## نتایج baseline کالیبراسیون

گزارش‌ها در مسیر docs/calibration/ به‌صورت report.md و report.json نگهداری می‌شوند. نمونه‌های عمومی فاقد ground truth برچسب‌خورده‌اند؛ بنابراین تعداد تگ‌های parse‌شده در آن‌ها candidate count است، نه precision/recall اندازه‌گیری‌شده. گزارش کامل diagnose شامل 30 span اول، 30 حباب اول و 10 پنجره اول در [diagnostics.md](calibration/diagnostics.md) آمده است.

| نمونه | نوع منبع / DPI پردازش | حباب شناسایی‌شده | تگ‌های parse‌شده / match‌شده | ناحیه متن آزاد | قله هیستوگرام duty |
|---|---|---:|---:|---:|---|
| ibiblio، صفحه 2 PDF اصلی | برداری / 300 | 83 | 31 candidate؛ GT موجود نیست | 380 | 0.9–1.0 (361) |
| Wikimedia P&ID | رستری / 300 | 252 | 4 candidate؛ GT موجود نیست | 22 | 0.9–1.0 (546) |
| synthetic-basic | رستری / 400 | 6 | 6/6؛ precision=1.0، recall=1.0 | 3 | 0.9–1.0 (151) |
| synthetic-hard | رستری / 150 | 53 | 0/6 match؛ 1 candidate اضافی (`ZU01`)؛ precision=0.0، recall=0.0 | 1 | 0.9–1.0 (120) |

**اصلاح baseline ibiblio:** گزارش قبلی روی صفحه اول PDF اجرا شده بود که فقط جلد و مجوز CC BY 1.0 است؛ با انتخاب صفحه دوم (اولین صفحه واقعی P&ID)، 31 candidate پس از حذف دو مورد DT650 کنار واحد دمایی به دست آمد. PDF واحد را به spanهای جداگانهٔ o و F شکسته بود؛ guard هندسی جدید هر دو حالت یکپارچه و شکسته را حذف می‌کند. چون برای نمونه ground truth کامل نداریم، precision واقعی 31 candidate قابل‌اعلام نیست.

**تشخیص مسیر OCR:** در Wikimedia، 252 حباب تشخیص داده شد و 226 پنجره متن خام داشتند؛ 225 رشتهٔ خام regex را رد کردند. مقایسهٔ واقعی دو اجرای OCR نشان داد خروجی whitelist نیز در 176 مورد از 226 مورد parse نشد؛ دسته‌بندی نهایی pass=0، whitelist_only=1، regex=225 و empty=26 بود. در اجرای calibration نهایی، pipeline برای Wikimedia تعداد 215 پنجره دارای متن و 3 candidate parse‌شده تولید کرد؛ چون ground truth برچسب‌خورده نداریم، این 3 مورد precision/recall اندازه‌گیری‌شده نیستند. در synthetic-hard با 53 حباب، diagnose خام 50 پنجره متن‌دار داشت؛ هر 50 رشتهٔ خام regex را رد کردند و 34 خروجی از 50 خروجی whitelist نیز parse نشد (pass=0، whitelist_only=0، regex=50، empty=3). pipeline نهایی hard تعداد 47 پنجره دارای متن و یک candidate کاذب `ZU01` تولید کرد؛ هیچ‌یک از 6 تگ truth match نشد (recall=0.0). در 10 پنجره اول هر دو نمونه، offset مرکز پنجره نسبت به حباب صفر بود. آزمایش PSM 8/10، crop بلندتر و بزرگ‌نمایی 2x/3x هیچ تگ معتبری بازیابی نکرد؛ بنابراین PSM و اندازه crop در تنظیمات تولید تغییر نکردند. جزئیات رشته‌های خام و bboxها در diagnostics.md آمده است.

**Ground truth نمونه سخت:** فایل hard_150dpi_truth.json جداگانه همراه fixture تولید می‌شود. recall پیش از این تغییرات 0/6 و پس از آزمایش‌ها نیز 0/6 (0.0) باقی ماند؛ هیچ ادعای بهبود OCR ثبت نشده است.

نمونه سخت شامل متن چرخیده، خطوط سیگنال dashed، دو حباب هم‌پوشان و annotation سایز لوله 2 اینچ است. قله duty، بازه‌ای است که بیشترین تعداد خطوط اندازه‌گیری‌شده در آن قرار گرفته‌اند.


## آزمایش چرخش OCR، 2026-12-18

روی چهار نمونه، sweep محدود زاویه‌های 15- تا 15+ درجه با گام 3 درجه اجرا شد. synthetic-basic عملکرد 6/6 را حفظ کرد. synthetic-hard همچنان 0/6 recall و یک candidate کاذب ZU01 داشت؛ بنابراین چرخش در بازهٔ آزمایش‌شده هیچ تگ ground-truth را بازیابی نکرد. Wikimedia از 3 به 4 candidate رسید (بدون ground truth، بهبود صحت قابل‌ادعا نیست) و ibiblio در 31 candidate ثابت ماند، چون مسیر آن برداری است و OCR چرخشی روی آن اجرا نمی‌شود. زاویهٔ انتخاب‌شده برای هر candidate OCR در report.json با فیلد rotation_degrees ثبت شده است. این آزمایش حداکثر زاویهٔ قابل‌تحمل را تعیین نمی‌کند؛ بازهٔ ±15 درجه صرفاً دامنهٔ آزمون بود.
