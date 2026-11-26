/** Whether this device is getting answers from the site, and whether it is
 *  being asked to open the site link first (spec 020, T039). */

import { useSyncExternalStore } from 'react';
import { getSiteLinkState, subscribeSiteLink, type SiteLinkState } from '@/services/http';
import { isPaired } from '@/services/relay';

/** `ok`, `offline` (no answer for 5 s, with the time of the last one) or
 *  `mismatch` (somebody else answered at the site's address). */
export function useSiteLink(): SiteLinkState {
  return useSyncExternalStore(subscribeSiteLink, getSiteLinkState);
}

/** True for an app served from the website (a Vite base of `/app/` or
 *  `/console/`, never `/`) that has not been paired with a site: it has no
 *  engine to ask, so it shows one plain instruction instead of a sign-in form. */
export function needsSiteLink(): boolean {
  return (import.meta.env.BASE_URL ?? '/') !== '/' && !isPaired();
}
