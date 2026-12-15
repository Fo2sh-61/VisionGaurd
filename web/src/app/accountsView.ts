import type { MessageKey } from '@/i18n';
import type { Role, User } from '@/types';
import type { Translate } from '@/app/LanguageContext';

/** What the Accounts screen says and decides, once, for the console and the
 *  phone (spec 030). Markup and CSS stay in each app. */

export const ROLES: Role[] = ['admin', 'it'];

/** One cell of the capability table: yes, no, or a short limit in words. */
export type CapCell = boolean | MessageKey;

/** What each role may do, in the design's order (spec 038). A description of
 *  the policy, not the policy itself: the engine decides, by path
 *  (auth/deps.py). A Teacher is wire role `it`. */
export const CAPS: { label: MessageKey; admin: CapCell; it: CapCell }[] = [
  { label: 'v2.health.nCap1', admin: true, it: true },
  { label: 'v2.health.nCap2', admin: true, it: true },
  { label: 'v2.health.nCap3', admin: true, it: 'v2.health.todayOnly' },
  { label: 'v2.health.nCap4', admin: true, it: false },
  { label: 'v2.health.nCap5', admin: true, it: false },
  { label: 'v2.health.nCap6', admin: true, it: false },
  { label: 'v2.health.nCap7', admin: true, it: false },
  { label: 'v2.health.nCap8', admin: true, it: 'v2.health.appearanceLanguage' },
  { label: 'v2.health.nCap9', admin: true, it: false },
];

/** True when this account is the only enabled manager, so its role cannot be
 *  taken away. The engine refuses it too (409); this only says so before the
 *  request is sent. */
export function isLastManager(users: User[], user: User): boolean {
  return user.role === 'admin' && users.filter((u) => u.role === 'admin').length <= 1;
}

export const roleWord = (role: Role): MessageKey =>
  role === 'admin' ? 'v2.health.roleAdmin' : 'v2.health.roleIt';

/** The sentence beside the list when the engine refused a role change. */
export function roleRefusal(err: unknown, t: Translate): string {
  return t('users.roleFailed', {
    reason: err instanceof Error ? err.message : t('common.engineRefused'),
  });
}

/** Only the person looking at the page is known to be here right now. For
 *  everyone else the engine knows the last sign-in, and that is what is shown. */
export function lastSeen(user: User, meId: string, t: Translate): string {
  return user.id === meId ? t('v2.health.activeNow') : user.lastActive;
}
