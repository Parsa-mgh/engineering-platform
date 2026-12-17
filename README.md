# Scan2CAD — Instrument Engineering Platform (P&ID Intelligence)

سامانه هوشمند خواندن، نسخه‌بندی و تولید مدارک ابزاردقیق از روی نقشه‌های P&ID.

## وضعیت فعلی (فاز ۱)
- [x] تشخیص خودکار صفحه اسکن‌شده در برابر PDF برداری
- [x] پیش‌پردازش تصویر (deskew، denoise، binarize)
- [x] تشخیص خطوط (LSD) و ادغام خطوط هم‌راستا
- [x] تشخیص حباب‌های ابزاردقیق (HoughCircles) و کادرها
- [x] OCR تخصصی تگ‌ها (Tesseract / RapidOCR)
- [x] پارسر استاندارد ISA-5.1 (متغیر، نوع، I/O، سیگنال)
- [x] خروجی DXF لایه‌بندی‌شده + JSON + Excel

## نقشه راه
- [ ] تفکیک خطوط سیگنال (نقطه‌چین/داش) در لایه `INSTRUMENT_SIGNALS`
- [ ] استخراج متن‌های غیرحبابی (Line No، سایز لوله، توضیحات)
- [ ] موتور مقایسه دو نسخه نقشه (Visual + Semantic Diff)
- [ ] گزارش تغییرات و اعلان ایمیل/پیام‌رسان
- [ ] قالب‌های سفارشی مدارک (Instrument Index / I/O List / Loop Diagram / C&E)
- [ ] وب‌سرویس FastAPI + داشبورد Next.js
- [ ] بسته استقرار آفلاین (Docker / On-Premise)

## نصب و اجرا
```bash
pip install -r requirements.txt
python scan2cad.py sample_pid.pdf --out out --dpi 300 --ocr auto
```

پیش‌نیاز سیستمی: Tesseract OCR (یا استفاده از RapidOCR).

## ساختار خروجی
| فایل | توضیح |
| --- | --- |
| `out/output_layered.dxf` | نقشه اتوکد لایه‌بندی‌شده |
| `out/tags.json` | تگ‌های استخراج‌شده با مختصات و اطمینان |
| `out/instrument_index.xlsx` | ایندکس ابزاردقیق |

## لایه‌های DXF
`PIPING_PROCESS` · `INSTRUMENT_SIGNALS` · `INSTRUMENT_BUBBLES` · `TAG_TEXT` · `EQUIPMENT` · `TITLE_BLOCK`

## هشدار محرمانگی
هیچ نقشه واقعی پروژه را در این مخزن قرار ندهید. فایل‌های `*.pdf`, `*.dwg`, `*.dxf`, `*.tif` در `.gitignore` هستند.
