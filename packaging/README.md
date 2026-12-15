# بسته‌بندی STRUCTPIN (ویندوز)

## خروجی‌ها
- `dist/STRUCTPIN/` — بستهٔ پوشه‌ای (PyInstaller، بدون نیاز به نصب Python). فایل اجرایی `STRUCTPIN.exe` و `_internal/`.
- `dist/STRUCTPIN/STRUCTPIN-manifest.json` — فهرست فایل‌های بسته با SHA-256 (فهرست توزیع؛ **نه** هویت موتور محاسباتی).
- `installer/output/STRUCTPIN-Setup-<نسخه>.exe` — نصاب Inno Setup (نصب برای کاربر جاری، بدون مدیر).

## ساخت روی ویندوز
پیش‌نیازها: Python 3.12 (64-bit)، Inno Setup 6 (فقط برای نصاب).
```powershell
python -m pip install -r requirements-test.txt
python -m pip install pyinstaller==6.10.0
python packaging\build.py --installer
```
`build.py` ابتدا بستهٔ مجوزها را بررسی می‌کند، سپس PyInstaller را با `packaging\structpin.spec` اجرا می‌کند،
سپس `check_package.py` بسته را بررسی و خودآزمایی آن را اجرا می‌کند، و در پایان (با `--installer`) نصاب را می‌سازد.

## بررسی‌ها
- `check_licenses.py`: MANIFEST با هش فایل‌ها، و یکسانی `THIRD_PARTY_LICENSES.md` با نسخهٔ بسته.
- `check_package.py`: وجود فایل اجرایی، فونت‌ها، متن‌های مجوز، افزونهٔ پلتفرم Qt؛ نبود پوشه‌های توسعه؛ اجرای `STRUCTPIN --selftest` از خود بسته.
- خودآزمایی (`src/structpin/selftest.py`): تحلیل، ذخیره/بازخوانی JSON، CSV، PDF فارسی با فونت همراه، فونت و مجوزهای همراه، و ساخت پنجرهٔ رابط.

## نصاب
- نصب برای کاربر جاری در `%LOCALAPPDATA%\Programs\STRUCTPIN` (بدون UAC)؛ امکان نصب برای همه در صفحهٔ انتخاب.
- حذف از «Apps & features» یا `unins000.exe`. پروژه‌های کاربر حذف نمی‌شوند.
- نصب بی‌صدا: `STRUCTPIN-Setup-<نسخه>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=<مسیر>`

## مجوزها
متن‌های مجوز و اطلاعیه در `src/structpin/assets/licenses` (با MANIFEST.json). نصاب اطلاعیه را در `packaging/NOTICE-installer.txt` نشان می‌دهد.
