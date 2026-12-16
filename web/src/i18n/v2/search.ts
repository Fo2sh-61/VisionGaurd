/** Console v2 wording for the Ctrl K search (spec 038, slice 5). Keys are
 *  `v2.search.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). The design's wording is used where it has some
 *  (notes/insights.md section 6.3); "children" is added to the placeholder
 *  because the spec asks for children, and the Teacher's line says only what a
 *  Teacher can find. No sentence names a person: names come from the lists.
 *  Shared byte-for-byte with mobile/ (check_parity). */

export const en = {
  'v2.search.placeholderManager': 'Search rooms, staff, children, adults, incidents…',
  'v2.search.placeholderTeacher': 'Search rooms, children, incidents, pages…',
  'v2.search.blank': 'Type a room, a name or a page.',
  'v2.search.none': 'Nothing found. Try a room, a name or a page.',
  'v2.search.minimum': 'Type at least 2 letters.',
  'v2.search.loading': 'Loading the lists…',
  'v2.search.keys': '↑ ↓ to move · Enter to open · Esc to close',
  'v2.search.close': 'Close search',
  'v2.search.offRollCall': 'Search is off while a roll call is running.',
  'v2.search.failed': 'Could not search {group}.',

  'v2.search.groupRooms': 'Rooms',
  'v2.search.groupStaff': 'Staff',
  'v2.search.groupChildren': 'Children',
  'v2.search.groupAdults': 'Authorised adults',
  'v2.search.groupIncidents': 'Incidents',
  'v2.search.groupPages': 'Pages',

  'v2.search.room': 'Room',
  'v2.search.page': 'Page',
  'v2.search.pickupToday': 'In today’s pickup log',
  'v2.search.pageSettingsReports': 'Settings · Reports',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.search.placeholderManager': 'ابحث عن الغرف والعاملين والأطفال والبالغين والحوادث…',
  'v2.search.placeholderTeacher': 'ابحث عن الغرف والأطفال والحوادث والصفحات…',
  'v2.search.blank': 'اكتب غرفة أو اسمًا أو صفحة.',
  'v2.search.none': 'لم يُعثر على شيء. جرّب غرفة أو اسمًا أو صفحة.',
  'v2.search.minimum': 'اكتب حرفين على الأقل.',
  'v2.search.loading': 'جارٍ تحميل القوائم…',
  'v2.search.keys': '↑ ↓ للتنقل · Enter للفتح · Esc للإغلاق',
  'v2.search.close': 'إغلاق البحث',
  'v2.search.offRollCall': 'البحث متوقف أثناء النداء الطارئ.',
  'v2.search.failed': 'تعذّر البحث في {group}.',

  'v2.search.groupRooms': 'الغرف',
  'v2.search.groupStaff': 'العاملون',
  'v2.search.groupChildren': 'الأطفال',
  'v2.search.groupAdults': 'البالغون المصرّح لهم',
  'v2.search.groupIncidents': 'الحوادث',
  'v2.search.groupPages': 'الصفحات',

  'v2.search.room': 'غرفة',
  'v2.search.page': 'صفحة',
  'v2.search.pickupToday': 'في سجل الاستلام اليوم',
  'v2.search.pageSettingsReports': 'الإعدادات · التقارير',
};
