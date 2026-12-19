import { SETTINGS, SECTIONS, type SectionKey } from '@/app/settingsIndex';

/** Settings on the phone is four tabs. The camera, AI analysis, remote access
 *  and website cards moved to System health. */
export type SettingsTab = 'general' | 'alerts' | 'parents' | 'reports';
export const SETTINGS_TABS: SettingsTab[] = ['general', 'alerts', 'parents', 'reports'];

export const asTab = (v: string | null): SettingsTab =>
  SETTINGS_TABS.find((t) => t === v) ?? 'general';

/** Which card is drawn on which tab. `?only=<card>` draws one of these alone. */
export const CARD_TAB = {
  profile: 'general', week: 'general', recordings: 'general',
  alerts: 'alerts', delivery: 'alerts',
  whatsapp: 'parents', messages: 'parents', who: 'parents',
  reports: 'reports', privacy: 'reports',
} as const satisfies Record<string, SettingsTab>;
export type CardName = keyof typeof CARD_TAB;

const SECTION_HOME: Partial<Record<SectionKey, SettingsTab | 'system'>> = {
  'section-profile': 'general', 'section-recording': 'general',
  'section-alerts': 'alerts', 'section-delivery': 'alerts', 'section-recipients': 'alerts',
  'section-reports': 'reports',
  'section-cameras': 'system', 'section-ai': 'system', 'section-remote': 'system', 'section-website': 'system',
};

/** Where a search result's `?focus=` key lives: a Settings tab, or System health. */
export function homeOf(focus: string | null): SettingsTab | 'system' | null {
  if (!focus) return null;
  const section = SECTIONS.some((s) => s.key === focus)
    ? (focus as SectionKey)
    : SETTINGS.find((s) => s.key === focus)?.section;
  return section ? SECTION_HOME[section] ?? null : null;
}
