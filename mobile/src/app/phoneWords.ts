/** The nursery phone's own words (spec 039): the short tab labels and the few
 *  phone-only phrases the shared word files do not have yet.
 *
 *  These belong in `i18n/v2/phone.ts`, which is byte-shared with the console.
 *  They live here only until the console's spec 038 work is committed and
 *  merged, so this branch never edits a shared file the console session is
 *  still changing. Then they move into the shared file and this one goes. */

import { useLanguage } from './LanguageContext';

const EN = {
  'tab.home': 'Home',
  'tab.rooms': 'Rooms',
  'tab.pickup': 'Pickups',
  'tab.cameras': 'Cameras',
  'tab.intrusion': 'Danger',
  'tab.incidents': 'Incidents',
  'tab.attendance': 'Staff',
  'tab.people': 'People',
  'tab.insights': 'Insights',
  'tab.system': 'Health',
  'tab.settings': 'Settings',
  'tab.account': 'Account',
  'title.pickup': 'Pickups',
  'title.account': 'Account',
  'title.search': 'Search',
  'tabs.next': 'More pages',
  'tabs.prev': 'Earlier pages',
  evacuation: 'Emergency evacuation',
  searchPh: 'Search rooms, staff, adults, incidents…',
  'filter.title': 'Search and filter',
} as const;

export type PhoneWord = keyof typeof EN;

const AR: Record<PhoneWord, string> = {
  'tab.home': 'الرئيسية',
  'tab.rooms': 'الغرف',
  'tab.pickup': 'الاستلام',
  'tab.cameras': 'الكاميرات',
  'tab.intrusion': 'الخطر',
  'tab.incidents': 'الحوادث',
  'tab.attendance': 'العاملون',
  'tab.people': 'الأشخاص',
  'tab.insights': 'الرؤى',
  'tab.system': 'النظام',
  'tab.settings': 'الإعدادات',
  'tab.account': 'حسابي',
  'title.pickup': 'الاستلام',
  'title.account': 'حسابي',
  'title.search': 'بحث',
  'tabs.next': 'صفحات أخرى',
  'tabs.prev': 'الصفحات السابقة',
  evacuation: 'إخلاء طارئ',
  searchPh: 'ابحث عن الغرف والعاملين والبالغين والحوادث…',
  'filter.title': 'بحث وتصفية',
};

export function usePhoneWords(): (key: PhoneWord) => string {
  const { language } = useLanguage();
  return (key) => (language === 'ar' ? AR[key] : EN[key]);
}
