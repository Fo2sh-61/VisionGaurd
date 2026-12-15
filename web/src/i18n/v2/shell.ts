/** Console v2 wording for the "shell" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.shell.*`, except the two `nav.cameras.*` keys: they are the sidebar
 *  label and blurb for the new `cameras` tool id, which `keys.ts` demands under
 *  the `nav.<tool>.label` shape. English is complete; Arabic is draft until a
 *  native speaker reviews it (spec 008). Shared byte-for-byte with mobile/
 *  (check_parity). */

export const en = {
  // Sidebar and menus
  'nav.cameras.label': 'Cameras',
  'nav.cameras.blurb': 'Every camera, one camera, the wall',
  'v2.shell.healthNav': 'System health',
  'v2.shell.roleAdmin': 'Manager',
  'v2.shell.switchLang': 'العربية',

  // Top bar
  'v2.shell.camsUp': '{up} of {total} cameras up',
  'v2.shell.noCameras': 'No cameras set up',
  'v2.shell.engineHostJetson': 'Jetson',
  'v2.shell.engineHostPc': 'This PC',
  'v2.shell.engineHostUnknown': 'Engine: not stated',

  // Alert bell
  'v2.shell.markRead': 'Mark all read',

  // Panels, chips, boot
  'v2.shell.close': 'Close',
  'v2.shell.checkingSession': 'Checking your session…',
  'v2.shell.engineWaiting': 'The engine is not answering yet. It may still be starting. We keep trying on our own.',
  'v2.shell.tryNow': 'Try now',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'nav.cameras.label': 'الكاميرات',
  'nav.cameras.blurb': 'كل الكاميرات، كاميرا واحدة، الجدار',
  'v2.shell.healthNav': 'حالة النظام',
  'v2.shell.roleAdmin': 'مديرة',
  'v2.shell.switchLang': 'English',

  'v2.shell.camsUp': '{up} من {total} كاميرا تعمل',
  'v2.shell.noCameras': 'لا توجد كاميرات مُعدّة',
  'v2.shell.engineHostJetson': 'Jetson',
  'v2.shell.engineHostPc': 'هذا الكمبيوتر',
  'v2.shell.engineHostUnknown': 'المحرّك: غير مذكور',

  'v2.shell.markRead': 'تعليم الكل كمقروء',

  'v2.shell.close': 'إغلاق',
  'v2.shell.checkingSession': 'جارٍ التحقق من جلستك…',
  'v2.shell.engineWaiting': 'المحرّك لا يردّ بعد، وقد يكون ما زال يبدأ التشغيل. نحاول من جديد تلقائيًا.',
  'v2.shell.tryNow': 'حاول الآن',
};
