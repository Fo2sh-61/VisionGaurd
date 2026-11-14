/** Console v2 wording for the "attendance" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.attendance.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.attendance.lead': 'Everyone seen at the gates today. First sighting counts as arrival.',
  'v2.attendance.leadPast': 'Everyone seen at the gates that day. First sighting counts as arrival.',
  'v2.attendance.allGroups': 'All groups',
  'v2.attendance.pastDay': 'Showing {date} — as it was recorded that day.',
  'v2.attendance.status.on_time': 'On time',
  'v2.attendance.status.late': 'Late',
  'v2.attendance.status.absent': 'Not arrived',
  'v2.attendance.status.excused': 'Excused',
  'v2.attendance.status.unknown': 'No record',
  'v2.attendance.last7': 'Last 7 working days',
  'v2.attendance.today': 'Today',
  'v2.attendance.notSeenToday': 'Not seen today',
  'v2.attendance.notSeenThatDay': 'Not seen that day',
  'v2.attendance.seenAt': '{camera} · {time}',
  'v2.attendance.notify': 'Notify manager',
  'v2.attendance.markExcused': 'Mark excused',
  'v2.attendance.excuseOnlyAbsent': 'Only someone who has not arrived can be marked excused.',
  'v2.attendance.excuseAdminOnly': 'Only an admin can mark someone excused.',
  'v2.attendance.showing': 'Showing {shown} of {total}',
  'v2.attendance.search': 'Search name or department',
  'v2.attendance.doorwayNote': 'Face recognition runs on the doorway cameras only. Green box = recognised, amber = a face not recognised.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.attendance.lead': 'كل من رصدته كاميرات البوابات اليوم. أول رصد يُحتسب وقت وصول.',
  'v2.attendance.leadPast': 'كل من رصدته كاميرات البوابات في ذلك اليوم. أول رصد يُحتسب وقت وصول.',
  'v2.attendance.allGroups': 'كل المجموعات',
  'v2.attendance.pastDay': 'عرض {date} — كما سُجّل في ذلك اليوم.',
  'v2.attendance.status.on_time': 'في الوقت',
  'v2.attendance.status.late': 'متأخر',
  'v2.attendance.status.absent': 'لم يصل',
  'v2.attendance.status.excused': 'بعذر',
  'v2.attendance.status.unknown': 'لا يوجد سجل',
  'v2.attendance.last7': 'آخر 7 أيام عمل',
  'v2.attendance.today': 'اليوم',
  'v2.attendance.notSeenToday': 'لم يُرصد اليوم',
  'v2.attendance.notSeenThatDay': 'لم يُرصد في ذلك اليوم',
  'v2.attendance.seenAt': '{camera} · {time}',
  'v2.attendance.notify': 'إبلاغ المدير',
  'v2.attendance.markExcused': 'تسجيل بعذر',
  'v2.attendance.excuseOnlyAbsent': 'لا يمكن تسجيل العذر إلا لمن لم يصل.',
  'v2.attendance.excuseAdminOnly': 'تسجيل العذر للمشرف فقط.',
  'v2.attendance.showing': 'عرض {shown} من {total}',
  'v2.attendance.search': 'ابحث بالاسم أو القسم',
  'v2.attendance.doorwayNote': 'يعمل التعرف على الوجوه على كاميرات المداخل فقط. المربع الأخضر = تم التعرف، الكهرماني = وجه غير معروف.',
};
