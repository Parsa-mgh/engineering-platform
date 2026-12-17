# گزارش تحویلی شرکت

## قرارداد قالب Excel
قالب باید فایل `.xlsx` باشد و نشانگر الزامی `{{TAG_ROWS}}` را در سلول شروع جدول تغییرات داشته باشد. نبود این نشانگر با خطای روشن متوقف می‌شود. placeholderهای اطلاعات پروژه:

- `{{PROJECT}}`، `{{REVISION}}`، `{{DATE}}`، `{{AUTHOR}}`، `{{DRAWING_NO}}`

ردیف عنوان جدول را بالای سلول نشانگر قرار دهید. اگر پنج عنوان قابل‌شناسایی باشند، ترتیب ستون‌های خود قالب حفظ می‌شود؛ در غیر این صورت ترتیب پیش‌فرض `TAG`, `CHANGE_TYPE`, `FIELD`, `OLD_VALUE`, `NEW_VALUE` است. برای هر فیلد تغییرکرده یک ردیف تولید می‌شود.

## اجرای CLI

```bash
python scan2cad.py diff old.pdf new.pdf --out out --deliverable template.xlsx --project "Demo Plant" --revision B --author "Instrumentation"
```

فایل نهایی در `out/deliverable.xlsx` ساخته می‌شود.

## استفاده از API

درخواست `POST /api/deliverable` نیازمند احراز هویت (Bearer token یا API key) و multipart شامل `old_pdf`, `new_pdf`, `template`, `project`, `revision` و `author` است. پاسخ، فایل Excel با نام `deliverable.xlsx` خواهد بود.
