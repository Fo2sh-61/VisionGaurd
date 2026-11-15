/** Console v2 wording for the "zones" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.zones.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.zones.lead': 'Draw an area on a camera that must stay empty. Anyone who steps in is logged, recorded and raised as an alert.',
  'v2.zones.readOnly': 'Only an administrator can draw, pause or change zones.',
  'v2.zones.draw': 'Draw a zone',

  // status chip
  'v2.zones.inside': 'Person in zone',
  'v2.zones.clear': 'Zone clear',
  'v2.zones.paused': 'Paused',

  // the four tiles
  'v2.zones.tileInNow': 'In zone now',
  'v2.zones.tileInNowNote': 'across all zones',
  'v2.zones.tileEntries': 'Entries today',
  'v2.zones.tileEntriesNote': 'the latest 3 per camera have a clip',
  'v2.zones.tileWatching': 'Zones watching',
  'v2.zones.tileWatchingNote': 'of {m} zones',
  'v2.zones.tilePaused': 'Paused',
  'v2.zones.tilePausedNote': 'pauses are visible to everyone',
  'v2.zones.unreadable': '{count} zone(s) cannot be read right now, so the numbers may be low.',

  // a zone card
  'v2.zones.schedAlways': 'Watched around the clock',
  'v2.zones.schedAfter': 'Outside working hours · {a} to {b}',
  'v2.zones.schedAfterNoHours': 'Outside working hours · no working hours are set in Settings',
  'v2.zones.schedWorking': 'During working hours',
  'v2.zones.schedCustom': 'From {a} to {b}',
  'v2.zones.inNow': 'In zone now',
  'v2.zones.entriesToday': 'Entries today',
  'v2.zones.cannotTellWhy': 'The camera or the detector is not running, so nobody can be counted.',
  'v2.zones.pauseNamed': 'Pause · {name}',
  'v2.zones.resumeNamed': 'Resume · {name}',
  'v2.zones.openZone': 'Open {name}',
  'v2.zones.openLarge': 'Open {name} large',

  // the docked panel
  'v2.zones.watched': 'Watched',
  'v2.zones.alertRule': 'Alert',
  'v2.zones.alertNow': 'The moment someone steps in',
  'v2.zones.alertAfterN': 'After {n} s inside',
  'v2.zones.pausedBy': 'Paused by {who}',
  'v2.zones.eventLog': 'Event log',
  'v2.zones.periodToday': 'Today',
  'v2.zones.periodWeek': '7 days',
  'v2.zones.noEvents': 'Nobody entered in this period.',
  'v2.zones.evInside': 'Inside now · {d}',
  'v2.zones.evStayed': 'Entered · stayed {d}',
  'v2.zones.clipFrom': 'Clip from {a} · {d}',
  'v2.zones.durSec': '{n} s',
  'v2.zones.durMin': '{n} min',
  'v2.zones.durHour': '{h} h {m} min',
  'v2.zones.watchClip': 'Watch clip',
  'v2.zones.hideClip': 'Hide clip',
  'v2.zones.noClip': 'No clip kept',
  'v2.zones.editZone': 'Edit zone',
  'v2.zones.linkedNotListed': 'The scene this alert is about is not in the list for {window}.',

  // page foot
  'v2.zones.feetNote': 'A person counts as inside when their feet are in the area, so draw it on the floor, not the wall.',
  'v2.zones.clipsNote': 'Each camera keeps its last 3 clips — older entries stay in the log without one.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.zones.lead': 'ارسم منطقة على كاميرا يجب أن تبقى خالية. أي شخص يدخلها يُسجَّل ويُصوَّر ويظهر كتنبيه.',
  'v2.zones.readOnly': 'المدير فقط يرسم المناطق أو يوقفها أو يعدّلها.',
  'v2.zones.draw': 'رسم منطقة',

  'v2.zones.inside': 'شخص داخل المنطقة',
  'v2.zones.clear': 'المنطقة خالية',
  'v2.zones.paused': 'متوقفة مؤقتًا',

  'v2.zones.tileInNow': 'داخل المنطقة الآن',
  'v2.zones.tileInNowNote': 'في كل المناطق',
  'v2.zones.tileEntries': 'مرات الدخول اليوم',
  'v2.zones.tileEntriesNote': 'لآخر 3 لكل كاميرا مقطع',
  'v2.zones.tileWatching': 'مناطق تحت المراقبة',
  'v2.zones.tileWatchingNote': 'من {m} مناطق',
  'v2.zones.tilePaused': 'متوقفة',
  'v2.zones.tilePausedNote': 'الإيقاف ظاهر للجميع',
  'v2.zones.unreadable': 'تعذّرت قراءة {count} منطقة الآن، لذا قد تكون الأرقام أقل من الواقع.',

  'v2.zones.schedAlways': 'مراقبة على مدار الساعة',
  'v2.zones.schedAfter': 'خارج ساعات العمل · من {a} إلى {b}',
  'v2.zones.schedCustom': 'من {a} إلى {b}',
  'v2.zones.inNow': 'داخل المنطقة الآن',
  'v2.zones.entriesToday': 'مرات الدخول اليوم',
  'v2.zones.schedAfterNoHours': 'خارج ساعات العمل · لم تُحدَّد ساعات العمل في الإعدادات',
  'v2.zones.schedWorking': 'خلال ساعات العمل',
  'v2.zones.cannotTellWhy': 'الكاميرا أو الكاشف لا يعمل، لذلك لا يمكن عدّ أحد.',
  'v2.zones.openZone': 'فتح {name}',
  'v2.zones.openLarge': 'فتح {name} بحجم كبير',
  'v2.zones.pauseNamed': 'إيقاف مؤقت · {name}',
  'v2.zones.resumeNamed': 'استئناف · {name}',

  'v2.zones.watched': 'المراقبة',
  'v2.zones.alertRule': 'التنبيه',
  'v2.zones.alertNow': 'فور دخول أي شخص',
  'v2.zones.alertAfterN': 'بعد {n} ث داخلها',
  'v2.zones.pausedBy': 'أوقفها {who}',
  'v2.zones.eventLog': 'سجل الأحداث',
  'v2.zones.periodToday': 'اليوم',
  'v2.zones.periodWeek': '7 أيام',
  'v2.zones.noEvents': 'لم يدخل أحد في هذه الفترة.',
  'v2.zones.evInside': 'بالداخل الآن · {d}',
  'v2.zones.evStayed': 'دخل · بقي {d}',
  'v2.zones.clipFrom': 'مقطع من {a} · {d}',
  'v2.zones.durSec': '{n} ث',
  'v2.zones.durMin': '{n} د',
  'v2.zones.durHour': '{h} س {m} د',
  'v2.zones.watchClip': 'مشاهدة المقطع',
  'v2.zones.hideClip': 'إخفاء المقطع',
  'v2.zones.noClip': 'لا مقطع محفوظ',
  'v2.zones.editZone': 'تعديل المنطقة',
  'v2.zones.linkedNotListed': 'المشهد الذي يخصه هذا التنبيه ليس في قائمة {window}.',

  'v2.zones.feetNote': 'يُحتسب الشخص داخل المنطقة عندما تكون قدماه فيها، لذا ارسمها على الأرض لا على الجدار.',
  'v2.zones.clipsNote': 'تحتفظ كل كاميرا بآخر 3 مقاطع — تبقى الإدخالات الأقدم في السجل بلا مقطع.',
};
