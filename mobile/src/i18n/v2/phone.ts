/** Phone v2 wording (spec 030): the words only the phone's own screens use —
 *  its Tools and More lists, the back button, the live cameras strip.
 *  Keys are `v2.phone.*`. From the phone design's copy tables, with "school"
 *  made "site" and "license" made "licence". Arabic is draft until a native
 *  speaker reviews it (spec 008). Shared byte-for-byte with mobile/
 *  (check_parity): the console never reads these, but every wording file is
 *  one copy so `keys.ts` stays the same in both apps. */

export const en = {
  'v2.phone.back': 'Back',
  'v2.phone.toolsLead': 'Each answers one question, with the footage right there.',
  'v2.phone.paused': 'Paused',
  'v2.phone.pausedSub': 'Paused · the Pro licence ended',
  'v2.phone.appearance': 'Appearance',
  'v2.phone.helpInfo': 'Help & info',
  'v2.phone.noAlerts': 'Nothing needs your attention.',
  'v2.phone.attB': 'Who arrived, who’s missing',
  'v2.phone.popB': 'How many, anywhere',
  'v2.phone.platesB': 'Cars in, cars out',
  'v2.phone.zonesB': 'Areas that must stay empty',
  'v2.phone.stationsB': 'Places that must stay staffed',
  'v2.phone.healthB': 'Cameras, recorders and the AI server',
  'v2.phone.settingsB': 'Your site, your alerts',
  'v2.phone.accountsB': 'Who can sign in',
  'v2.phone.planFreeSub': 'Car plates, Work stations and unlimited Ask',
  'v2.phone.liveCams': 'Live cameras',
  'v2.phone.downSince': 'Down since {time}',
  'v2.phone.newChat': 'New chat',
  'v2.phone.recOnly': 'Recording only',
  'v2.phone.pfRec': 'It keeps recording. Nothing is analysed on it.',
  'v2.phone.openIn': 'Open in {s}',
  'v2.phone.pfNowOnly': 'This screen shows the current reading only. History is in {s}.',
  'v2.phone.thisCam': 'This camera',
  'v2.phone.tapEdit': 'Tap Edit to change a value — edits save on their own.',
  'v2.phone.drawLeadZone': 'Tap the picture to place each corner of the area that must stay empty. At least {n} points.',
  'v2.phone.drawLeadStation': 'Tap the picture to place each corner of the work station - the floor where the worker stands. At least {n} points.',
  'v2.phone.drawPicture': 'Camera picture. Tap to place a corner of the area.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.phone.back': 'رجوع',
  'v2.phone.toolsLead': 'كل أداة تجيب عن سؤال واحد، والتسجيل أمامك.',
  'v2.phone.paused': 'متوقفة',
  'v2.phone.pausedSub': 'متوقفة · انتهى ترخيص برو',
  'v2.phone.appearance': 'المظهر',
  'v2.phone.helpInfo': 'المساعدة والمعلومات',
  'v2.phone.noAlerts': 'لا شيء يحتاج انتباهك.',
  'v2.phone.attB': 'من وصل ومن غاب',
  'v2.phone.popB': 'كم شخصًا وأين',
  'v2.phone.platesB': 'سيارات تدخل وتخرج',
  'v2.phone.zonesB': 'أماكن يجب أن تبقى فارغة',
  'v2.phone.stationsB': 'أماكن يجب ألا تخلو',
  'v2.phone.healthB': 'الكاميرات والمسجلات وخادم الذكاء الاصطناعي',
  'v2.phone.settingsB': 'موقعك وتنبيهاتك',
  'v2.phone.accountsB': 'من يمكنه تسجيل الدخول',
  'v2.phone.planFreeSub': 'لوحات السيارات ومحطات العمل واسأل بلا حد',
  'v2.phone.liveCams': 'الكاميرات المباشرة',
  'v2.phone.downSince': 'متوقفة منذ {time}',
  'v2.phone.newChat': 'محادثة جديدة',
  'v2.phone.recOnly': 'تسجيل فقط',
  'v2.phone.pfRec': 'تواصل التسجيل. لا يُحلَّل عليها شيء.',
  'v2.phone.openIn': 'فتح في {s}',
  'v2.phone.pfNowOnly': 'تعرض هذه الشاشة القراءة الحالية فقط. السجل في {s}.',
  'v2.phone.thisCam': 'هذه الكاميرا',
  'v2.phone.tapEdit': 'اضغط «تعديل» لتغيير أي قيمة — تُحفظ التعديلات تلقائيًا.',
  'v2.phone.drawLeadZone': 'اضغط على الصورة لوضع كل ركن من المنطقة اللي لازم تفضل فاضية. {n} نقاط على الأقل.',
  'v2.phone.drawLeadStation': 'اضغط على الصورة لوضع كل ركن من محطة الشغل - الأرض اللي العامل بيقف عليها. {n} نقاط على الأقل.',
  'v2.phone.drawPicture': 'صورة الكاميرا. اضغط لوضع ركن من المنطقة.',
};
