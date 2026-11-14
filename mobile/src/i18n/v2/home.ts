/** Console v2 wording for the "home" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.home.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.home.greetingMorning': 'Good morning, {name}.',
  'v2.home.greetingAfternoon': 'Good afternoon, {name}.',
  'v2.home.greetingEvening': 'Good evening, {name}.',
  'v2.home.lead': 'Ask in plain words — I’ll open the right screen.',
  'v2.home.open': 'Open →',
  'v2.home.opened': 'Opened {screen}',
  'v2.home.inToday': '/ {expected} in today',
  'v2.home.notArrived': '{count} not arrived',
  'v2.home.late': '{count} late',
  'v2.home.attNotRecorded': 'Attendance is not being recorded, so there is no count to show.',
  'v2.home.attNobody': 'Nobody is expected today, so there is nothing to count.',
  'v2.home.onSite': 'on site now',
  'v2.home.busiestPct': 'Busiest: {area} at {pct}%',
  'v2.home.busiestCount': 'Busiest: {area}, {count} people',
  'v2.home.notCounted': 'Not counted: {areas}. The total leaves them out.',
  'v2.home.noCounting': 'No camera is counting people right now.',
  'v2.home.carsToday': 'cars in today',
  'v2.home.lastRead': 'last read {time}',
  'v2.home.unknownPlates': '{count} unknown plates today',
  'v2.home.blacklisted': '{count} blacklisted',
  'v2.home.noPlates': 'Plates are not being counted right now.',
  'v2.home.attention': 'Needs your attention',
  'v2.home.attnCount': '{count} items',
  'v2.home.attnCountOne': '1 item',
  'v2.home.attnNone': 'Nothing needs your attention.',
  'v2.home.loading': 'Loading…',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.home.greetingMorning': 'صباح الخير يا {name}.',
  'v2.home.greetingAfternoon': 'مساء الخير يا {name}.',
  'v2.home.greetingEvening': 'مساء الخير يا {name}.',
  'v2.home.lead': 'اسأل بكلماتك — وسأفتح الشاشة المناسبة.',
  'v2.home.open': 'فتح ←',
  'v2.home.opened': 'تم فتح {screen}',
  'v2.home.inToday': '/ {expected} حاضر اليوم',
  'v2.home.notArrived': '{count} لم يصلوا',
  'v2.home.late': '{count} متأخرون',
  'v2.home.attNotRecorded': 'الحضور غير مسجَّل حاليًا، لذا لا يوجد رقم لعرضه.',
  'v2.home.attNobody': 'لا أحد متوقَّع اليوم، فلا شيء يُحصى.',
  'v2.home.onSite': 'في الموقع الآن',
  'v2.home.busiestCount': 'الأكثر ازدحامًا: {area}، {count} شخصًا',
  'v2.home.notCounted': 'غير محسوبة: {areas}. المجموع لا يشملها.',
  'v2.home.noCounting': 'لا توجد كاميرا تعدّ الأشخاص الآن.',
  'v2.home.noPlates': 'لا تُحصى اللوحات الآن.',
  'v2.home.busiestPct': 'الأكثر ازدحامًا: {area} {pct}%',
  'v2.home.carsToday': 'سيارة دخلت اليوم',
  'v2.home.lastRead': 'آخر قراءة {time}',
  'v2.home.unknownPlates': '{count} لوحات غير معروفة اليوم',
  'v2.home.blacklisted': '{count} محظورة',
  'v2.home.attention': 'يحتاج انتباهك',
  'v2.home.attnCount': '{count} عناصر',
  'v2.home.attnCountOne': 'عنصر واحد',
  'v2.home.attnNone': 'لا شيء يحتاج انتباهك.',
  'v2.home.loading': 'جارٍ التحميل…',
};
