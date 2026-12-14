أريد منك إنشاء برنامج سطح مكتب احترافي ومتطور باللغة Python لمراقبة بطارية الكمبيوتر المحمول، مع واجهة رسومية حديثة وأنيقة باستخدام PyQt6.

اسم البرنامج المقترح: Battery Guardian ويمكن استخدام اسم عربي مناسب عند تفعيل اللغة العربية.

الهدف: إنشاء برنامج متكامل لمراقبة حالة البطارية بشكل مستمر، وإرسال تنبيهات للمستخدم عند وصول نسبة الشحن إلى مستويات محددة أو انخفاضها إلى مستويات محددة، مع توفير نظام إعدادات شامل يسمح للمستخدم بالتحكم الكامل في جميع التنبيهات وسلوك البرنامج.

1. التقنيات المطلوبة

استخدم التقنيات التالية:

Python 3.11 أو أحدث إصدار مستقر مناسب.

PyQt6 لبناء الواجهة الرسومية.

psutil للحصول على معلومات البطارية والنظام.

SQLite لتخزين الإعدادات والسجل عند الحاجة.

نظام Logging احترافي لتسجيل الأخطاء والأحداث.

استخدام مكتبات Windows المناسبة لإشعارات النظام الحديثة عند تشغيل البرنامج على Windows.

استخدام QSystemTrayIcon لدعم العمل بجوار الساعة.

يجب كتابة المشروع بطريقة منظمة وقابلة للصيانة والتطوير مستقبلًا.

اجعل التطبيق يعمل على Windows بشكل أساسي، مع تصميم يسمح بإضافة دعم Linux مستقبلًا دون إعادة كتابة المشروع بالكامل.

2. التصميم العام للبرنامج

أريد واجهة حديثة جدًا وأنيقة وبسيطة، تشبه تطبيقات Windows الحديثة.

يجب أن يكون التصميم:

Modern UI

Minimal

Clean

Professional

سريع وخفيف

سهل الاستخدام

منظم

مناسب للمستخدم العادي والمتقدم

يجب دعم:

الوضع النهاري Light Mode

الوضع الليلي Dark Mode

إمكانية اختيار الوضع تلقائيًا حسب إعدادات النظام

انتقالات وحركات بسيطة وناعمة عند الحاجة

أيقونات واضحة وحديثة

ألوان مناسبة للحالة الطبيعية والتحذير والخطر

تصميم Responsive قدر الإمكان

تجنب الواجهة المزدحمة.

3. الشاشة الرئيسية Dashboard

أنشئ شاشة رئيسية تعرض معلومات البطارية في شكل واضح وجميل.

يجب عرض:

نسبة البطارية الحالية بشكل كبير وواضح.

حالة البطارية: 

Charging

Discharging

Fully Charged

Plugged In

Unknown

الوقت التقريبي المتبقي للبطارية عند توفره.

الوقت التقريبي حتى اكتمال الشحن عند توفره.

مصدر الطاقة الحالي.

حالة الشحن.

معدل تفريغ أو شحن البطارية إذا أمكن حسابه.

اسم الجهاز.

حالة البطارية الصحية إن أمكن الحصول عليها.

آخر تحديث للبيانات.

اعرض نسبة البطارية أيضًا باستخدام عنصر بصري جميل مثل:

Battery Ring / Battery Progress / Battery Card

ويجب أن يتغير مظهره حسب النسبة.

مثال:

100% → حالة ممتازة 50% → حالة طبيعية 20% → تحذير 10% → خطر

لكن يجب أن تكون الألوان قابلة للتخصيص من الإعدادات.

4. المراقبة المستمرة

يجب أن يقوم البرنامج بمراقبة البطارية في الخلفية بشكل مستمر.

يجب أن تكون فترة التحديث قابلة للتعديل من الإعدادات، مثل:

5 ثوانٍ

10 ثوانٍ

30 ثانية

دقيقة

5 دقائق

مع خيار:

Automatic

بحيث يختار البرنامج فترة مناسبة لتقليل استهلاك الموارد.

يجب ألا يؤدي البرنامج إلى استهلاك ملحوظ للمعالج أو الذاكرة.

5. نظام التنبيهات

أنشئ نظام Notifications متطور وقابل للتخصيص بشكل كامل.

تنبيه انخفاض البطارية

السماح للمستخدم باختيار النسبة التي عندها يتم إرسال التنبيه.

مثل:

10% 15% 20% 25% 30%

مع إمكانية إدخال قيمة مخصصة.

مثال:

عند انخفاض البطارية إلى 20%:

"Battery level is low: 20%"

وبالعربية:

"مستوى البطارية منخفض: 20%"

تنبيه الشحن

إمكانية إنشاء تنبيه عند الوصول إلى نسبة معينة أثناء الشحن.

مثال:

80% 90% 95% 100%

مثال:

"Battery reached 90%"

تنبيه الشحن الكامل

عند الوصول إلى 100% أو النسبة المحددة بواسطة المستخدم:

"Battery is fully charged."

تنبيه فصل الشاحن

عند فصل الشاحن:

"Power adapter disconnected."

تنبيه توصيل الشاحن

عند توصيل الشاحن:

"Power adapter connected."

6. نظام Notifications متقدم

يجب أن تحتوي الإعدادات على تحكم كامل في التنبيهات.

السماح للمستخدم بتشغيل أو تعطيل كل نوع من التنبيهات بشكل مستقل:

Low Battery Notification

Critical Battery Notification

Charging Notification

Fully Charged Notification

Charger Connected

Charger Disconnected

Battery Percentage Change

Startup Notification

Error Notifications

ويجب أن يستطيع المستخدم:

تشغيل الصوت أو إيقافه.

تحديد صوت التنبيه.

تحديد مدة ظهور التنبيه.

تحديد مستوى أولوية التنبيه.

منع تكرار نفس التنبيه.

تحديد الحد الأدنى للفاصل بين التنبيهات.

اختبار التنبيه من صفحة الإعدادات.

7. نظام منع تكرار التنبيهات

مهم جدًا:

لا تقم بإرسال نفس التنبيه كل عدة ثوانٍ.

أنشئ نظامًا ذكيًا يمنع تكرار الإشعار.

مثلًا:

عند انخفاض البطارية إلى 20%:

أرسل إشعارًا مرة واحدة.

ولا ترسل نفس الإشعار مرة أخرى إلا إذا:

ارتفعت البطارية فوق الحد.

ثم عادت وانخفضت إليه مرة أخرى.

ونفس الفكرة مع تنبيهات الشحن.

يجب أن يكون هذا السلوك قابلًا للتحكم من الإعدادات.

8. تنبيهات مخصصة لكل مستوى

أضف إمكانية إنشاء عدة مستويات للتنبيه.

مثال:

Low Battery: 20%

Very Low: 10%

Critical: 5%

ويمكن للمستخدم تغييرها أو تعطيل أي مستوى.

ويجب تغيير شكل وأولوية الإشعار حسب خطورة الحالة.

9. إعدادات متقدمة للبطارية

أضف صفحة Battery Settings تحتوي على:

Low Battery Threshold

Critical Battery Threshold

Charging Threshold

Full Charge Threshold

Monitoring Interval

Enable/Disable Monitoring

Enable/Disable Notifications

Notification Cooldown

Notification Sound

Notification Duration

ويجب التحقق من صحة القيم ومنع إدخال قيم غير منطقية.

مثال:

Critical Battery يجب ألا تكون أكبر من Low Battery.

10. العمل بجوار الساعة System Tray

يجب أن يدعم البرنامج العمل في:

Windows System Tray

عند الضغط على زر إغلاق النافذة:

السماح للمستخدم بالاختيار بين:

إغلاق البرنامج نهائيًا.

تصغير البرنامج إلى System Tray.

في System Tray يجب أن تظهر قائمة عند الضغط بالزر الأيمن تحتوي على:

Open Dashboard

Battery Status

Settings

Pause Monitoring

Enable Notifications

Disable Notifications

Exit

ويجب أن تعرض أيقونة البرنامج في System Tray حالة البطارية بطريقة واضحة إن أمكن.

11. التشغيل مع Windows Startup

أضف إعدادًا باسم:

Start with Windows

عند تفعيله:

يبدأ البرنامج تلقائيًا مع تشغيل Windows.

وعند تعطيله:

لا يبدأ البرنامج تلقائيًا.

يجب تنفيذ ذلك بطريقة آمنة ومنظمة، ويفضل استخدام آلية Startup الخاصة بالمستخدم الحالي بدلًا من طلب صلاحيات Administrator دون حاجة.

12. التشغيل في الخلفية

أضف الخيارات التالية:

Start minimized

Start in tray

Show dashboard on startup

Minimize to tray

Close to tray

Exit completely

ويجب حفظ الإعدادات.

13. صفحة Settings

أنشئ صفحة إعدادات احترافية مقسمة إلى أقسام واضحة:

General

Start with Windows

Start minimized

Minimize to tray

Close to tray

Monitoring interval

Battery

Low battery threshold

Critical threshold

Charging threshold

Full charge threshold

Notifications

Enable notifications

Enable sound

Notification cooldown

Enable specific notification types

Test notification

Appearance

Light

Dark

System

Accent color

Compact mode

Language

العربية

English

Advanced

Logging

Debug mode

Reset settings

Clear history

Restore defaults

14. دعم اللغة العربية والإنجليزية

يجب أن يدعم البرنامج بالكامل:

العربية و English

يجب ألا تكون الترجمة مقتصرة على الشاشة الرئيسية فقط، بل يجب ترجمة:

الأزرار

الإعدادات

الرسائل

الإشعارات

القوائم

رسائل الخطأ

Tooltips

System Tray Menu

عند اختيار العربية:

يجب دعم RTL بشكل صحيح.

عند اختيار الإنجليزية:

يجب استخدام LTR.

يجب بناء نظام Translation منظم ليسهل إضافة لغات أخرى مستقبلًا.

لا تضع النصوص مباشرة داخل الكود بطريقة غير منظمة.

15. حفظ الإعدادات

يجب حفظ جميع إعدادات المستخدم بحيث تبقى بعد إغلاق البرنامج وإعادة تشغيله.

يمكن استخدام:

SQLite

أو QSettings عندما يكون ذلك أفضل.

اجعل بنية التخزين منظمة وقابلة للتطوير.

16. سجل البطارية

أضف صفحة:

Battery History

تعرض معلومات مثل:

الوقت

نسبة البطارية

حالة الشحن

Plugged / Unplugged

Charging / Discharging

ويمكن عرضها في:

جدول

رسم بياني بسيط

مع إمكانية اختيار:

Today Last 24 Hours Last 7 Days Last 30 Days

17. الرسم البياني

أضف Chart احترافيًا لعرض تغير نسبة البطارية مع الوقت.

يجب أن يكون التصميم جميلًا ومتوافقًا مع Dark Mode وLight Mode.

عند وضع المؤشر على نقطة:

اعرض:

Time

Battery Percentage

Status

ويجب ألا يؤثر الرسم البياني على أداء التطبيق.

18. معلومات البطارية المتقدمة

اعرض جميع المعلومات المتاحة من النظام، مثل:

Battery Percentage

Charging Status

Time Remaining

Power Plugged

Battery Health إن كانت متاحة

Battery technology إن كانت متاحة

Battery capacity إن أمكن

Current state

Last update

مع إخفاء أي بيانات غير مدعومة على الجهاز بدلًا من عرض أخطاء.

19. نظام الألوان الديناميكي

اجعل حالة البطارية واضحة بصريًا.

مثال:

Battery Normal → لون طبيعي

Battery Low → لون تحذيري

Battery Critical → لون خطر

Battery Charging → لون مناسب للشحن

Battery Full → لون مناسب للاكتمال

لكن لا تجعل الألوان ثابتة بالكامل، وأضف إمكانية تخصيص Theme من الإعدادات.

20. شاشة About

أنشئ صفحة:

About Battery Guardian

تحتوي على:

اسم البرنامج

الإصدار

وصف البرنامج

Python

PyQt6

معلومات المطور

GitHub URL كخيار يمكن تغييره

زر Check for Updates كميزة اختيارية

21. البحث عن التحديثات

صمم النظام بطريقة تسمح مستقبلًا بإضافة:

Automatic Update System

وفي النسخة الحالية يمكن إنشاء واجهة:

Check for Updates

حتى لو لم يتم تفعيل نظام التحديث الفعلي.

22. الأمان والاستقرار

يجب أن يكون البرنامج:

Stable

Lightweight

Fast

Secure

Error tolerant

يجب معالجة جميع الأخطاء المحتملة.

إذا كانت معلومات البطارية غير متوفرة:

لا ينهار البرنامج.

اعرض رسالة مناسبة مثل:

"Battery information is currently unavailable."

وسجل الخطأ في Log File.

23. Logging

أضف نظام Logging احترافيًا.

أنشئ مجلد:

logs

وسجل:

Application startup

Application shutdown

Battery state changes

Notifications

Errors

Exceptions

Settings changes المهمة

مع عدم تسجيل أي معلومات حساسة.

24. بنية المشروع

لا تضع كل الكود في ملف Python واحد.

أنشئ Architecture منظمة مثل:

BatteryGuardian/ │ ├── main.py ├── requirements.txt ├── README.md ├── config/ ├── assets/ │ ├── icons/ │ └── sounds/ ├── core/ │ ├── battery_monitor.py │ ├── notification_manager.py │ ├── settings_manager.py │ ├── startup_manager.py │ └── logger.py ├── ui/ │ ├── main_window.py │ ├── dashboard.py │ ├── settings_window.py │ ├── history_window.py │ ├── about_window.py │ └── widgets/ ├── localization/ │ ├── ar.json │ └── en.json ├── database/ │ └── database_manager.py └── utils/ ├── helpers.py └── constants.py

يمكن تعديل البنية عند وجود تصميم أفضل، ولكن يجب الحفاظ على فصل المسؤوليات.

25. البرمجة بطريقة احترافية

استخدم:

Classes

Type hints

Docstrings

Enums عند الحاجة

Signals / Slots في PyQt6

Threading أو QThread عند الحاجة

عدم تنفيذ العمليات الثقيلة على واجهة المستخدم

Clean Code

SOLID principles قدر الإمكان

Error Handling

Dependency Management

لا تستخدم كودًا عشوائيًا أو حلولًا مؤقتة.

26. تحديث البيانات بدون تجميد الواجهة

يجب أن تستمر مراقبة البطارية بشكل دوري دون تجميد GUI.

استخدم:

QTimer

أو

QThread

حسب الحاجة.

يجب ألا تصبح الواجهة غير مستجيبة أثناء التحديث.

27. شاشة البداية

أضف Splash Screen بسيطة وأنيقة عند بدء البرنامج، ويمكن أن تحتوي على:

Battery Guardian

Monitoring your battery smarter.

مع انتقال سلس إلى الشاشة الرئيسية.

يمكن تعطيل Splash Screen من الإعدادات.

28. البحث عن مشاكل البطارية

أضف قسمًا اختياريًا:

Battery Diagnostics

يعرض:

هل الجهاز متصل بالشاحن؟

هل البطارية منخفضة؟

هل البطارية ممتلئة؟

هل الجهاز يعمل على البطارية؟

هل توجد معلومات بطارية غير متاحة؟

مع رسائل مفهومة للمستخدم.

29. تجربة المستخدم

يجب أن يكون المستخدم قادرًا على:

فتح البرنامج لأول مرة → اختيار اللغة → اختيار Theme → ضبط مستويات التنبيه → تفعيل Start with Windows → استخدام البرنامج مباشرة.

اجعل الإعدادات بسيطة ولا تطلب من المستخدم معرفة برمجية.

30. متطلبات التصميم

لا تستخدم تصميمًا قديمًا يشبه برامج Windows القديمة.

أريد تصميمًا حديثًا شبيهًا بتطبيقات سطح المكتب الحديثة.

استخدم:

Cards

Sidebar

Rounded corners

Modern buttons

Modern switches

Progress indicators

Clean typography

Adequate spacing

Icons

ويجب أن يكون Dark Mode جميلًا فعلًا وليس مجرد تحويل الخلفية إلى الأسود.

31. الوصول وسهولة الاستخدام

أضف:

Tooltips

Keyboard shortcuts الأساسية

نصوص واضحة

أحجام مناسبة

Contrast جيد

إمكانية استخدام البرنامج بدون الاعتماد الكامل على الألوان وحدها.

32. متطلبات الأداء

يجب أن يكون البرنامج منخفض استهلاك الموارد.

حاول تقليل:

CPU Usage

RAM Usage

Disk writes

ولا تقم بتسجيل بيانات البطارية كل ثانية في قاعدة البيانات إلا عند الحاجة.

يمكن استخدام استراتيجية تسجيل ذكية.

33. اختبارات البرنامج

أنشئ اختبارات أساسية للمكونات المهمة مثل:

Battery Monitor

Threshold Detection

Notification Cooldown

Settings Manager

Localization

Startup Manager

ويجب أن تكون الاختبارات قابلة للتشغيل.

34. ملف Requirements

أنشئ:

requirements.txt

ويجب تحديد المكتبات المطلوبة بوضوح.

35. README

أنشئ README.md احترافيًا يحتوي على:

وصف البرنامج

المميزات

المتطلبات

Installation

Running

Build

Project structure

Troubleshooting

License

36. إنشاء ملف EXE

اجعل المشروع جاهزًا لتحويله إلى تطبيق Windows مستقل.

استخدم:

PyInstaller

وقم بإضافة ملف إعداد مثل:

build.bat

أو سكربت Python يقوم بإنشاء EXE.

يجب أن يعمل البرنامج على جهاز Windows لا يحتوي على Python بعد إنشاء EXE.

اسم الملف النهائي المقترح:

BatteryGuardian.exe

37. أيقونة البرنامج

أضف تصميمًا احترافيًا لأيقونة البرنامج ويمكن وضعها في:

assets/icons/

ويجب استخدامها في:

نافذة البرنامج

System Tray

EXE

38. التعامل مع الحالات الخاصة

يجب مراعاة:

أجهزة لا تحتوي على بطارية.

Desktop PC.

بطارية لا تدعم بعض المعلومات.

Battery percentage = None.

Time remaining unavailable.

تغير حالة الشاحن بسرعة.

Sleep / Hibernate.

Resume from Sleep.

تشغيل البرنامج أكثر من مرة.

ويجب منع تشغيل أكثر من نسخة واحدة من البرنامج قدر الإمكان.

39. Single Instance

اجعل البرنامج Single Instance.

إذا حاول المستخدم تشغيل البرنامج مرة أخرى:

بدل تشغيل نسخة ثانية، قم بإظهار النسخة الموجودة وإعادتها من System Tray إلى الواجهة.

40. التحكم السريع من System Tray

أضف عناصر تحكم سريعة:

Battery: 78%

Charging

Notifications: ON

Monitoring: ON

Dark Mode

Pause Monitoring

Settings

Exit

41. تحسينات إضافية مميزة

أضف ميزات اختيارية تجعل البرنامج أكثر احترافية، مثل:

Battery protection mode

Smart charge reminder

Charging session tracking

Daily battery statistics

Notification history

Estimated battery drain rate

Low battery emergency reminder

Quiet Hours

Do Not Disturb notifications

Temporary notification mute

Automatic theme based on Windows theme

Custom notification thresholds

Reset settings

Export battery history to CSV

لا تضف أي ميزة قد تتحكم فعليًا في شحن البطارية Hardware إلا إذا كان الجهاز ونظام التشغيل يسمحان بذلك بشكل آمن وموثق.

42. Quiet Hours

أضف إمكانية تحديد فترة لا تظهر خلالها التنبيهات.

مثال:

22:00 → 07:00

مع خيار:

Enable Quiet Hours

ويجب أن يستمر البرنامج في المراقبة حتى أثناء Quiet Hours، ولكن لا يرسل Notifications إلا في الحالات الحرجة إذا اختار المستخدم ذلك.

43. Notification History

أنشئ صفحة تعرض آخر التنبيهات:

الوقت

نوع التنبيه

مستوى البطارية

الحالة

مع زر:

Clear History

44. تصدير البيانات

أضف إمكانية تصدير سجل البطارية إلى:

CSV

ويجب أن يحتوي الملف على:

Date Time Battery Percentage Charging Status Power Source

45. المطلوب منك عند إنشاء المشروع

لا تكتفِ بشرح الفكرة.

أريد منك إنشاء المشروع فعليًا وإعطائي:

جميع ملفات المشروع.

الكود الكامل لكل ملف.

requirements.txt

README.md

ملفات الترجمة العربية والإنجليزية.

الأيقونات والعناصر الضرورية أو أماكنها.

سكربت Build لإنشاء EXE.

اختبارات أساسية.

شرح طريقة تثبيت وتشغيل المشروع.

شرح طريقة إنشاء EXE.

شرح طريقة تشغيله مع Windows.

شرح طريقة اختبار جميع أنواع التنبيهات.

46. قاعدة مهمة جدًا في تنفيذ المشروع

لا تستخدم:

Placeholder code

TODO بدون تنفيذ

Functions فارغة

Fake battery data

Fake notifications

يجب أن تكون جميع الوظائف الأساسية حقيقية وقابلة للتشغيل.

عند وجود وظيفة تعتمد على نظام Windows، قم بتنفيذها بطريقة مناسبة لـ Windows مع معالجة حالة عدم توفرها.

47. جودة الكود

قبل تقديم المشروع:

راجع الأخطاء البرمجية.

تأكد من صحة Imports.

تأكد من توافق PyQt6.

تأكد من عدم وجود Circular Imports.

تأكد من عمل الإشارات Signals / Slots.

تأكد من أن جميع الإعدادات تحفظ وتستعاد.

تأكد من عمل اللغة العربية RTL.

تأكد من Dark / Light Theme.

تأكد من System Tray.

تأكد من Notifications.

تأكد من Startup.

تأكد من عدم تجمد الواجهة.

تأكد من معالجة الاستثناءات.

48. طريقة إخراج النتيجة

ابدأ أولًا بعرض:

Architecture المشروع.

قائمة المميزات.

قائمة المكتبات.

تصميم الواجهة وصفحاتها.

ثم أنشئ ملفات المشروع بالكامل.

بعد ذلك اعرض الكود ملفًا ملفًا بشكل مرتب.

عند الانتهاء، أعطني خطوات واضحة جدًا لتشغيل المشروع على Windows من الصفر:

python -m venv .venv .venv\Scripts\activate pip install -r requirements.txt python main.py 

ثم خطوات إنشاء EXE باستخدام PyInstaller.

49. المبدأ الأساسي للبرنامج

أريد أن تكون النتيجة النهائية برنامجًا يبدو كمنتج تجاري حقيقي، وليس مشروعًا تعليميًا بسيطًا.

البرنامج يجب أن يكون:

Modern + Elegant + Lightweight + Reliable + Customizable + Bilingual + Professional

واسم المنتج:

Battery Guardian

ويجب أن تكون تجربة الاستخدام بالكامل متناسقة بين:

Dashboard Settings Battery History Notifications System Tray Dark Mode Light Mode Arabic English

ابدأ بتنفيذ المشروع كاملًا وفق هذه المواصفات، مع كتابة كود نظيف ومنظم وقابل للتوسعة والصيانة.

