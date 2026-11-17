import type { MessageKey } from '@/i18n';
import type { Role, User } from '@/types';
import type { Translate } from '@/app/LanguageContext';

/** What the Accounts screen says and decides, once, for the console and the
 *  phone (spec 030). Markup and CSS stay in each app. */

export const ROLES: Role[] = ['admin', 'it'];

/** What each role may do, in the design's order. A description of the policy,
 *  not the policy itself: the engine decides, by path (auth/deps.py). Adding
 *  or removing a camera is an administrator's change there (`/sources` and
 *  `/cameras` writes), so IT reads "No" on that row. */
export const CAPS: { label: MessageKey; admin: boolean; it: boolean }[] = [
  { label: 'v2.health.cap1', admin: true, it: true },
  { label: 'v2.health.cap2', admin: true, it: false },
  { label: 'v2.health.cap3', admin: true, it: false },
  { label: 'v2.health.cap4', admin: true, it: false },
  { label: 'v2.health.cap5', admin: true, it: false },
  { label: 'v2.health.cap6', admin: true, it: false },
  { label: 'v2.health.cap8', admin: true, it: false },
  { label: 'v2.health.cap7', admin: true, it: false },
];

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
