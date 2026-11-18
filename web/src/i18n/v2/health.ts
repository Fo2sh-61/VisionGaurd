/** Console v2 wording for the "health" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.health.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  // System health
  'v2.health.running': 'Running',
  'v2.health.allWell': 'Everything is recording and being analysed.',
  'v2.health.notAnalysed': '{count} cameras are not being analysed',
  'v2.health.notAnalysedOne': '1 camera is not being analysed',
  'v2.health.shared': 'one detection, read by every feature that needs it — counted once',
  'v2.health.noSignal': 'NO SIGNAL',
  'v2.health.offline': 'Offline',
  'v2.health.allAnswering': 'Every camera is answering.',

  // Camera sources
  'v2.health.whereIsIt': 'Where is it',
  'v2.health.rtspAddress': 'RTSP address',
  'v2.health.noArea': 'No area yet',
  'v2.health.scanLead': 'Looks for ONVIF cameras and recorders on the network. Takes about a minute.',
  'v2.health.rateHelp': 'How often the models look — not how smooth the picture is. 2 or 3 a second is plenty for counting people. Keep 5 where a moment matters, like a moving plate. Doubling this doubles what the camera costs.',
  'v2.health.pathLead': 'Every brand writes the stream path differently, so it cannot be guessed. Choose or type the one this camera uses — it is checked before the camera is added.',
  'v2.health.recorderLead': 'This is a recorder with several cameras. Add it with Add DVR / NVR, so each channel is checked and named.',
  'v2.health.addAsRecorder': 'Add as recorder',
  'v2.health.checkAndAdd': 'Check and add',
  'v2.health.checking': 'Checking…',
  'v2.health.noAnswer': 'The camera did not answer: {reason}',
  'v2.health.removeFailed': 'Could not remove the camera: {reason}',
  'v2.health.needHost': 'Type the camera’s address first.',
  'v2.health.sourcesAdminOnly': 'Only an administrator can see and change the cameras and recorders.',
  'v2.health.sourcesUnreadable': 'The camera list could not be read: {reason}',
  'v2.health.removeAsk': 'Remove {name}?',
  'v2.health.removeYes': 'Yes, remove',
  'v2.health.defaultRtspName': 'RTSP stream',
  'v2.health.defaultCameraName': 'Camera {host}',

  // Settings
  'v2.health.clickToEdit': 'Click a value to change it — edits save on their own.',
  'v2.health.alertsReadOnly': 'Only an administrator can change who is alerted, and how.',
  'v2.health.zoneSub': 'When someone enters a restricted zone. A long visit is one message.',
  'v2.health.emailPlaceholder': 'name@company.example',
  'v2.health.languageSub': 'The language this account reads the console in. It follows you to any computer.',

  // Accounts
  'v2.health.roleAdmin': 'Admin',
  'v2.health.roleIt': 'IT',
  'v2.health.done': 'Done',
  'v2.health.activeNow': 'Active now',
  'v2.health.roleSaved': 'Role changed. It applies from their next request.',
  'v2.health.cap1': 'See alerts and camera views',
  'v2.health.cap2': 'View attendance and people records',
  'v2.health.cap3': 'Enrol faces',
  'v2.health.cap4': 'Edit the vehicle register',
  'v2.health.cap5': 'Export attendance and gate logs',
  'v2.health.cap6': 'Add or remove cameras and recorders',
  'v2.health.cap8': 'Draw, pause or delete zones and stations',
  'v2.health.cap7': 'Manage accounts',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.health.running': 'يعمل',
  'v2.health.noSignal': 'لا إشارة',
  'v2.health.offline': 'غير متصل',
  'v2.health.whereIsIt': 'أين هي',
  'v2.health.rtspAddress': 'عنوان RTSP',
  'v2.health.noArea': 'بلا منطقة بعد',
  'v2.health.scanLead': 'يبحث عن كاميرات ومسجلات ONVIF على الشبكة. يستغرق نحو دقيقة.',
  'v2.health.rateHelp': 'كم مرة تنظر النماذج — لا مدى سلاسة الصورة. 2 أو 3 في الثانية تكفي لعد الأشخاص. أبقِ 5 حيث تهم اللحظة، كلوحة متحركة. مضاعفة هذا تضاعف كلفة الكاميرا.',
  'v2.health.removeFailed': 'تعذّرت إزالة الكاميرا: {reason}',
  'v2.health.sourcesAdminOnly': 'المدير فقط يستطيع رؤية الكاميرات والمسجلات وتغييرها.',
  'v2.health.sourcesUnreadable': 'تعذّرت قراءة قائمة الكاميرات: {reason}',
  'v2.health.removeAsk': 'إزالة {name}؟',
  'v2.health.removeYes': 'نعم، أزل',
  'v2.health.defaultRtspName': 'بث RTSP',
  'v2.health.defaultCameraName': 'كاميرا {host}',
  'v2.health.clickToEdit': 'اضغط على أي قيمة لتغييرها — تُحفظ التعديلات تلقائيًا.',
  'v2.health.alertsReadOnly': 'المدير فقط يغيّر من يستلم التنبيهات وكيف.',
  'v2.health.zoneSub': 'عندما يدخل شخص منطقة محظورة. الزيارة الطويلة رسالة واحدة.',
  'v2.health.emailPlaceholder': 'name@company.example',
  'v2.health.languageSub': 'اللغة التي يقرأ بها هذا الحساب الواجهة. تتبعك إلى أي جهاز.',
  'v2.health.roleAdmin': 'مدير',
  'v2.health.roleIt': 'تقنية المعلومات',
  'v2.health.done': 'تم',
  'v2.health.activeNow': 'نشط الآن',
  'v2.health.roleSaved': 'تم تغيير الدور. يسري من طلبه التالي.',
  'v2.health.cap1': 'رؤية التنبيهات والكاميرات',
  'v2.health.cap2': 'عرض الحضور وسجلات الأشخاص',
  'v2.health.cap3': 'تسجيل الوجوه',
  'v2.health.cap4': 'تعديل سجل المركبات',
  'v2.health.cap5': 'تصدير الحضور وسجل البوابة',
  'v2.health.cap6': 'إضافة أو إزالة الكاميرات والمسجلات',
  'v2.health.cap8': 'رسم أو إيقاف أو حذف المناطق والمحطات',
  'v2.health.cap7': 'إدارة الحسابات',
};
