/** The public website's pages the app links to (spec 029 account menu; the
 *  phone's More tab since spec 030). One list for both apps, so a page that
 *  moves is fixed once. Opened in the browser, never inside the app. */

import type { Language, MessageKey } from '@/i18n';

export const SITE = 'https://www.vision-guard.org';

/** Pages of the public site that answer today (each was fetched and returned
 *  200 on 16 Nov 2026). Arabic pages live under /ar. */
export const LEARN: { key: MessageKey; path: string }[] = [
  { key: 'v2.menu.lmHow', path: '/#how' },
  { key: 'v2.menu.lmHonest', path: '/#honest' },
  { key: 'v2.menu.lmMobile', path: '/#mobile' },
  { key: 'v2.menu.lmAbout', path: '/about.html' },
  { key: 'v2.menu.lmTrust', path: '/trust.html' },
  { key: 'v2.menu.lmPrivacy', path: '/trust.html#privacy' },
];

/** The site's root in the reader's language. */
export function siteRoot(language: Language): string {
  return SITE + (language === 'ar' ? '/ar' : '');
}

/** The help page in the reader's language. */
export function helpUrl(language: Language): string {
  return `${siteRoot(language)}/help.html`;
}

/** Where a person makes a website account, or signs in to one. */
export function accountUrl(language: Language): string {
  return `${SITE}/account/index.html${language === 'ar' ? '?lang=ar' : ''}`;
}

/** The website's sign-up form on its own, for the frame on our Sign up page. */
export function signUpFormUrl(language: Language, dark: boolean): string {
  return `${SITE}/account/embed.html?lang=${language}&theme=${dark ? 'dark' : 'light'}`;
}

/** Where a person with a website account opens the site assigned to them. */
export function consoleUrl(language: Language): string {
  return `${SITE}/account/console.html${language === 'ar' ? '?lang=ar' : ''}`;
}

/** A serial read left to right inside Arabic text: hyphens that cannot break,
 *  the whole thing isolated. */
export function isolateSerial(serial: string): string {
  return `⁦${serial.replace(/-/g, '‑')}⁩`;
}
