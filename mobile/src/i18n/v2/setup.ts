/** Wording for the one-time first-start page, "Create the administrator"
 *  (spec 038, empty start). Keys are `v2.setup.*`. English is complete; Arabic
 *  is draft until a native speaker reviews it (spec 008). The password label,
 *  the confirm field and the "not the same" sentence are the existing
 *  `v2.health.accPassword` and `login.*` keys, so this page and the accounts
 *  page can never disagree about the rules.
 *  Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.setup.title': 'Create the administrator',
  'v2.setup.lead': 'Nobody has an account on this VisionGuard yet. The first account is the Manager: it adds the cameras, the rooms and everyone else. This page is shown once.',
  'v2.setup.button': 'Create the administrator',
  'v2.setup.creating': 'Creating…',
  'v2.setup.accountsOff': 'Sign-in is not available on this box: {reason}',

  // Empty start: no cameras yet, and where they are added.
  'v2.setup.noCamTitle': 'No cameras yet',
  'v2.setup.noCamManager': 'Connect the first camera in System health, under Cameras & recorders. This page fills in once one is connected.',
  'v2.setup.noCamTeacher': 'No cameras have been added yet. Ask a manager to add one.',
  'v2.setup.noCamGo': 'Open Cameras & recorders',

  // Add-camera form: a camera plugged into this box.
  'v2.setup.modeUsb': 'Camera plugged into this box (USB)',
  'v2.setup.usbLead': 'Use a camera plugged into this computer. Number 0 is the first one it finds; if it shows the wrong camera, try 1.',
  'v2.setup.usbNumber': 'Camera number',
  'v2.setup.usbTest': 'Test camera',
  'v2.setup.defaultUsbName': 'USB camera',
};

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.setup.title': 'إنشاء حساب المدير',
  'v2.setup.lead': 'لا يوجد أي حساب على VisionGuard هذا بعد. الحساب الأول هو حساب المدير: يضيف الكاميرات والغرف وكل من عداه. تظهر هذه الصفحة مرة واحدة فقط.',
  'v2.setup.button': 'إنشاء حساب المدير',
  'v2.setup.creating': 'جارٍ الإنشاء…',
  'v2.setup.accountsOff': 'تسجيل الدخول غير متاح على هذا الجهاز: {reason}',

  'v2.setup.noCamTitle': 'لا توجد كاميرات بعد',
  'v2.setup.noCamManager': 'صِل أول كاميرا من حالة النظام، تحت «الكاميرات والمسجّلات». تمتلئ هذه الصفحة عند توصيل كاميرا.',
  'v2.setup.noCamTeacher': 'لم تُضف أي كاميرا بعد. اطلبي من المديرة إضافة واحدة.',
  'v2.setup.noCamGo': 'فتح الكاميرات والمسجّلات',

  'v2.setup.modeUsb': 'كاميرا موصولة بهذا الجهاز (USB)',
  'v2.setup.usbLead': 'استخدم كاميرا موصولة بهذا الحاسوب. الرقم 0 هو أول كاميرا يجدها؛ إن ظهرت كاميرا خاطئة جرّب 1.',
  'v2.setup.usbNumber': 'رقم الكاميرا',
  'v2.setup.usbTest': 'اختبار الكاميرا',
  'v2.setup.defaultUsbName': 'كاميرا USB',
};
