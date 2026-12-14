; ==============================================================================
;  Battery Guardian - Inno Setup Installer Script
;  سكربت إنشاء المُثبِّت (Setup/Installer) لبرنامج "حارس البطارية"
;
;  المتطلبات | Requirements
;    * Inno Setup 6.0 أو أحدث (متوافق مع 6.0 - 6.5)
;      https://jrsoftware.org/isdl.php
;    * ابنِ الملف التنفيذي أولاً | Build the EXE first:
;          build.bat   ->   dist\BatteryGuardian\BatteryGuardian.exe
;
;  طريقة البناء | How to build the installer
;    * شغّل build_installer.bat  (أو)
;    * "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" BatteryGuardian.iss
;    الناتج: Output\BatteryGuardian-1.0.0-Setup.exe
;
;  ملاحظات | Notes
;    - حدّث AppVersion هنا مع APP_VERSION في utils/constants.py
;      Keep AppVersion in sync with APP_VERSION in utils/constants.py
;    - المعالج يظهر بالعربية تلقائياً إذا وُجد ملف Languages\Arabic.isl
;      (يأتي مع Inno Setup 6.5.0+)، وإلا يعمل المثبّت بالإنجليزية فقط.
;      The wizard is Arabic when Languages\Arabic.isl exists (bundled with
;      Inno Setup 6.5.0+); otherwise it falls back to English only.
;    - الملف محفوظ بترميز UTF-8 with BOM ليطبع النص العربي على كل إصدارات Inno 6.
; ==============================================================================

#define AppName        "Battery Guardian"
#define AppNameAr      "حارس البطارية"
#define AppVersion     "1.0.0"
#define AppVersionNum  "1.0.0.0"
#define AppPublisher   "Battery Guardian Team"
#define AppURL         "https://github.com/battery-guardian/battery-guardian"
#define AppExeName     "BatteryGuardian.exe"
#define SourceDir      "dist\BatteryGuardian"
#define IconFile       "assets\icons\app_icon.ico"

; اضبطها على 0 لمنع واجهة المعالج العربية مهما كانت النسخة.
; Set to 0 to force an English-only wizard regardless of what is available.
#define IncludeArabicWizard 1

[Setup]
; معرّف ثابت للبرنامج - لا تغيّره بعد النشر (يُستخدم لتحديث/إزالة النسخ السابقة)
; A stable AppId - do not change it after shipping: it drives upgrade/uninstall.
AppId={{34FD0451-F852-4C05-9C55-468973F96103}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
VersionInfoVersion={#AppVersionNum}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExeName}
OutputDir=Output
OutputBaseFilename=BatteryGuardian-{#AppVersion}-Setup
SetupIconFile={#IconFile}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; البنية: x64compatible في 6.3+ و x64 في ما قبلها
; Architecture identifiers: x64compatible on 6.3+, x64 on older compilers.
#if VER >= EncodeVer(6,3,0)
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#else
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
#endif
; البرنامج يحتاج Windows 10 أو أحدث
MinVersion=10.0
; تثبيت للمستخدم الحالي بدون صلاحيات إدارية، مع إمكانية الترقية لتثبيت عام
; Per-user install by default (no UAC); the user may switch to an all-users install.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
; إغلاق النسخة العاملة تلقائياً إذا كانت تحجب الملفات
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
#if IncludeArabicWizard && FileExists(CompilerPath + "Languages\Arabic.isl")
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startupentry"; Description: "{cm:TaskStartup}"; GroupDescription: "{cm:TaskGroupApp}"; Flags: unchecked
Name: "removedata"; Description: "{cm:TaskRemoveData}"; GroupDescription: "{cm:TaskGroupUninstall}"; Flags: unchecked

[Files]
; مخرجات PyInstaller (onedir): الملف التنفيذي + مجلد _internal
; PyInstaller "onedir" output: the executable plus its _internal payload.
; (أي ملف CSV ناتج عن تصدير المستخدم بجانب البناء لا يُضمَّن في المُثبِّت)
Source: "{#SourceDir}\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; تشغيل تلقائي اختياري - نفس القيمة التي يديرها البرنامج بنفسه
; Optional auto-start entry: the very same value the app toggles in its Settings.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "BatteryGuardian"; ValueData: """{app}\{#AppExeName}"""; Tasks: startupentry; Flags: uninsdeletevalue
; إزالة تشغيل البدء عند إلغاء التثبيت حتى لو فُعّل من داخل البرنامج
; Always clear the auto-start value on uninstall, even if it was enabled from the app.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "BatteryGuardian"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; الإعدادات وقاعدة البيانات والسجلات موجودة في %LOCALAPPDATA%\BatteryGuardian
; Settings, battery history and logs live in %LOCALAPPDATA%\BatteryGuardian.
Type: filesandordirs; Name: "{localappdata}\BatteryGuardian"; Tasks: removedata

[CustomMessages]
TaskGroupApp=Application options
TaskStartup=Start {#AppName} automatically with Windows
TaskGroupUninstall=Uninstall options
TaskRemoveData=Also delete settings, battery history and logs
english.TaskGroupApp=Application options
english.TaskStartup=Start {#AppName} automatically with Windows
english.TaskGroupUninstall=Uninstall options
english.TaskRemoveData=Also delete settings, battery history and logs
arabic.TaskGroupApp=خيارات البرنامج
arabic.TaskStartup=تشغيل {#AppNameAr} تلقائياً مع بدء تشغيل Windows
arabic.TaskGroupUninstall=خيارات إلغاء التثبيت
arabic.TaskRemoveData=حذف الإعدادات وسجل البطارية وملفات السجل أيضاً

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Result := '';
  NeedsRestart := False;

  // البرنامج يبقى عادةً في شريط المهام (Tray) ويقفل ملفه التنفيذي،
  // لذا نغلقه قبل استبدال الملفات لتجنّب فشل النسخ.
  // A running copy stays locked in the tray, so close it before copying files.
  if Exec('taskkill.exe', '/IM {#AppExeName} /F', '', SW_HIDE,
          ewWaitUntilTerminated, ResultCode) then
    Sleep(700);
end;
