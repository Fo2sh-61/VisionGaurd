/** The phone's own words for the new Settings tabs (Parents, Recordings,
 *  Working week, the target ratio).
 *
 *  These belong in the shared word files, which the console's work owns. Until
 *  they are there, the phone keeps them here so it never edits a shared file;
 *  then they move and this file goes. */

import { useLanguage } from './LanguageContext';

const EN = {
  tabGeneral: 'General',
  tabAlerts: 'Alerts',
  tabParents: 'Parents',
  tabReports: 'Reports',
  tabsLabel: 'Settings sections',

  ratioL: 'Default target ratio',
  ratioValue: '1 : {n}',
  ratioHelp: 'Children per teacher a new room starts with, from 1 to 20.',
  weekT: 'Working week',
  weekS: 'Attendance, late counts and the daily report use these days.',
  recT: 'Recordings',
  keepL: 'Keep recordings for',
  keepS: 'Older video is deleted by itself. Saved clips stay.',

  waTitle: 'WhatsApp',
  waNotConnected: 'Not connected',
  waFamilies: 'families',
  waWeek: 'messages this week',
  waDelivered: 'delivered',
  msgT: 'Messages to parents',
  msgS: 'Pick what parents hear about. Nothing is sent until WhatsApp is connected.',
  mArrived: 'Arrived',
  mArrivedS: 'When the child walks in',
  mPicked: 'Picked up',
  mPickedS: 'Who took the child, and when',
  mNew: 'Someone new at pickup',
  mNewS: 'The child waits until a parent says yes',
  mLate: 'Late pickup',
  mLateS: 'After the pickup window closes',
  mNotArrived: 'Not arrived',
  mNotArrivedS: 'If the child is not in by the arrival window’s end',
  mDay: 'Day summary',
  mDayS: 'Arrival, pickup and a short note',

  whoT: 'Who gets messages',
  whoS: '{n} parents have a number saved.',
  fAll: 'All',
  fOn: 'Receiving',
  fPaused: 'Paused',
  search: 'Search parent name or number',
  allRooms: 'All rooms',
  none: 'No parents here.',
  fatherOf: 'Father of ',
  motherOf: 'Mother of ',
  and: ' & ',
  paused: 'Paused',
  add: '+ Add number',
  parentL: 'Parent',
  numberL: 'WhatsApp number',
  save: 'Save',
  cancel: 'Cancel',
  nobodyToAdd: 'Every parent already has a number.',
  numberSaved: 'Number saved.',
  loadFailed: 'Could not load the parents: {reason}',
  saveFailed: 'Not saved: {reason}',
  loading: 'Loading…',
  langLabel: 'Message language',
  switchLabel: 'Receives messages: {name}',

  privacyT: 'Who watched recordings',
} as const;

export type SettingsWord = keyof typeof EN;

const AR: Record<SettingsWord, string> = {
  tabGeneral: 'عام',
  tabAlerts: 'التنبيهات',
  tabParents: 'أولياء الأمور',
  tabReports: 'التقارير',
  tabsLabel: 'أقسام الإعدادات',

  ratioL: 'النسبة المستهدفة الافتراضية',
  ratioValue: '1 : {n}',
  ratioHelp: 'عدد الأطفال لكل معلمة في الغرفة الجديدة، من 1 إلى 20.',
  weekT: 'أسبوع العمل',
  weekS: 'الحضور والتأخير والتقرير اليومي تستخدم هذه الأيام.',
  recT: 'التسجيلات',
  keepL: 'الاحتفاظ بالتسجيلات',
  keepS: 'يُحذف الفيديو الأقدم تلقائيًا. المقاطع المحفوظة تبقى.',

  waTitle: 'واتساب',
  waNotConnected: 'غير متصل',
  waFamilies: 'أسرة',
  waWeek: 'رسالة هذا الأسبوع',
  waDelivered: 'وصلت',
  msgT: 'رسائل لأولياء الأمور',
  msgS: 'اختر ما يصل لأولياء الأمور. لا تُرسل أي رسالة قبل ربط واتساب.',
  mArrived: 'وصل',
  mArrivedS: 'عند دخول الطفل',
  mPicked: 'تم الاستلام',
  mPickedS: 'من استلم الطفل، ومتى',
  mNew: 'شخص جديد عند الاستلام',
  mNewS: 'ينتظر الطفل حتى يوافق ولي الأمر',
  mLate: 'تأخر الاستلام',
  mLateS: 'بعد انتهاء نافذة الاستلام',
  mNotArrived: 'لم يصل',
  mNotArrivedS: 'إن لم يصل الطفل حتى نهاية نافذة الوصول',
  mDay: 'ملخص اليوم',
  mDayS: 'الوصول والاستلام وملاحظة قصيرة',

  whoT: 'من تصله الرسائل',
  whoS: '{n} من أولياء الأمور لديهم رقم محفوظ.',
  fAll: 'الكل',
  fOn: 'تصلهم',
  fPaused: 'متوقفة',
  search: 'ابحث باسم ولي الأمر أو رقمه',
  allRooms: 'كل الغرف',
  none: 'لا يوجد أولياء أمور هنا.',
  fatherOf: 'والد ',
  motherOf: 'والدة ',
  and: ' و',
  paused: 'متوقفة',
  add: '+ أضف رقمًا',
  parentL: 'ولي الأمر',
  numberL: 'رقم واتساب',
  save: 'حفظ',
  cancel: 'إلغاء',
  nobodyToAdd: 'كل أولياء الأمور لديهم رقم بالفعل.',
  numberSaved: 'تم حفظ الرقم.',
  loadFailed: 'تعذّر تحميل أولياء الأمور: {reason}',
  saveFailed: 'لم يُحفظ: {reason}',
  loading: 'جارٍ التحميل…',
  langLabel: 'لغة الرسائل',
  switchLabel: 'تصله الرسائل: {name}',

  privacyT: 'من شاهد التسجيلات',
};

/** A word, with `{name}` filled and isolated so a Latin value inside Arabic
 *  does not scramble. */
export function useSettingsWords(): (key: SettingsWord, args?: Record<string, string | number>) => string {
  const { language } = useLanguage();
  return (key, args) => {
    const text = language === 'ar' ? AR[key] : EN[key];
    if (!args) return text;
    return text.replace(/\{(\w+)\}/g, (whole, name: string) =>
      name in args ? `\u2068${String(args[name])}\u2069` : whole);
  };
}
