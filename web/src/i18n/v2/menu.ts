/** Console v2 wording for The account menu and the Ask rail (spec 029).
 *  Keys are `v2.menu.*`. English is complete; Arabic is draft until a native
 *  speaker reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity).
 *  Spelling: "licence", as everywhere else in this repository. */

export const en = {
  'v2.menu.logOut': 'Log out',
  'v2.menu.settings': 'Settings',
  'v2.menu.language': 'Language',
  'v2.menu.help': 'Help centre',
  'v2.menu.upgrade': 'Upgrade plan',
  'v2.menu.yourPlan': 'Your plan',
  'v2.menu.planFree': 'Free',
  'v2.menu.planPro': 'Pro',
  'v2.menu.learn': 'Learn more',
  'v2.menu.lmHow': 'How it works',
  'v2.menu.lmHonest': 'Honest by design',
  'v2.menu.lmMobile': 'Mobile app',
  'v2.menu.lmAbout': 'About us',
  'v2.menu.lmTrust': 'Trust & privacy',
  'v2.menu.lmPrivacy': 'Privacy policy',
  'v2.menu.serial': 'S/N {s}',
  'v2.menu.askHide': 'Hide Ask',
  'v2.menu.askOpen': 'Open Ask VisionGuard',
  'v2.menu.askShort': 'Ask',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.menu.logOut': 'تسجيل الخروج',
  'v2.menu.settings': 'الإعدادات',
  'v2.menu.language': 'اللغة',
  'v2.menu.help': 'مركز المساعدة',
  'v2.menu.upgrade': 'ترقية الخطة',
  'v2.menu.yourPlan': 'خطتك',
  'v2.menu.planFree': 'مجانية',
  'v2.menu.planPro': 'برو',
  'v2.menu.learn': 'اعرف المزيد',
  'v2.menu.lmHow': 'كيف يعمل',
  'v2.menu.lmHonest': 'شفاف بطبيعته',
  'v2.menu.lmMobile': 'تطبيق الموبايل',
  'v2.menu.lmAbout': 'من نحن',
  'v2.menu.lmTrust': 'الثقة والخصوصية',
  'v2.menu.lmPrivacy': 'سياسة الخصوصية',
  'v2.menu.serial': 'الرقم التسلسلي {s}',
  'v2.menu.askHide': 'إخفاء اسأل',
  'v2.menu.askOpen': 'فتح اسأل VisionGuard',
  'v2.menu.askShort': 'اسأل',
};
