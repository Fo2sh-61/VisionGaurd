import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { formatDayMonthYear } from '@/services/format';
import type { SchoolProfile } from '@/services/wire';

/** The one table of everything that can be set in Settings (spec 038, search
 *  everything, S-D2). Ctrl K reads it to find a setting and its current value;
 *  the Settings page takes each row's anchor from it (`id={settingId('hours')}`),
 *  so a row nobody listed, or a listing nobody drew, shows up in
 *  `npm run check:search`. Appearance and language are drawn on My account, not
 *  Settings (`page`), and every role has them, so only those entries are not
 *  `admin`. Pure: no React, no network. */

/** The sections of the Settings page, in the order they are drawn. */
export const SECTIONS = [
  { key: 'section-profile', label: 'v2.settings.profileTitle', admin: true, tab: 'general',
    synonyms: 'nursery hours name days calendar profile ratio time zone ملف الحضانة' },
  { key: 'section-week', label: 'v2.settings.weekTitle', admin: true, tab: 'general',
    synonyms: 'working week days sunday thursday أسبوع العمل', shown: (c) => !!c.profile },
  { key: 'section-recording', label: 'v2.settings.recTitle', admin: true, tab: 'general',
    synonyms: 'recording recordings keep days storage تسجيل التسجيلات تخزين', shown: (c) => !!c.profile },
  { key: 'section-alerts', label: 'v2.settings.alertsTitle', admin: true, tab: 'alerts',
    synonyms: 'alerts rules notify notifications phone email push in-app تنبيهات هاتف إشعارات بريد' },
  { key: 'section-delivery', label: 'v2.health.delTitle', admin: true, tab: 'alerts',
    synonyms: 'delivery quiet repeat alert after wait التوصيل', shown: (c) => !!c.profile },
  { key: 'section-recipients', label: 'v2.settings.recipientsTitle', admin: true, tab: 'alerts',
    synonyms: 'recipients who gets alerts email phone المستلمون' },
  { key: 'section-parents', label: 'v2.settings.whoTitle', admin: true, tab: 'parents',
    synonyms: 'parents whatsapp messages numbers families أولياء الأمور رسائل واتساب' },
  { key: 'section-reports', label: 'v2.settings.reportsTitle', admin: true, tab: 'reports',
    synonyms: 'reports daily weekly summaries تقارير' },
  { key: 'section-appearance', label: 'v2.settings.appearanceTitle', admin: false, page: '/account',
    synonyms: 'appearance language dark theme المظهر اللغة' },
  // Moved to System health (the owner, 19 Dec 2026): they say how the system is
  // wired, not how the nursery runs.
  { key: 'section-cameras', label: 'v2.settings.camerasTitle', admin: true, page: '/system',
    synonyms: 'camera cameras recorders sources كاميرا كاميرات مسجلات' },
  { key: 'section-ai', label: 'v2.health.aiCountT', admin: true, page: '/system',
    synonyms: 'ai analysis people detection rate fps تحليل' },
  { key: 'section-remote', label: 'v2.remote.cardTitle', admin: true, page: '/system',
    synonyms: 'remote access link phone وصول عن بعد' },
  { key: 'section-website', label: 'v2.website.cardTitle', admin: true, page: '/system',
    synonyms: 'website link code الموقع' },
] as const satisfies readonly {
  key: string; label: MessageKey; admin: boolean; synonyms: string; shown?: (c: DrawnCtx) => boolean;
  /** Where the section is drawn when it is not Settings (My account, System health). */
  page?: '/account' | '/system';
  /** Which Settings tab holds it. */
  tab?: SettingsTabKey;
}[];

export type SectionKey = typeof SECTIONS[number]['key'];

/** The four tabs of Settings, in the order they are drawn. */
export const SETTINGS_TABS = ['general', 'alerts', 'parents', 'reports'] as const;
export type SettingsTabKey = typeof SETTINGS_TABS[number];

/** What a row currently holds, as the search shows it: a piece of text, a
 *  switch, or nothing (no chip is drawn for a row with no value of its own). */
export type SettingValue = { text: string } | { on: boolean } | null;

export interface SettingDef {
  key: string;
  /** The row's own label, the same words the Settings page draws. */
  label: MessageKey;
  /** The section it sits in; the search shows "Settings > section". */
  section: SectionKey;
  /** True when a Teacher does not see it in Settings. Never greyed: left out. */
  admin: boolean;
  /** Words that find it besides its label (English and Arabic, plain). */
  synonyms: string;
  /** Only some rows are drawn: the page needs something loaded, or the engine
   *  has to send them. Absent = always drawn. A row that is not drawn is not
   *  searchable: a result must open a visible row. */
  shown?: (c: DrawnCtx) => boolean;
  /** The current value, from what the console already holds. Absent = none. */
  value?: (profile: SchoolProfile | null, dark: boolean, language: Language, t: Translate) => SettingValue;
  /** The row's own help text, the one line the Settings page draws under it. */
  help?: MessageKey;
  /** The choices the page offers, with the current one marked. */
  options?: (profile: SchoolProfile | null, dark: boolean, language: Language, t: Translate) => SettingOption[] | null;
  /** A value typed in Settings: no list of choices to show. */
  free?: 'time' | 'text';
  /** The working-days row: Sunday to Saturday, the working ones ticked. */
  days?: boolean;
}

/** What Settings has to have loaded before it draws a row (spec 038, search
 *  everything). The search builds a row only when its anchor would be drawn. */
export interface DrawnCtx {
  profile: SchoolProfile | null;
  /** The alert kinds the engine sent a rule for; null until the answer came. */
  alertKinds: readonly string[] | null;
  /** The website-link status was read. */
  websiteLoaded: boolean;
}

export interface SettingOption { label: string; current: boolean }

export function drawnCtx(
  src?: { profile?: SchoolProfile | null; alertKinds?: readonly string[] | null; websiteLoaded?: boolean } | null,
): DrawnCtx {
  return { profile: src?.profile ?? null, alertKinds: src?.alertKinds ?? null, websiteLoaded: src?.websiteLoaded ?? false };
}

export const isDrawn = (d: { key: string; shown?: (c: DrawnCtx) => boolean }, c: DrawnCtx): boolean => !d.shown || d.shown(c);

const needsProfile = (c: DrawnCtx) => !!c.profile;
const hasRule = (kind: string) => (c: DrawnCtx) => !!c.alertKinds?.includes(kind);
const hasReportTimes = (c: DrawnCtx) =>
  c.profile?.dailyReportTime !== undefined && c.profile?.weeklyReportTime !== undefined;

const num = (v: number, language: Language) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');

/** Python weekday numbers in the order a week is read here: Sunday first. */
export const WEEK = [6, 0, 1, 2, 3, 4, 5];
/** Sunday to Thursday, the design's working week. */
export const SUN_TO_THU = [6, 0, 1, 2, 3];

/** A short weekday name for a Python weekday number (Monday is 0). */
export function dayName(py: number, language: Language): string {
  // 2024-01-01 was a Monday, Python's day 0.
  return new Date(Date.UTC(2024, 0, 1 + py)).toLocaleDateString(language === 'ar' ? 'ar-EG' : 'en-GB',
    { weekday: 'short', timeZone: 'UTC' });
}

/** The working days as a phrase: "Sunday to Thursday" or the names listed. */
export function daysText(days: number[], language: Language, t: Translate): string {
  const set = new Set(days);
  if (set.size === SUN_TO_THU.length && SUN_TO_THU.every((d) => set.has(d))) return t('v2.settings.daysSunThu');
  return WEEK.filter((d) => set.has(d)).map((d) => dayName(d, language)).join(', ');
}

/** A time zone as the person reads it: its name and the offset from GMT. */
export function zoneText(zone: string, t: Translate): string {
  let offset = '';
  try {
    offset = new Intl.DateTimeFormat('en-GB', { timeZone: zone, timeZoneName: 'shortOffset' })
      .formatToParts(new Date()).find((p) => p.type === 'timeZoneName')?.value ?? '';
  } catch {
    offset = '';
  }
  const key = `v2.health.tz.${zone}` as MessageKey;
  const name = t(key) === key ? zone : t(key);
  return offset ? `${name} (${offset})` : name;
}

const range = (from: string, to: string, t: Translate) => ({ text: t('v2.settings.hoursRange', { from, to }) });

const choices = (
  list: readonly number[] | undefined, current: number | undefined, label: (n: number) => string,
): SettingOption[] | null =>
  list && list.length > 0 ? list.map((n) => ({ label: label(n), current: n === current })) : null;

/** Every row, in the order the page draws them. */
export const SETTINGS = [
  // Nursery profile (managers). The page draws these only once the profile
  // has been read.
  { key: 'nursery-name', label: 'v2.settings.fieldName', section: 'section-profile', admin: true,
    synonyms: 'name nursery school اسم الحضانة', help: 'v2.search.helpName', free: 'text',
    shown: needsProfile,
    value: (p, _d, _l, t) => p ? { text: p.name || t('settings.calendarNotSet') } : null },
  { key: 'hours', label: 'v2.settings.fieldHours', section: 'section-profile', admin: true,
    synonyms: 'opening hours open close time ساعات العمل وقت', help: 'v2.search.helpHours', free: 'time',
    shown: needsProfile,
    value: (p, _d, _l, t) => p ? range(p.hoursFrom, p.hoursTo, t) : null },
  { key: 'working-days', label: 'v2.settings.weekTitle', section: 'section-week', admin: true,
    synonyms: 'days week sunday thursday weekend أيام الأسبوع', help: 'v2.search.helpDays', days: true,
    shown: needsProfile,
    value: (p, _d, l, t) => p ? { text: daysText(p.workingDays, l, t) } : null },
  { key: 'default-ratio', label: 'v2.settings.fieldRatio', section: 'section-profile', admin: true,
    synonyms: 'target ratio children per teacher النسبة المستهدفة', help: 'v2.settings.ratioSub', free: 'text',
    shown: (c) => c.profile?.defaultTargetRatio !== undefined,
    value: (p) => p?.defaultTargetRatio !== undefined ? { text: `1 : ${p.defaultTargetRatio}` } : null },
  { key: 'term', label: 'v2.settings.fieldCalendar', section: 'section-profile', admin: true,
    synonyms: 'calendar term year dates holiday التقويم الفصل الدراسي', help: 'v2.search.helpTerm', free: 'text',
    shown: needsProfile,
    value: (p, _d, l, t) => p
      ? { text: p.termFrom && p.termTo
          ? t('v2.settings.termRange', { from: formatDayMonthYear(p.termFrom, l), to: formatDayMonthYear(p.termTo, l) })
          : t('settings.calendarNotSet') }
      : null },
  { key: 'late-cutoff', label: 'v2.settings.fieldCutoff', section: 'section-profile', admin: true,
    synonyms: 'late cutoff staff time وقت تأخر', help: 'v2.search.helpCutoff', free: 'time',
    shown: needsProfile,
    value: (p) => p ? { text: p.lateCutoff } : null },
  { key: 'arrival-window', label: 'v2.pickup.settingsArrival', section: 'section-profile', admin: true,
    synonyms: 'arrival window door morning time وقت الوصول', help: 'v2.search.helpArrival', free: 'time',
    shown: (c) => !!c.profile?.arrivalWindow,
    value: (p, _d, _l, t) => p?.arrivalWindow ? range(p.arrivalWindow.from, p.arrivalWindow.to, t) : null },
  { key: 'pickup-window', label: 'v2.pickup.settingsPickup', section: 'section-profile', admin: true,
    synonyms: 'pickup window door collect time وقت الاستلام', help: 'v2.search.helpPickupWin', free: 'time',
    shown: (c) => !!c.profile?.pickupWindow,
    value: (p, _d, _l, t) => p?.pickupWindow ? range(p.pickupWindow.from, p.pickupWindow.to, t) : null },

  // Alert rules: the page draws a rule only when the engine sent it (the one
  // with no kind, unknown adult, is always drawn), and none has a value here.
  { key: 'alert-alone', label: 'v2.settings.ruleAlone', section: 'section-alerts', admin: true,
    synonyms: 'alone children no adult أطفال بمفردهم', help: 'v2.settings.ruleAloneSub', shown: hasRule('roomAlone') },
  { key: 'alert-unconfirmed', label: 'v2.settings.ruleUnconf', section: 'section-alerts', admin: true,
    synonyms: 'unconfirmed unsure supervision غير مؤكد', help: 'v2.settings.ruleUnconfSub', shown: hasRule('roomUnconfirmed') },
  { key: 'alert-ratio', label: 'v2.settings.ruleRatio', section: 'section-alerts', admin: true,
    synonyms: 'ratio target teacher children النسبة', help: 'v2.settings.ruleRatioSub', shown: hasRule('roomRatio') },
  { key: 'alert-danger', label: 'v2.settings.ruleDanger', section: 'section-alerts', admin: true,
    synonyms: 'danger area zone entered منطقة خطر', help: 'v2.settings.ruleDangerSub', shown: hasRule('intrusion') },
  { key: 'alert-unknown', label: 'v2.settings.ruleUnknown', section: 'section-alerts', admin: true,
    synonyms: 'unknown adult stranger بالغ غير معروف', help: 'v2.settings.ruleUnknownSub' },
  { key: 'alert-notauth', label: 'v2.settings.ruleNotauth', section: 'section-alerts', admin: true,
    synonyms: 'not authorised pickup collect غير مصرح', help: 'v2.settings.ruleNotauthSub', shown: hasRule('pickupNotAllowed') },
  { key: 'alert-pkunsure', label: 'v2.settings.rulePkunsure', section: 'section-alerts', admin: true,
    synonyms: 'pickup unsure check face استلام غير مؤكد', help: 'v2.settings.rulePkunsureSub', shown: hasRule('pickupNotSure') },
  { key: 'alert-camera', label: 'v2.settings.ruleCamera', section: 'section-alerts', admin: true,
    synonyms: 'camera offline down stopped كاميرا متوقفة', help: 'v2.search.helpCameraRule', shown: hasRule('camera') },
  { key: 'alert-attendance', label: 'settings.alerts.kind.attendance', section: 'section-alerts', admin: true,
    synonyms: 'daily report attendance staff التقرير اليومي', help: 'settings.alerts.kind.attendance.sub', shown: hasRule('attendance') },
  { key: 'alert-report-ready', label: 'v2.report.alertName', section: 'section-alerts', admin: true,
    synonyms: 'report ready email link التقرير جاهز', help: 'v2.report.alertSub', shown: hasRule('report') },

  // Delivery (drawn with the profile).
  { key: 'quiet-hours', label: 'v2.health.quietL', section: 'section-delivery', admin: true,
    synonyms: 'quiet hours night silence time وقت ساعات الهدوء', help: 'v2.health.quietS', free: 'time',
    shown: needsProfile,
    value: (p, _d, _l, t) => p ? (p.quietOn ? range(p.quietFrom, p.quietTo, t) : { on: false }) : null },
  { key: 'repeat-alert', label: 'v2.health.repL', section: 'section-delivery', admin: true,
    synonyms: 'repeat alert after wait interval تكرار التنبيه', help: 'v2.health.repS',
    shown: needsProfile,
    value: (p, _d, l, t) => p ? { text: t('v2.health.repOpt', { n: num(p.repeatMinutes, l) }) } : null,
    options: (p, _d, l, t) => choices(p?.repeatChoices, p?.repeatMinutes,
      (n) => t('v2.health.repOpt', { n: num(n, l) })) },

  // Reports (the page says so instead when the engine sends no times).
  { key: 'daily-report-time', label: 'v2.report.set.dailyL', section: 'section-reports', admin: true,
    synonyms: 'daily report time وقت التقرير اليومي', help: 'v2.report.set.dailyS', free: 'time',
    shown: hasReportTimes,
    value: (p) => p?.dailyReportTime !== undefined ? { text: p.dailyReportTime } : null },
  { key: 'weekly-report-time', label: 'v2.report.set.weeklyL', section: 'section-reports', admin: true,
    synonyms: 'weekly report time وقت التقرير الأسبوعي', help: 'v2.report.set.weeklyS', free: 'time',
    shown: hasReportTimes,
    value: (p) => p?.weeklyReportTime !== undefined ? { text: p.weeklyReportTime } : null },
  { key: 'report-email', label: 'v2.report.set.emailL', section: 'section-reports', admin: true,
    synonyms: 'report email ready link preview بريد التقرير', help: 'v2.report.set.emailS',
    shown: hasReportTimes },

  // Appearance and language: the only rows a Teacher sees, drawn at once.
  { key: 'dark-mode', label: 'settings.dark', section: 'section-appearance', admin: false,
    synonyms: 'dark theme night light appearance الوضع الداكن مظهر', help: 'settings.dark.lead',
    value: (_p, dark) => ({ on: dark }),
    options: (_p, dark, _l, t) => [
      { label: t('v2.search.on'), current: dark }, { label: t('v2.search.off'), current: !dark },
    ] },
  { key: 'language', label: 'settings.language', section: 'section-appearance', admin: false,
    synonyms: 'language arabic english عربي انجليزي لغة', help: 'v2.health.languageSub',
    value: (_p, _d, l, t) => ({ text: t(`settings.language.${l}`) }),
    options: (_p, _d, l, t) => (['en', 'ar'] as const).map((x) => ({
      label: t(`settings.language.${x}`), current: x === l,
    })) },

  // Cameras and recording.
  { key: 'website-code', label: 'v2.website.codeLabel', section: 'section-website', admin: true,
    synonyms: 'website link code connect الكود', help: 'v2.search.helpWebsiteCode', free: 'text',
    shown: (c) => c.websiteLoaded },
  { key: 'clip-retention', label: 'v2.settings.keepL', section: 'section-recording', admin: true,
    synonyms: 'clips keep days retention storage recordings مقاطع مدة الحفظ', help: 'v2.health.clipS',
    shown: needsProfile,
    value: (p, _d, l, t) => p ? { text: t('v2.health.daysN', { n: num(p.clipRetentionDays, l) }) } : null,
    options: (p, _d, l, t) => choices(p?.clipRetentionChoices, p?.clipRetentionDays,
      (n) => t('v2.health.daysN', { n: num(n, l) })) },
  { key: 'unknown-pictures', label: 'v2.pickup.settingsPicDays', section: 'section-recording', admin: true,
    synonyms: 'unknown faces pictures keep days وجوه غير معروفة', help: 'v2.pickup.settingsPicDaysSub',
    shown: (c) => c.profile?.unknownPictureDays !== undefined && (c.profile.unknownPictureChoices ?? []).length > 0,
    value: (p, _d, l, t) => p?.unknownPictureDays !== undefined
      ? { text: t('v2.health.daysN', { n: num(p.unknownPictureDays, l) }) }
      : null,
    options: (p, _d, l, t) => choices(p?.unknownPictureChoices, p?.unknownPictureDays,
      (n) => t('v2.health.daysN', { n: num(n, l) })) },
  { key: 'time-zone', label: 'v2.health.tzL', section: 'section-profile', admin: true,
    synonyms: 'time zone clock cairo timezone المنطقة الزمنية وقت', help: 'v2.health.tzS',
    shown: needsProfile,
    value: (p, _d, _l, t) => p ? { text: zoneText(p.timezone, t) } : null,
    options: (p, _d, _l, t) => p && p.timezoneChoices.length > 0
      ? p.timezoneChoices.map((z) => ({ label: zoneText(z, t), current: z === p.timezone })) : null },
] as const satisfies readonly SettingDef[];

export type SettingKey = typeof SETTINGS[number]['key'];
/** Anything `?focus=` can name: a row or a whole section. */
export type FocusKey = SettingKey | SectionKey;

/** The page a section is drawn on: My account for Appearance, System health for
 *  the cameras group, else Settings. */
export function pageOf(section: SectionKey): '/settings' | '/account' | '/system' {
  return (SECTIONS as readonly { key: string; page?: '/account' | '/system' }[]).find((s) => s.key === section)?.page ?? '/settings';
}

/** Which Settings tab a section sits in (General when it has none). */
export function tabOf(section: SectionKey): SettingsTabKey {
  return (SECTIONS as readonly { key: string; tab?: SettingsTabKey }[]).find((s) => s.key === section)?.tab ?? 'general';
}

/** Which page a section is drawn on, as the words before the arrow in a result. */
export function pathWord(section: SectionKey): 'v2.search.settingPath' | 'v2.search.accountPath' | 'v2.search.healthPath' {
  const page = pageOf(section);
  return page === '/account' ? 'v2.search.accountPath' : page === '/system' ? 'v2.search.healthPath' : 'v2.search.settingPath';
}

/** Where Ctrl K opens a row or section: the right page, on the right tab. */
export function focusPath(section: SectionKey, focus: FocusKey): string {
  const page = pageOf(section);
  return page === '/settings' ? `/settings?tab=${tabOf(section)}&focus=${focus}` : `${page}?focus=${focus}`;
}

/** The DOM id of a row or section on the Settings page. */
export function settingId(key: FocusKey): string {
  return `setting-${key}`;
}

/** Is this a key Settings knows? An unknown `?focus=` highlights nothing. */
export function isFocusKey(key: string | null): key is FocusKey {
  return key !== null
    && (SETTINGS.some((s) => s.key === key) || SECTIONS.some((s) => s.key === key));
}

/** The rows a role sees. Admin-only rows are not built for a Teacher. With a
 *  `drawn` context, only the rows Settings would draw with what is loaded. */
export function settingsFor(admin: boolean, drawn?: DrawnCtx): readonly SettingDef[] {
  return SETTINGS.filter((s) => (admin || !s.admin) && (!drawn || isDrawn(s, drawn)));
}

/** The sections a role sees (likewise). */
export function sectionsFor(admin: boolean, drawn?: DrawnCtx) {
  return SECTIONS.filter((s) => (admin || !s.admin) && (!drawn || isDrawn(s, drawn)));
}
