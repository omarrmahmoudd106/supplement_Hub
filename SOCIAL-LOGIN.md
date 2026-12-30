# تفعيل تسجيل الدخول بحساب Google أو Facebook

تسجيل الدخول العادي شغال من غير أي مفاتيح إضافية. كل خدمة بتظهر لوحدها بعد ضبط إعداداتها وإعادة النشر. الكود بيستخدم رابط المتجر التالي افتراضيًا.

`https://supplement-hub-seven.vercel.app`

## Google

1. افتح [Google Cloud](https://console.cloud.google.com/auth/clients) واعمل مشروع أو اختار مشروع المتجر. في Google Auth Platform كمّل بيانات التطبيق والجمهور وبيانات التواصل. ضيف حسابات الاختبار لو التطبيق في وضع Testing.
2. من Clients اختار Create client وبعدين اختار Web application.
3. في Authorized JavaScript origins ضيف `https://supplement-hub-seven.vercel.app` من غير مسار أو شرطة في الآخر. الموقع بيستخدم نافذة Google وتأكيد الهوية على السيرفر. مش محتاج تضيف Redirect URI لتدفق Google ده.
4. انسخ Client ID وحطه في Vercel باسم `GOOGLE_CLIENT_ID`. الكود مش محتاج Google Client Secret.
5. [إعدادات Google الرسمية](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) و[التحقق من الهوية](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).

## Facebook

1. افتح [Meta for Developers](https://developers.facebook.com/apps/) وأنشئ تطبيق بيدعم Facebook Login. فعّل تسجيل الدخول على الويب وكمّل بيانات التطبيق ووسيلة التواصل.
2. اكتب رابط المتجر في Site URL. في إعدادات Facebook Login أضف الرابط ده حرفيًا في Valid OAuth Redirect URIs.

   `https://supplement-hub-seven.vercel.app/auth/facebook/callback`

3. راجع صفحة [الخصوصية وحذف البيانات](https://supplement-hub-seven.vercel.app/privacy) وخصّصها لاستخدامك قبل فتح التطبيق للجمهور. فيها خطوات إزالة الحساب من Profile. استخدم رابطها في سياسة الخصوصية وتعليمات حذف البيانات لو مناسب لإعدادات تطبيقك.
4. ضيف App ID وApp Secret في Vercel باسم `FACEBOOK_APP_ID` و`FACEBOOK_APP_SECRET`. خزن السر في إعدادات السيرفر بس. التطبيق بيطلب public_profile وبيستخدم معرّف الحساب فقط.
5. جرّب حساب له دور في التطبيق خلال التطوير. قبل الإتاحة العامة كمّل أي متطلبات ظاهرة في لوحة Meta وانشر التطبيق. [دليل Meta](https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow/).

## النشر والتجربة

1. افتح [متغيرات مشروع Vercel](https://vercel.com/omarr-mahmoudd/supplement-hub/settings/environment-variables)، واختار Production. سيب مفاتيح الأدمن والتخزين الحالية زي ما هي. لو الدومين اتغير حدّث `PUBLIC_ORIGIN` والعناوين المسجلة عند الشركتين.
2. بعد إضافة المفاتيح اعمل Redeploy **للنسخة الجديدة اللي فيها social.py**. اتأكد إن المشروع المتصل على GitHub فيه نفس الإصدار قبل أي نشر من الفرع الرئيسي.
3. افتح [صفحة الدخول](https://supplement-hub-seven.vercel.app/login) في نافذة خاصة. جرّب تسجيل الدخول والخروج والرجوع بنفس الحساب. جرّب كمان إلغاء الدخول، والرجوع للطلب بعد تسجيل الدخول من السلة.
4. الحساب الاجتماعي مستقل عن حساب المتجر حتى لو البريد واحد. أول تسجيل دخول بيعمل حساب مشتري. استخدم حساب الأدمن العادي لإدارة المتجر. متحطّش أي مفاتيح أو باسورد في الريبو أو الشات.
