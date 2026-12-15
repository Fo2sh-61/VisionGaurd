/** Console v2 wording for the nursery console (spec 038, slice 1): the four
 *  pages that are not running yet, the Manager / Teacher words, the sidebar
 *  status card, the user menu and sign-in. Keys are `v2.nursery.*`, except the
 *  eight `nav.<id>.label|blurb` keys, which `keys.ts` demands for each new tool
 *  id (`rooms`, `incidents`, `pickup`, `insights`). English is complete; Arabic
 *  is draft until a native speaker reviews it (spec 008). Strings come from the
 *  design (notes/shell.md, notes/placeholders.md); a sentence the design does
 *  not have is marked "new" below and flagged to the owner.
 *  Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  // Sidebar rows for the new pages
  'nav.rooms.label': 'Rooms',
  'nav.rooms.blurb': 'Is a teacher with the children?',
  'nav.incidents.label': 'Incidents',
  'nav.incidents.blurb': 'What needed attention, and what was done',
  'nav.pickup.label': 'Pickup log',
  'nav.pickup.blurb': 'Which child left with which adult',
  'nav.insights.label': 'Insights',
  'nav.insights.blurb': 'How the nursery is doing over time',

  // Roles. The stored values stay `admin` and `it`; only the words change.
  'v2.nursery.roleManager': 'Manager',
  'v2.nursery.roleTeacher': 'Teacher',

  // "Not running yet" pages. The sentence is new: the design's own off-card
  // says a manager can switch the feature on, which is not true yet.
  'v2.nursery.rooms.title': 'Rooms',
  'v2.nursery.rooms.lead': 'Is every room safe right now? A room is OK when a teacher is with the children.',
  'v2.nursery.rooms.notRunning': 'Rooms isn’t running yet.',
  'v2.nursery.incidents.title': 'Incidents',
  'v2.nursery.incidents.lead': 'Everything that needed attention, with what was done.',
  'v2.nursery.incidents.notRunning': 'Incidents isn’t running yet.',
  'v2.nursery.pickup.title': 'Pickup log',
  'v2.nursery.pickup.lead': 'Which child left with which adult, and when. Faces are matched at the pickup door; VisionGuard only reports, the teacher decides.',
  'v2.nursery.pickup.notRunning': 'Pickup log isn’t running yet.',
  'v2.nursery.pickup.reason': 'Children are recognised at doors in a later step.',
  'v2.nursery.insights.title': 'Insights',
  'v2.nursery.insights.lead': 'How the nursery is doing over time.',
  'v2.nursery.insights.notRunning': 'Insights isn’t running yet.',
  'v2.nursery.notRunning.health': 'System health',

  // Sidebar status card
  'v2.nursery.statusCalm': '{name} is calm',
  'v2.nursery.statusCalmNoName': 'All is calm',
  'v2.nursery.statusCalmSub': 'Nothing needs you right now.',
  'v2.nursery.statusAttentionOne': '1 thing needs your attention',
  'v2.nursery.statusAttentionN': '{n} things need your attention',
  'v2.nursery.statusAttentionSub': 'Open the list on Home',
  'v2.nursery.statusDown': 'VisionGuard isn’t answering',
  'v2.nursery.statusDownSub': 'Last update {time}',

  // Top bar and the user menu
  'v2.nursery.downBanner': 'VisionGuard isn’t answering.',
  'v2.nursery.downBannerAt': 'VisionGuard isn’t answering. Last update {time}.',
  'v2.nursery.menuHealth': 'System health',
  'v2.nursery.menuAccounts': 'Accounts',
  'v2.nursery.menuSettings': 'Settings',
  'v2.nursery.menuSignOut': 'Sign out',
  'v2.nursery.menuDark': 'Dark theme',
  'v2.nursery.camsUpTeacher': '{up} of {total} cameras up',

  // Sign-in (the design's button reads "Sign in", Arabic "دخول")
  'v2.nursery.signInTitle': 'Sign in',
  'v2.nursery.signInButton': 'Sign in',
  'v2.nursery.signInNoSignup': 'A manager adds new accounts.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'nav.rooms.label': 'الغرف',
  'nav.rooms.blurb': 'هل معلمة مع الأطفال؟',
  'nav.incidents.label': 'الحوادث',
  'nav.incidents.blurb': 'ما احتاج انتباهًا، وما الذي فُعل',
  'nav.pickup.label': 'سجل الاستلام',
  'nav.pickup.blurb': 'أي طفل خرج مع أي شخص بالغ',
  'nav.insights.label': 'الرؤى',
  'nav.insights.blurb': 'كيف تسير الحضانة مع الوقت',

  'v2.nursery.roleManager': 'مديرة',
  'v2.nursery.roleTeacher': 'معلمة',

  'v2.nursery.rooms.title': 'الغرف',
  'v2.nursery.rooms.lead': 'هل كل غرفة آمنة الآن؟ تكون الغرفة بخير عندما تكون معلمة مع الأطفال.',
  'v2.nursery.rooms.notRunning': 'ميزة الغرف لا تعمل بعد.',
  'v2.nursery.incidents.title': 'الحوادث',
  'v2.nursery.incidents.lead': 'كل ما احتاج انتباهًا، وما الذي فُعل.',
  'v2.nursery.incidents.notRunning': 'الحوادث لا تعمل بعد.',
  'v2.nursery.pickup.title': 'سجل الاستلام',
  'v2.nursery.pickup.lead': 'أي طفل خرج مع أي شخص بالغ، ومتى. تتم مطابقة الوجوه عند باب الاستلام؛ VisionGuard يبلّغ فقط والمعلمة تقرر.',
  'v2.nursery.pickup.notRunning': 'سجل الاستلام لا يعمل بعد.',
  'v2.nursery.pickup.reason': 'يتم التعرّف على الأطفال عند الأبواب في خطوة لاحقة.',
  'v2.nursery.insights.title': 'الرؤى',
  'v2.nursery.insights.lead': 'كيف تسير الحضانة مع الوقت.',
  'v2.nursery.insights.notRunning': 'الرؤى لا تعمل بعد.',
  'v2.nursery.notRunning.health': 'حالة النظام',

  'v2.nursery.statusCalm': '{name} هادئة',
  'v2.nursery.statusCalmNoName': 'كل شيء هادئ',
  'v2.nursery.statusCalmSub': 'لا شيء يحتاجك الآن.',
  'v2.nursery.statusAttentionOne': 'أمر واحد يحتاج انتباهك',
  'v2.nursery.statusAttentionN': '{n} أمور تحتاج انتباهك',
  'v2.nursery.statusAttentionSub': 'افتح القائمة في الرئيسية',
  'v2.nursery.statusDown': 'VisionGuard لا يستجيب',
  'v2.nursery.statusDownSub': 'آخر تحديث {time}',

  'v2.nursery.downBanner': 'VisionGuard لا يستجيب.',
  'v2.nursery.downBannerAt': 'VisionGuard لا يستجيب. آخر تحديث {time}.',
  'v2.nursery.menuHealth': 'حالة النظام',
  'v2.nursery.menuAccounts': 'الحسابات',
  'v2.nursery.menuSettings': 'الإعدادات',
  'v2.nursery.menuSignOut': 'تسجيل الخروج',
  'v2.nursery.menuDark': 'المظهر الداكن',
  'v2.nursery.camsUpTeacher': '{up} من {total} كاميرا تعمل',

  'v2.nursery.signInTitle': 'تسجيل الدخول',
  'v2.nursery.signInButton': 'دخول',
  'v2.nursery.signInNoSignup': 'تضيف المديرة الحسابات الجديدة.',
};
