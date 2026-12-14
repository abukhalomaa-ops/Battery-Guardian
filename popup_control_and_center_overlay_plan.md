# خطة تنفيذ: التحكم في النوافذ المنبثقة وإنشاء شاشة تنبيه وسطية بدون حواف (Center Alert Overlay)

## نظرة عامة والهدف (Goal Description)
المطلوب إضافة خيارات تحكم متكاملة في شاشة الإعدادات للنافذة المنبثقة (Side Popup) التي تُنبه المستخدم عند انخفاض شحن البطارية أو وصولها لنسبة محددة أو اكتمال الشحن أو توصيل/فصل الشاحن، مع إضافة إمكانية التبديل بين هذه النافذة الجانبية وبين **شاشة تنبيه جديدة تظهر في منتصف الشاشة بدون حواف (Frameless Center Alert Overlay)**، تعمل بنظام Always-On-Top، وتستعرض رسالة التنبيه بخط وتصميم واضح ومميز وأيقونة بارزة، وتختفي تلقائياً بعد مدة محددة (افتراضياً 5 ثوانٍ أو حسب الإعدادات) مع تأثيرات حركية ناعمة.

---

## المكونات المتأثرة والتصميم التقني (Architecture & Design)

```mermaid
graph TD
    SettingsView[إعدادات التنبيهات في SettingsView] -->|تعديل الخيارات| SettingsManager[SettingsManager JSON]
    SettingsManager -->|حفظ الإعدادات| DefaultSettings[utils/constants.py]
    
    BatteryMonitor[مراقب البطارية BatteryMonitor] -->|حدث تنبيه| MainWindow[MainWindow: on_notification]
    MainWindow -->|فحص نمط التنبيه المختار| AlertRouter{alert_display_mode}
    
    AlertRouter -->|Side Popup| NotificationPopup[ui/widgets/notification_popup.py]
    AlertRouter -->|Center Overlay| CenterAlertOverlay[ui/widgets/center_alert_overlay.py - جديد]
    AlertRouter -->|Both| BothAlerts[تشغيل النمطين معاً]
    
    Theme[ui/theme.py] -->|تطبيق السمة والألوان| CenterAlertOverlay
    Theme -->|تطبيق السمة| NotificationPopup
```

---

## المقترحات والتغييرات التفصيلية (Proposed Changes)

### 1. ثوابت وإعدادات التنبيه الجديدة
#### [MODIFY] [constants.py](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/utils/constants.py)
إضافة المفاتيح الافتراضية التالية إلى قاموس `DEFAULT_SETTINGS`:
- `"popup_notifications_enabled": True`: مفتاح تشغيل/تعطيل النوافذ المنبثقة العائمة (منفصل تماماً عن شريط التنبيه الداخلي للنافذة).
- `"alert_display_mode": "side_popup"`: نمط العرض المنبثق، ويدعم:
  - `"side_popup"`: النافذة الجانبية في زاوية الشاشة.
  - `"center_overlay"`: الشاشة الوسطية العائمة بدون حواف (On Top).
  - `"both"`: إظهار النافذة الجانبية والشاشة الوسطية معاً.
- `"popup_duration": 5`: مدة بقاء التنبيه بالثواني (الافتراضي 5 ثوانٍ، نطاق 2 إلى 30 ثانية).

---

### 2. ودجت شاشة التنبيه الوسطية بدون حواف
#### [NEW] [center_alert_overlay.py](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/ui/widgets/center_alert_overlay.py)
إنشاء ودجت `CenterAlertOverlay(QWidget)`:
- **خصائص النافذة**:
  - `Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus`
  - `Qt.WidgetAttribute.WA_TranslucentBackground`, `Qt.WidgetAttribute.WA_ShowWithoutActivating`
- **التصميم البصري (Rich Aesthetics)**:
  - حاوية بطاقة (`#centerAlertCard`) مع زوايا دائرية فاخرة (`border-radius: 20px`) وظل ناعم داكن ممتد (`QGraphicsDropShadowEffect`).
  - إطار مضيء ولون مميز بحسب مستوى الخطورة (أحمر للحرجة `critical`، برتقالي كهرماني للتحذير `warning`، أزرق/أخضر للوصول لنسبة الشحن واكتماله `info`).
  - أيقونة عريضة بحجم كبير (36px+) داخل شارة دائرية ملونة متناسقة.
  - **خط واضح ومميز**:
    - عنوان التنبيه (`#centerAlertTitle`): حجم خط 18-20px بخط Segoe UI / الخطوط العربية الحديثة، وزن عريض جداً (Bold 800) مع تباين عالي.
    - رسالة التنبيه (`#centerAlertMessage`): حجم خط 14-15px واضح للقراءة وسلس مع التفاف الكلمات.
    - شريط تقدم زمني أنيق أو مؤشر ناعم يوضح العد التنازلي للاختفاء التلقائي.
- **التفاعل والتحكم**:
  - مؤقت إخفاء تلقائي (`QTimer`) يعمل لمدة محددة بالثواني (افتراضياً 5 ثوانٍ).
  - تأثير تلاشي ناعم بالدخول والخروج (Fade-in & Fade-out) باستخدام `QPropertyAnimation` على `QGraphicsOpacityEffect`.
  - زر إغلاق سريع (✕) مع إمكانية النقر في أي مكان على البطاقة للفتح السريع للتطبيق أو الإغلاق.
  - إيقاف مؤقت للعد التنازلي عند وضع مؤشر الفأرة فوق النافذة (`enterEvent`) واستئنافه عند الابتعاد (`leaveEvent`).
  - دعم كامل للغات (RTL للعربية و LTR للإنجليزية) مع التموضع الدقيق في منتصف الشاشة الرئيسية النشطة.

---

### 3. تنسيقات السمة (Theme & Stylesheet)
#### [MODIFY] [theme.py](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/ui/theme.py)
إضافة أنماط CSS لـ `#centerAlertOverlay` و `#centerAlertCard` و `#centerAlertTitle` و `#centerAlertMessage`:
- خلفية معتمة بزجاجية عصرية متناسقة مع السمة الداكنة والفاتحة.
- حدود نيون متوهجة وفق درجات الخطورة (`severity="critical"`, `"warning"`, `"info"`).
- زر إغلاق أنيق متناسق.

---

### 4. خيارات التحكم في شاشة الإعدادات
#### [MODIFY] [settings_view.py](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/ui/settings_view.py)
تطوير بطاقة التنبيهات والإشعارات (`_build_notifications_card`):
- إضافة خيار تشغيل/تعطيل التنبيهات العائمة (`chk_popup_enabled`).
- إضافة قائمة اختيار منسدلة أنيقة (`combo_alert_mode`):
  1. نافذة منبثقة جانبية (في زاوية الشاشة)
  2. شاشة عائمة في المنتصف بدون حواف (Center Overlay)
  3. كلاهما معاً
- إضافة أو ربط تحكم مدة بقاء التنبيه بالثواني (`spin_popup_duration`).
- إضافة زر **"معاينة واختبار التنبيه"** (`btn_preview_alert_style`) لتجربة النمط المختار فوراً دون الحاجة لانتظار تغير نسبة البطارية.
- تحديث `retranslate_ui()` لدعم التبديل الحي بين اللغتين العربية والإنجليزية لكافة الخيارات الجديدة.

---

### 5. إدارة وتوجيه التنبيهات في النافذة الرئيسية
#### [MODIFY] [main_window.py](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/ui/main_window.py)
- تهيئة كل من `NotificationPopup` و `CenterAlertOverlay` ككائنات دائمة وجاهزة.
- تطبيق السمات النشطة عليهما عند تغيير السمة في `apply_theme()`.
- تحديث دالة إظهار التنبيهات المنبثقة:
  - التحقق من `popup_notifications_enabled`.
  - توجيه التنبيه إما إلى `notification_popup` أو `center_alert` أو كلاهما بحسب قيمة `alert_display_mode`.
  - تمرير المدة المحددة بالثواني بدقة.
- إضافة استدعاء إخفاء الشاشة الوسطية في `force_exit()` لضمان عدم بقائها عالقة عند إغلاق التطبيق.

---

### 6. ملفات الترجمة (Localization)
#### [MODIFY] [ar.json](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/localization/ar.json) & [en.json](file:///c:/Users/Android%20Studio/Desktop/Next/Battery%20Guardian/localization/en.json)
إضافة النصوص والمفاتيح:
- `enable_popup_alerts`: تفعيل النوافذ المنبثقة العائمة للتنبيهات / Enable floating popup alerts
- `alert_display_mode`: نمط وموقع ظهور التنبيه / Alert display style
- `alert_mode_side`: نافذة منبثقة جانبية (في الزاوية) / Side popup (corner docked)
- `alert_mode_center`: شاشة عائمة في المنتصف بدون حواف / Center frameless overlay
- `alert_mode_both`: إظهار النمطين معاً / Show both styles
- `preview_popup_btn`: معاينة نمط التنبيه / Preview alert style
- `popup_duration`: مدة بقاء التنبيه المنبثق (ثوانٍ) / Alert display duration (seconds)

---

## خطة التحقق والاختبار (Verification Plan)

### 1. الاختبارات المؤتمتة (Automated Tests)
- تشغيل اختبارات المشروع عبر `pytest`:
  ```bash
  python -m pytest -k "not test_downsampled_chart_keeps_peaks_and_dips"
  ```
- إضافة اختبارات وحدة في `tests/test_battery_guardian.py`:
  - اختبار إنشاء `CenterAlertOverlay` وإظهار التنبيه وإخفائه.
  - اختبار مفاتيح الإعدادات الجديدة في `SettingsManager` والقيم الافتراضية.
  - اختبار توجيه التنبيهات وفق الإعداد (`side_popup` مقابل `center_overlay` مقابل `both`).

### 2. التحقق اليدوي (Manual Verification)
- فتح شاشة الإعدادات والتحقق من وجود عناصر التحكم الجديدة.
- الضغط على زر معاينة التنبيه لتجربة الشاشة الوسطية بدون حواف والتأكد من:
  - ظهورها في منتصف الشاشة بدقة وعلى أعلى مستوى (On Top).
  - خط واضح ومميز وتصميم عصري بارز بدون حواف.
  - اختفائها تلقائياً بعد 5 ثوانٍ بنعومة.
  - اختبار زر الإغلاق والتفاعل بالنقر.
- التبديل إلى "نافذة منبثقة جانبية" وتجربة المعاينة للتحقق من ظهورها في الزاوية السفلى.
- التبديل بين اللغتين العربية والإنجليزية والتأكد من سلامة الاتجاهات والنصوص.
