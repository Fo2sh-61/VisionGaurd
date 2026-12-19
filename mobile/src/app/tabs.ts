/** The nursery phone's tab bar, and which tab and header every screen belongs to.
 *
 *  Spec 039 (nursery phone, design "VisionGuard Phone"): one bar that scrolls
 *  sideways through every page, no More tab. Home, Rooms, Pickups and Cameras
 *  first, then Danger areas and Incidents for everyone, then the Manager's
 *  pages, and Account last. A Teacher's bar has no Manager tab at all: the
 *  engine refuses a Teacher on those paths anyway (`auth/deps.py`), so a tab
 *  would only lead to a refusal.
 *
 *  The icons are the phone design's own (`P_IC`), drawn in an 18 x 18 box. */

import type { MessageKey } from '@/i18n';
import type { Role } from '@/types';
import type { PhoneWord } from './phoneWords';

export type TabId =
  | 'home' | 'rooms' | 'pickup' | 'cameras' | 'intrusion' | 'incidents'
  | 'attendance' | 'people' | 'insights' | 'system' | 'settings' | 'account';

export interface TabDef {
  id: TabId;
  path: string;
  /** The short word under the icon. */
  label: PhoneWord;
  /** SVG path data, 18 x 18. */
  icon: string;
  /** Manager only; undefined = everyone. */
  role?: Role;
}

export const TABS: TabDef[] = [
  { id: 'home', path: '/', label: 'tab.home', icon: 'M3 8 L9 3 L15 8 V15 H3 Z' },
  { id: 'rooms', path: '/rooms', label: 'tab.rooms', icon: 'M3 3 H8 V8 H3 Z M10 3 H15 V8 H10 Z M3 10 H8 V15 H3 Z M10 10 H15 V15 H10 Z' },
  { id: 'pickup', path: '/pickup', label: 'tab.pickup', icon: 'M6 4.2 a2 2 0 1 0 .01 0 M2.8 14.5 c0-2.6 1.5-4 3.2-4 s3.2 1.4 3.2 4 M12.5 7.6 a1.5 1.5 0 1 0 .01 0 M10.6 14.5 c0-1.9 .9-3 1.9-3 s1.9 1.1 1.9 3' },
  { id: 'cameras', path: '/cameras', label: 'tab.cameras', icon: 'M2.5 5.5 H11.5 V12.5 H2.5 Z M11.5 7.8 L15.5 5.5 V12.5 L11.5 10.2' },
  { id: 'intrusion', path: '/intrusion', label: 'tab.intrusion', icon: 'M9 2.8 L16 14.8 H2 Z M9 7.4 V10.6 M9 12.7 v.1' },
  { id: 'incidents', path: '/incidents', label: 'tab.incidents', icon: 'M4 2.8 H11 L14 5.8 V15.2 H4 Z M6.5 8 H11.5 M6.5 10.6 H11.5 M6.5 13.2 H9.5' },
  { id: 'attendance', path: '/attendance', label: 'tab.attendance', role: 'admin', icon: 'M3.5 9.5 L7.5 13.5 L14.5 5' },
  { id: 'people', path: '/people', label: 'tab.people', role: 'admin', icon: 'M6.2 3.5 a2.3 2.3 0 1 0 0.01 0 M2.8 14.5 c0-2.6 1.7-4 3.4-4 s3.4 1.4 3.4 4 M12.3 5.5 a2 2 0 1 0 0.01 0 M11.5 11.3 c1.9 .3 3.4 1.5 3.4 3.2' },
  { id: 'insights', path: '/insights', label: 'tab.insights', role: 'admin', icon: 'M4 14 V8 M9 14 V4.5 M14 14 V10.5' },
  { id: 'system', path: '/system', label: 'tab.system', role: 'admin', icon: 'M2.5 9.5 H6 L8 5 L10.5 13 L12.5 9.5 H15.5' },
  { id: 'settings', path: '/settings', label: 'tab.settings', role: 'admin', icon: 'M3 6.2 H15 M3 11.8 H15 M7 4.6 a1.6 1.6 0 1 0 0.01 0 M11.5 10.2 a1.6 1.6 0 1 0 0.01 0' },
  { id: 'account', path: '/account', label: 'tab.account', icon: 'M9 3.5 a2.5 2.5 0 1 0 .01 0 M4 15 c0-3 2.2-4.5 5-4.5 s5 1.5 5 4.5' },
];

/** The tabs this role gets, in bar order. */
export function tabsFor(role: Role | undefined): TabDef[] {
  return TABS.filter((tab) => !tab.role || tab.role === role);
}

/** A screen title: a shared word, or one of the phone's own. */
export type TitleKey = { key: MessageKey } | { phone: PhoneWord };

export interface ScreenDef {
  /** Matches the path exactly, or anything under it (`/people/` + more). */
  prefix: string;
  tab: TabId;
  /** The back header's title. A screen about one thing (a camera, a room)
   *  replaces it with that thing's name through `PageChrome`. */
  title: TitleKey;
  /** Where Back goes when there is no earlier screen in this visit - a
   *  reload, or a link opened from outside. */
  parent: string;
}

/** Longest prefix first: `/people/enrol` must match before `/people`. */
const SCREENS: ScreenDef[] = [
  { prefix: '/people/enrol', tab: 'people', title: { key: 'v2.people.enrolFace' }, parent: '/people' },
  { prefix: '/cameras/wall', tab: 'cameras', title: { key: 'nav.cameras.label' }, parent: '/cameras' },
  { prefix: '/cameras', tab: 'cameras', title: { key: 'nav.cameras.label' }, parent: '/cameras' },
  { prefix: '/search', tab: 'home', title: { phone: 'title.search' }, parent: '/' },
  { prefix: '/evacuation', tab: 'home', title: { phone: 'evacuation' }, parent: '/' },
  { prefix: '/alerts', tab: 'home', title: { key: 'bell.title' }, parent: '/' },
  // Ask is a screen of its own on the phone (spec 030): no tab bar, and Back
  // returns to wherever it was opened from.
  { prefix: '/ask', tab: 'home', title: { key: 'v2.home.askTitle' }, parent: '/' },
  { prefix: '/settings/sent', tab: 'settings', title: { key: 'v2.sent.title' }, parent: '/settings' },
  { prefix: '/users', tab: 'settings', title: { key: 'nav.users.label' }, parent: '/settings' },
  { prefix: '/plan', tab: 'settings', title: { key: 'v2.licence.planTitle' }, parent: '/settings' },
  { prefix: '/rooms', tab: 'rooms', title: { key: 'nav.rooms.label' }, parent: '/rooms' },
  { prefix: '/pickup', tab: 'pickup', title: { phone: 'title.pickup' }, parent: '/pickup' },
  { prefix: '/intrusion', tab: 'intrusion', title: { key: 'nav.intrusion.label' }, parent: '/intrusion' },
  { prefix: '/incidents', tab: 'incidents', title: { key: 'nav.incidents.label' }, parent: '/incidents' },
  { prefix: '/attendance', tab: 'attendance', title: { key: 'nav.attendance.label' }, parent: '/attendance' },
  { prefix: '/people', tab: 'people', title: { key: 'nav.people.label' }, parent: '/people' },
  { prefix: '/insights', tab: 'insights', title: { key: 'nav.insights.label' }, parent: '/insights' },
  { prefix: '/system', tab: 'system', title: { key: 'nav.system.label' }, parent: '/system' },
  { prefix: '/settings', tab: 'settings', title: { key: 'nav.settings.label' }, parent: '/settings' },
  { prefix: '/account', tab: 'account', title: { phone: 'title.account' }, parent: '/account' },
];

function clean(pathname: string): string {
  return pathname.replace(/\/+$/, '') || '/';
}

/** A tab's own screen gets the top bar, the search bar and the tab bar;
 *  everything below it gets a back header and no tab bar. */
export function isTabRoot(pathname: string): boolean {
  const path = clean(pathname);
  return TABS.some((tab) => tab.path === path);
}

function matches(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

export function screenFor(pathname: string): ScreenDef | null {
  return SCREENS.find((screen) => matches(pathname, screen.prefix)) ?? null;
}

/** Which tab lights for a path. */
export function tabFor(pathname: string): TabId {
  const path = clean(pathname);
  const root = TABS.find((tab) => tab.path === path);
  if (root) return root.id;
  return screenFor(path)?.tab ?? 'home';
}
