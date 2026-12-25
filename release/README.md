# مجلد الإصدار / Release assets

هذا المجلد جاهز لرفع البرنامج إلى GitHub. يحتوي على:

- `installers/` — نسخ ملفات التثبيت المبنية (مرفوعة إلى GitHub Releases وغير مرفوعة إلى Git): `AjoubyPDF_Setup_win10.exe` و`AjoubyPDF_Setup_win7.exe`.
- `AjoubyPDF-1.8.1-source.zip` — أرشيف المصدر النظيف للإصدار 1.8.1.
- `SHA256SUMS.txt` — بصمات SHA-256 لكل ملف إصدار، بمسارات نسبية إلى هذا المجلد.
- سكربت `scripts/release_security.py` للتحقق من البصمات وتجهيز التوقيع الاختياري.

> **حالة التوقيع:** الملفات الحالية غير موقّعة رقمياً. لا توصف أي ملفات بأنها
> موقّعة إلا بعد توقيعها فعلياً بشهادة صالحة.

> ✅ **حالة الملفات الحالية:** هذا الإصدار 1.8.1 يتضمن مثبّتي Windows مبنيين
> بـ Inno Setup: `AjoubyPDF_Setup_win10.exe` (ويندوز 10/11، نحو 41 MB)
> و`AjoubyPDF_Setup_win7.exe` (ويندوز 7/8، نحو 33 MB)، وكلاهما **غير موقّع رقمياً**
> لأن شهادة توقيع غير متوفرة، ولا يوصف بأنه موقّع.
>
> `ProductVersion` في المثبّتين هو `1.8.1`. يرفض `package_release.py` أي مثبّت لا
> يطابق إصدار البرنامج، حتى لا تُنشر نسخة قديمة باسم 1.8.1.

---

## لماذا لا تُرفع ملفات EXE إلى Git؟

- المستودع يجب أن يبقى خفيفاً وسريع التنزيل.
- GitHub يعطي تحذيراً للملفات التي تتجاوز **50 MiB**، ويمنع ما يتجاوز **100 MiB**.
- ملف تثبيت ويندوز 10/11 حجمه نحو **39.3 MiB (41.2 MB)**، وملف ويندوز 7/8 نحو **31.3 MiB (32.8 MB)**.
- الطريقة القياسية هي إرفاق الملفات بصفحة **Releases**، وهي أسهل للزوار أيضاً.

---

## طريقة النشر على GitHub

### رفع المشروع أول مرة

من مجلد المشروع:

```bat
git init
git add .
git commit -m "Ajouby PDF 1.8.1"
git branch -M main
git remote add origin https://github.com/khadijaelqqol-cmd/AjoubyPDF.git
git push -u origin main
```

ملف `.gitignore` يستثني تلقائياً:

- `build/` و`dist/` و`Python38/` ومجلدات `tmp*`.
- ملفات التثبيت `release/installers/*.exe`.

لذلك لن يدخل إلى المستودع سوى الكود والتوثيق والصور. إذا استخدمت **GitHub Desktop**، أضف المجلد كمستودع محلي ثم ارفع التغييرات؛ سيحترم `.gitignore` أيضاً.

**بدون Git (رفع من موقع GitHub):**

```bat
python scripts\make_source_zip.py
```

1. فك ضغط `dist\AjoubyPDF-1.8.1-source.zip`.
2. افتح المستودع ← **Add file** ← **Upload files**.
3. اسحب محتويات مجلد `AjoubyPDF-1.8.1` (وليس المجلد نفسه إن أردت أن تكون الملفات في الجذر).
4. اكتب رسالة الحفظ واضغط **Commit changes**.

الأرشيف لا يحتوي على `build/` أو `dist/` أو `Python38/` أو ملفات EXE، وحجمه أقل من 1 MB.

### إنشاء الإصدار وإرفاق الملفات

1. افتح المستودع على GitHub.
2. اضغط **Releases** في الشريط الجانبي، ثم **Draft a new release**.
3. املأ:
   - **Tag**: `v1.8.1`
   - **Release title**: `AjoubyPDF 1.8.1`
   - **Description**: انسخ محتوى `SHA256SUMS.txt` وأضف سطراً تعريفياً:
     ```
     اجوبي PDF 1.8.1 — قارئ ومحرر PDF لويندوز — Windows 10/11 و Windows 7/8 (64-bit)
     ```
4. أرفق الملفات من `release/` إلى خانة **Attach binaries**:
   - `installers/AjoubyPDF_Setup_win10.exe`
   - `installers/AjoubyPDF_Setup_win7.exe`
   - `AjoubyPDF-1.8.1-source.zip`
   - `SHA256SUMS.txt`
5. اضغط **Publish release**.

بعد النشر ستعمل روابط README تلقائياً عبر:
`../../releases/latest` ← صفحة أحدث إصدار.

### باستخدام GitHub CLI (اختياري)

```bat
gh release create v1.8.1 ^
  release\installers\AjoubyPDF_Setup_win10.exe ^
  release\installers\AjoubyPDF_Setup_win7.exe ^
  release\AjoubyPDF-1.8.1-source.zip ^
  release\SHA256SUMS.txt ^
  --title "AjoubyPDF 1.8.1" ^
  --notes-file release\SHA256SUMS.txt
```

---

## تحديث الإصدار

بعد بناء نسخة جديدة:

```bat
scripts\build_win10.bat
scripts\build_win7.bat
scripts\build_installers.bat
python scripts\make_source_zip.py
python scripts\package_release.py
python scripts\release_security.py verify
```

ثم أنشئ إصداراً جديداً (مثل `v1.8.1`) وأرفق الملفات الجديدة. لا تُعد استخدام وسم إصدار قديم؛ أنشئ وسماً جديداً حتى يبقى السجل واضحاً.

---

## التحقق من الملفات

```powershell
Get-FileHash .\AjoubyPDF_Setup_win10.exe -Algorithm SHA256
Get-FileHash .\AjoubyPDF_Setup_win7.exe -Algorithm SHA256
```

أو من جذر المشروع:

```bat
python scripts\release_security.py verify
```

يقارن السكربت كل ملف في `release/` بالبيان، ويكشف الملفات المفقودة أو المعدّلة أو غير المدرجة.

---

## التوقيع الرقمي (اختياري)

لا يوجد توقيع افتراضي. عند توفر شهادة Code Signing حقيقية:

```bat
set AJOUBY_SIGN_CERT=C:\secure\ajouby.pfx
set AJOUBY_SIGN_PASSWORD=...
python scripts\release_security.py status
python scripts\release_security.py sign release\installers\*.exe
```

- يتطلب `signtool.exe` من Windows SDK أو تعيين `AJOUBY_SIGNTOOL`.
- للطوابع الزمنية يمكن تعيين `AJOUBY_TIMESTAMP_URL`.
- إذا لم توجد شهادة أو فشل التوقيع، يرفض السكربت الادعاء بأن الملف موقع.
- يمكن أيضاً تمرير `/DSIGNTOOL=<name>` إلى Inno Setup عند إعداد أداة توقيع في بيئته.

---

## بديل: Git LFS

إذا أردت وضع الملفات داخل المستودع نفسه بدلاً من Releases، استخدم Git LFS:

```bat
git lfs install
git lfs track "release/installers/*.exe"
git add .gitattributes
```

ثم أزل سطر الاستثناء من `.gitignore`. لكن **Releases أنسب للزوار** لأنهم يستطيعون التنزيل بنقرة واحدة دون تنزيل المستودع كاملاً.
