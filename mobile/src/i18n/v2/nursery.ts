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
  'v2.nursery.incidents.title': 'Incidents',
  'v2.nursery.incidents.lead': 'Everything that needed attention, with what was done.',
  'v2.nursery.pickup.title': 'Pickup log',
  'v2.nursery.pickup.lead': 'Which child left with which adult, and when. Faces are matched at the pickup door; VisionGuard only reports, the teacher decides.',
  'v2.nursery.insights.title': 'Insights',
  'v2.nursery.insights.lead': 'How the nursery is doing over time.',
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
  'v2.nursery.camsUpTeacher': '{up} of {total} cameras up',

  // Sign-in (the design's button reads "Sign in", Arabic "دخول")
  'v2.nursery.signInTitle': 'Sign in',
  'v2.nursery.signInButton': 'Sign in',
  'forgot.link': 'Forgot password?',
  'forgot.title': 'Forgot password',
  'forgot.lead': 'Type the email you sign in with. If it has an account on this box, a 6-digit code is emailed to it.',
  'forgot.send': 'Send code',
  'forgot.sending': 'Sending…',
  'forgot.back': 'Back to sign in',
  'forgot.onItsWay': 'If this email has an account on this box, a 6-digit code is on its way. It works for {minutes} minutes.',
  'forgot.haveCode': 'I already have a code',
  'forgot.typeCode': 'Type the newest 6-digit code from the email, and choose a new password.',
  'forgot.change': 'Change email',
  'forgot.code': 'Code',
  'forgot.newPassword': 'New password',
  'forgot.passwordHint': 'At least {min} characters.',
  'forgot.set': 'Set new password',
  'forgot.setting': 'Saving…',
  'forgot.resend': 'Send another code',
  'forgot.resendIn': 'Send another code in {seconds} seconds',
  'forgot.nothingArrived': 'Nothing arrived? Check spam, or ask VisionGuard support.',
  'forgot.noEmail': 'This box cannot send email yet. Ask VisionGuard support for a one-time password.',
  'forgot.needsUpdate': 'This box needs an update before it can do this. Ask VisionGuard support.',
  'forgot.offline': 'Cannot reach VisionGuard. Check the connection and try again.',
  'forgot.tooMany': 'Too many tries. Wait a while, then try again.',
  'forgot.badEmail': 'That does not look like an email address.',
  'forgot.badCode': 'That code is wrong or has expired. Ask for a new one.',
  'forgot.accountsOff': 'Accounts are not running on this box right now.',
  'forgot.failed': 'Something went wrong. Try again.',
  'signup.link': 'Sign up',
  'signup.title': 'Sign up',
  'signup.loading': 'Loading the form…',
  'signup.missing': 'The sign-up form could not be loaded here. Check the internet and try again, or create the account on vision-guard.org.',
  'signup.retry': 'Try again',
  'signup.create': 'Create it on vision-guard.org',
  'signup.done': 'Your account was created. VisionGuard will link it to your site.',
  'login.passwordChanged': 'Your password was changed. Sign in with the new password.',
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
  'v2.nursery.incidents.title': 'الحوادث',
  'v2.nursery.incidents.lead': 'كل ما احتاج انتباهًا، وما الذي فُعل.',
  'v2.nursery.pickup.title': 'سجل الاستلام',
  'v2.nursery.pickup.lead': 'أي طفل خرج مع أي شخص بالغ، ومتى. تتم مطابقة الوجوه عند باب الاستلام؛ VisionGuard يبلّغ فقط والمعلمة تقرر.',
  'v2.nursery.insights.title': 'الرؤى',
  'v2.nursery.insights.lead': 'كيف تسير الحضانة مع الوقت.',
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
  'v2.nursery.camsUpTeacher': '{up} من {total} كاميرا تعمل',

  'v2.nursery.signInTitle': 'تسجيل الدخول',
  'v2.nursery.signInButton': 'دخول',
  'forgot.link': 'نسيت كلمة المرور؟',
  'forgot.title': 'نسيت كلمة المرور',
  'forgot.lead': 'اكتب البريد الذي تدخل به. لو كان له حساب على هذا الجهاز، سيصله رمز من 6 أرقام.',
  'forgot.send': 'أرسل الرمز',
  'forgot.sending': 'جارٍ الإرسال…',
  'forgot.back': 'الرجوع لتسجيل الدخول',
  'forgot.onItsWay': 'لو كان لهذا البريد حساب على هذا الجهاز، فالرمز المكوّن من 6 أرقام في الطريق إليه. يعمل لمدة {minutes} دقائق.',
  'forgot.haveCode': 'لدي رمز بالفعل',
  'forgot.typeCode': 'اكتب أحدث رمز من 6 أرقام وصل إلى البريد، واختر كلمة مرور جديدة.',
  'forgot.change': 'تغيير البريد',
  'forgot.code': 'الرمز',
  'forgot.newPassword': 'كلمة المرور الجديدة',
  'forgot.passwordHint': '{min} حرفًا على الأقل.',
  'forgot.set': 'احفظ كلمة المرور الجديدة',
  'forgot.setting': 'جارٍ الحفظ…',
  'forgot.resend': 'أرسل رمزًا آخر',
  'forgot.resendIn': 'أرسل رمزًا آخر بعد {seconds} ثانية',
  'forgot.nothingArrived': 'لم يصل شيء؟ راجع البريد المزعج، أو اطلب المساعدة من دعم VisionGuard.',
  'forgot.noEmail': 'هذا الجهاز لا يستطيع إرسال البريد بعد. اطلب من دعم VisionGuard كلمة مرور لمرة واحدة.',
  'forgot.needsUpdate': 'هذا الجهاز يحتاج تحديثًا قبل أن يفعل هذا. اطلب المساعدة من دعم VisionGuard.',
  'forgot.offline': 'لا يمكن الوصول إلى VisionGuard. افحص الاتصال وحاول مرة أخرى.',
  'forgot.tooMany': 'محاولات كثيرة. انتظر بعض الوقت ثم حاول مرة أخرى.',
  'forgot.badEmail': 'هذا لا يبدو بريدًا إلكترونيًا.',
  'forgot.badCode': 'الرمز غير صحيح أو انتهت مدته. اطلب رمزًا جديدًا.',
  'forgot.accountsOff': 'الحسابات لا تعمل على هذا الجهاز الآن.',
  'forgot.failed': 'حدث خطأ. حاول مرة أخرى.',
  'signup.link': 'إنشاء حساب',
  'signup.title': 'إنشاء حساب',
  'signup.loading': 'جارٍ تحميل النموذج…',
  'signup.missing': 'تعذّر تحميل نموذج إنشاء الحساب هنا. تأكد من الإنترنت وحاول مرة أخرى، أو أنشئ الحساب على vision-guard.org.',
  'signup.retry': 'حاول مرة أخرى',
  'signup.create': 'أنشئه على vision-guard.org',
  'signup.done': 'تم إنشاء حسابك. سيربطه فريق VisionGuard بموقعك.',
  'login.passwordChanged': 'تم تغيير كلمة المرور. سجّل الدخول بكلمة المرور الجديدة.',
};
