# 🗺️ Branch Optimizer — إعادة توزيع الفروع على المديرين

تطبيق ويب بـ **Python + Streamlit** يعيد توزيع مجموعة فروع على مجموعة مديرين
بأقل إجمالي مسافة سفر ممكنة، مع الالتزام الصارم بعدد الفروع المسموح لكل مدير
(Max Branches) — من غير ما يتغيّر هذا العدد إطلاقًا.

## المميزات

- رفع ملفات Excel/CSV للفروع والمديرين.
- حساب مسافة القيادة الفعلية عبر **Google Maps Distance Matrix API** (اختياري)،
  أو مسافة مستقيمة (Haversine) كبديل تلقائي لو مفيش مفتاح API.
- خوارزمية **Integer Linear Programming (PuLP/CBC)** تحل مشكلة التوزيع بشكل
  مضبوط (Capacitated Assignment) — تضمن توزيع كل فرع لمدير واحد بالظبط، وكل
  مدير ياخد عدده المحدد بالظبط، مع تقليل إجمالي المسافات.
- جدول نتائج تفاعلي + خريطة Folium ملوّنة حسب المدير.
- تصدير النتائج كملف Excel.

## هيكل المشروع

```
branch-optimizer/
├── app.py                  # التطبيق الرئيسي (Streamlit UI)
├── optimizer.py             # خوارزمية الـ ILP
├── distance_utils.py        # حساب المسافات (Google API + Haversine)
├── export_utils.py          # تصدير Excel
├── requirements.txt
├── .streamlit/
│   ├── config.toml
│   └── secrets.toml.example
└── sample_data/
    ├── branches_sample.xlsx   # بياناتك (80 فرع) جاهزة للتجربة
    └── managers_sample.xlsx   # المديرين الستة بإحداثياتهم والعدد الحالي لكل واحد
```

## تشغيل محلي

```bash
python -m venv venv
source venv/bin/activate        # على ويندوز: venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

هيفتح على `http://localhost:8501`.

## شكل البيانات المطلوبة

**ملف الفروع** (أعمدة، الترتيب مش مهم، وأسماء بديلة زي "Shop Name" مقبولة):

| Branch | Lat | Lng |
|---|---|---|
| EXP Kanater | 30.196895 | 31.1328 |

**ملف المديرين**:

| Manager | Lat | Lng | MaxBranches |
|---|---|---|---|
| Ahmed Bahgat | 29.906444 | 30.978861 | 18 |

⚠️ **مجموع عمود `MaxBranches` لازم يساوي بالظبط عدد صفوف ملف الفروع**، وإلا التطبيق
هيرفض التشغيل ويوضحلك الفرق بالأرقام.

جرّب فورًا بالبيانات الجاهزة في `sample_data/` (دي نفس بياناتك الحالية: 80 فرع
على 6 مديرين، بنفس التوزيع الحالي كـ Max Branches).

## 🔑 مفتاح Google Maps API

- التطبيق بياخد المفتاح من خانة إدخال في الواجهة (Sidebar) في وقت التشغيل فقط —
  **مفيش تخزين للمفتاح في الكود أو في أي ملف**.
- لازم يكون مفعّل عليه **Distance Matrix API** في Google Cloud Console، ومربوط
  بـ Billing Account (Google بتديك quota مجاني شهري، لكن لازم تفعّل الفوترة).
- **مهم جدًا للأمان:**
  1. لو المفتاح ظهر في أي مكان علني (شات، GitHub، إلخ) — اعمل **Regenerate**
     فورًا من [Google Cloud Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials).
  2. قيّد المفتاح الجديد بـ **API restrictions** (Distance Matrix API فقط)
     و **Application restrictions** (IP addresses الخاصة بسيرفر النشر لو ثابتة،
     أو ضع Quota يومي منخفض كحماية إضافية).
  3. لا ترفع أي مفتاح حقيقي على GitHub. الملف `.streamlit/secrets.toml` موجود
     في `.gitignore` لهذا السبب.

## رفع المشروع على GitHub

```bash
cd branch-optimizer
git init
git add .
git commit -m "Initial commit: branch optimizer app"
git branch -M main
git remote add origin https://github.com/<username>/<repo-name>.git
git push -u origin main
```

## النشر (Deployment)

### ⚠️ ملحوظة مهمة عن Vercel
Vercel مبنية أساسًا لتطبيقات **Next.js / serverless functions** قصيرة العمر،
ومش بتدعم تطبيقات **Streamlit** بشكل أصلي (Streamlit محتاج سيرفر Python شغال
باستمرار (WebSocket) مش function بتشتغل وتقفل). لو حاولت تعمل deploy للتطبيق
ده على Vercel هيفشل أو يشتغل بشكل غير مستقر.

**البدائل الموصى بها (مجانية وسهلة، ومصممة لـ Streamlit):**

### 1) Streamlit Community Cloud (الأسهل والموصى بها) ⭐
1. ارفع الكود على GitHub (زي فوق).
2. روح [share.streamlit.io](https://share.streamlit.io) وسجّل دخول بحساب GitHub.
3. اضغط **New app** → اختار الـ repo → main file: `app.py` → Deploy.
4. (اختياري) لو عايز تحط المفتاح كـ default بدل الكتابة اليدوية: من إعدادات
   التطبيق → **Secrets** → الصق نفس شكل `secrets.toml.example`.

### 2) Render.com
1. أنشئ **New Web Service** واربطه بالـ GitHub repo.
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`

### 3) Railway.app
مشابه لـ Render — اربط الـ repo، وحط Start Command زي فوق.

---

لو فعلاً محتاج الفرونت إند يكون على Vercel (React/Next.js)، الحل هيكون معمارية
مختلفة تمامًا: Frontend على Vercel + Backend (الخوارزمية) كـ API منفصل على
سيرفر بايثون (Render/Railway/Fly.io) — قولّي لو عايز النسخة دي بدل Streamlit.
