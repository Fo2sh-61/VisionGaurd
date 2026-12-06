/*  Emails that signed in on this device, newest first, for the sign-in
 *  page's suggestion list (and the last "Remember me" choice).
 *
 *  Only on this device, only addresses (never a password), at most MAX.
 *  Each one has an x in the list to forget it. Identical copy in the phone
 *  app (`mobile/src/app/recentEmails.ts`). */

const KEY = 'vg.recentEmails';
const REMEMBER_KEY = 'vg.rememberMe';
const MAX = 6;

function read(): string[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(parsed) ? parsed.filter((e): e is string => typeof e === 'string') : [];
  } catch {
    return [];
  }
}

function write(list: string[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    /* storage blocked: no suggestions, nothing breaks */
  }
}

export function recentEmails(): string[] {
  return read();
}

/** After a successful sign-in: this address moves to the top. */
export function rememberEmail(email: string): void {
  const clean = email.trim().toLowerCase();
  if (!clean) return;
  write([clean, ...read().filter((e) => e !== clean)].slice(0, MAX));
}

export function forgetEmail(email: string): void {
  write(read().filter((e) => e !== email));
}

/** The suggestions for what is typed so far: addresses starting with it
 *  first, then ones containing it. Nothing typed: all of them. */
export function matchEmails(typed: string, list: string[]): string[] {
  const q = typed.trim().toLowerCase();
  if (!q) return list;
  const starts = list.filter((e) => e.startsWith(q) && e !== q);
  const contains = list.filter((e) => !e.startsWith(q) && e.includes(q));
  return [...starts, ...contains];
}

export function lastRememberChoice(): boolean {
  try {
    return localStorage.getItem(REMEMBER_KEY) === '1';
  } catch {
    return false;
  }
}

export function saveRememberChoice(on: boolean): void {
  try {
    localStorage.setItem(REMEMBER_KEY, on ? '1' : '0');
  } catch {
    /* storage blocked */
  }
}
