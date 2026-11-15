/** Console v2 wording for the "stations" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.stations.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.stations.title': 'Work stations',
  'v2.stations.lead': 'Draw a work station on a camera. The console times how long it is staffed, and alerts when it stays empty longer than you allow.',
  'v2.stations.draw': '+ Draw a station',
  'v2.stations.readOnly': 'Only an administrator can draw or change stations.',
  'v2.stations.listLabel': 'Work stations',

  // the four tiles
  'v2.stations.staffedNow': 'Staffed now',
  'v2.stations.awayNow': 'Away',
  'v2.stations.absentNow': 'Absent — alert',
  'v2.stations.avgRate': 'On-station rate today',
  'v2.stations.nOpen': 'of {m} open stations',
  'v2.stations.underLimit': 'still under their limit',
  'v2.stations.overLimit': 'empty past their limit',
  'v2.stations.avgOpen': 'average of open stations',
  'v2.stations.noRate': 'No open station has been watched yet.',

  // state chips
  'v2.stations.stOn': 'On station',
  'v2.stations.stAway': 'Away',
  'v2.stations.stAbsent': 'Absent — alert',
  'v2.stations.stClosed': 'Not started',
  'v2.stations.chipSince': '{state} · since {time}',
  'v2.stations.chipOpens': '{state} · opens {time}',
  'v2.stations.chipReason': '{state} · {reason}',
  'v2.stations.noCamera': 'Camera no longer exists',

  // card and detail figures
  'v2.stations.workT': 'Working',
  'v2.stations.absT': 'Absent',
  'v2.stations.rateT': 'On-station rate',
  'v2.stations.notMeasured': 'Not measured',
  'v2.stations.tlToday': 'Today since {time}',
  'v2.stations.tlTodayPlain': 'Today',
  'v2.stations.tlDay': 'On {day}',
  'v2.stations.working': 'On station',
  'v2.stations.awayL': 'Away',
  'v2.stations.absentL': 'Absent past limit',
  'v2.stations.notWatchedL': 'Not watched',
  'v2.stations.liveBadge': 'LIVE',
  'v2.stations.checking': 'Checking…',
  'v2.stations.clockOn': 'On station · {time}',
  'v2.stations.clockAway': 'Away from station · {time}',
  'v2.stations.clockAbsent': 'Absent from station · {time}',
  'v2.stations.noPhoto': '{name} has no face photo, so anyone counts.',
  'v2.stations.noPhotoNoName': 'The assigned person has no face photo, so anyone counts.',
  'v2.stations.openLarge': 'Open {name} large',
  'v2.stations.day': 'Day',

  // event log
  'v2.stations.eventLog': 'Event log',
  'v2.stations.evAt': 'At station',
  'v2.stations.evLeft': 'Left station',
  'v2.stations.evAlert': 'Absence alert — over {n} min',
  'v2.stations.evAck': 'Alert acknowledged by {who}',
  'v2.stations.noEvents': 'Nothing was logged on this day.',

  // the rules card
  'v2.stations.emptyLimit': 'Alert when empty for more than {n} min',
  'v2.stations.duringHours': 'Timed during working hours · {a} to {b}',
  'v2.stations.duringHoursUnset': 'Timed during working hours — none are set in Settings, so nothing is timed',
  'v2.stations.allDay': 'Timed around the clock',
  'v2.stations.timedCustom': 'Timed from {a} to {b}',
  'v2.stations.timedOutside': 'Timed outside working hours',

  // buttons
  'v2.stations.ackAlert': 'Acknowledge alert',
  'v2.stations.ackDone': 'Alert acknowledged — recorded under your name.',
  'v2.stations.editStation': 'Edit station',

  // notes
  'v2.stations.feetNote': 'A person counts as inside when their feet are in the area, so draw it on the floor, not the wall.',
  'v2.stations.removed': 'Removed stations',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.stations.title': 'محطات العمل',
  'v2.stations.lead': 'ارسم محطة عمل على كاميرا. يحسب النظام مدة شغلها، وينبّه إذا بقيت خالية أطول مما تسمح به.',
  'v2.stations.draw': '+ رسم محطة',
  'v2.stations.readOnly': 'المدير فقط يرسم المحطات أو يعدّلها.',
  'v2.stations.listLabel': 'محطات العمل',

  'v2.stations.staffedNow': 'مشغولة الآن',
  'v2.stations.awayNow': 'بعيد',
  'v2.stations.absentNow': 'غائب — تنبيه',
  'v2.stations.avgRate': 'نسبة التواجد اليوم',
  'v2.stations.nOpen': 'من {m} محطات مفتوحة',
  'v2.stations.underLimit': 'ما زالت ضمن حدها',
  'v2.stations.overLimit': 'خالية بعد حدها',
  'v2.stations.avgOpen': 'متوسط المحطات المفتوحة',
  'v2.stations.noRate': 'لم تُراقَب أي محطة مفتوحة بعد.',

  'v2.stations.stOn': 'في المحطة',
  'v2.stations.stAway': 'بعيد',
  'v2.stations.stAbsent': 'غائب — تنبيه',
  'v2.stations.stClosed': 'لم تبدأ',
  'v2.stations.chipSince': '{state} · منذ {time}',
  'v2.stations.chipOpens': '{state} · تفتح {time}',
  'v2.stations.chipReason': '{state} · {reason}',
  'v2.stations.noCamera': 'الكاميرا لم تعد موجودة',

  'v2.stations.workT': 'عمل',
  'v2.stations.absT': 'غياب',
  'v2.stations.rateT': 'نسبة التواجد',
  'v2.stations.notMeasured': 'غير مقاس',
  'v2.stations.tlToday': 'اليوم منذ {time}',
  'v2.stations.tlTodayPlain': 'اليوم',
  'v2.stations.tlDay': 'يوم {day}',
  'v2.stations.working': 'في المحطة',
  'v2.stations.awayL': 'بعيد',
  'v2.stations.absentL': 'غياب بعد الحد',
  'v2.stations.notWatchedL': 'غير مراقبة',
  'v2.stations.liveBadge': 'مباشر',
  'v2.stations.checking': 'جارٍ التحقق…',
  'v2.stations.clockOn': 'في المحطة · {time}',
  'v2.stations.clockAway': 'بعيد عن المحطة · {time}',
  'v2.stations.clockAbsent': 'غائب عن المحطة · {time}',
  'v2.stations.noPhoto': 'لا توجد صورة وجه لـ{name}، فيُحتسب أي شخص.',
  'v2.stations.noPhotoNoName': 'لا توجد صورة وجه للشخص المعيّن، فيُحتسب أي شخص.',
  'v2.stations.openLarge': 'فتح {name} بحجم كبير',
  'v2.stations.day': 'اليوم',

  'v2.stations.eventLog': 'سجل الأحداث',
  'v2.stations.evAt': 'في المحطة',
  'v2.stations.evLeft': 'غادر المحطة',
  'v2.stations.evAlert': 'تنبيه غياب — أكثر من {n} د',
  'v2.stations.evAck': 'اطّلع {who} على التنبيه',
  'v2.stations.noEvents': 'لم يُسجَّل شيء في هذا اليوم.',

  'v2.stations.emptyLimit': 'تنبيه إذا بقيت خالية أكثر من {n} د',
  'v2.stations.duringHours': 'تُحتسب خلال ساعات العمل · من {a} إلى {b}',
  'v2.stations.duringHoursUnset': 'تُحتسب خلال ساعات العمل — لم تُضبط في الإعدادات، لذا لا يُحتسب شيء',
  'v2.stations.allDay': 'تُحتسب على مدار الساعة',
  'v2.stations.timedCustom': 'تُحتسب من {a} إلى {b}',
  'v2.stations.timedOutside': 'تُحتسب خارج ساعات العمل',

  'v2.stations.ackAlert': 'تأكيد الاطلاع على التنبيه',
  'v2.stations.ackDone': 'تم الاطلاع على التنبيه — سُجّل باسمك.',
  'v2.stations.editStation': 'تعديل المحطة',

  'v2.stations.feetNote': 'يُحتسب الشخص داخل المنطقة عندما تكون قدماه فيها، لذا ارسمها على الأرض لا على الجدار.',
  'v2.stations.removed': 'المحطات المحذوفة',
};
