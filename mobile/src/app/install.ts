/** Installing the phone app from the website (spec 036).
 *
 *  Three ways, decided by the phone, never guessed from the screen size alone:
 *  - `prompt`: Android Chrome (and Edge, Samsung Internet) has handed us its
 *    own install question, so our Install button asks it.
 *  - `ios-safari`: an iPhone in Safari. Apple gives a page no install button,
 *    so we show the two taps (Share, then Add to Home Screen).
 *  - `ios-other`: an iPhone in another browser or an app's own browser. We say
 *    to open the page in Safari and offer to copy the address.
 *  - `android-menu`: Android, sent here by the website's Download button, but
 *    Chrome has not handed us its question (yet). We point to Chrome's own
 *    menu, so the Download button never lands on a page with nothing to do.
 *  Anything else (a PC, the installed app itself, the site's own computer, a
 *  browser that cannot install) gets `null`: no offer, no link, nothing that
 *  does nothing (P36-FR-004).
 *
 *  The one-time offer is remembered on the phone (P36-FR-001). Clearing the
 *  browser's data may bring it back once; that is accepted in the spec. */

import { useSyncExternalStore } from 'react';

export type InstallWay = 'prompt' | 'android-menu' | 'ios-safari' | 'ios-other';

interface PromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const OFFERED_KEY = 'vg.install.offered';
/** Set by the website's Console page ("Install the phone app") just before it
 *  opens the app in the same tab: show the install card once more, on purpose. */
const ASKED_KEY = 'vg.install.ask';

let deferred: PromptEvent | null = null;
let installed = false;
/** Reached from the website's Download button (`?install` in the address). */
let fromDownload = false;
let version = 0;
const listeners = new Set<() => void>();

function emit(): void {
  version += 1;
  listeners.forEach((fn) => fn());
}

/** Called once at start-up, before React: Chrome may fire its event early. */
export function watchInstallPrompt(): void {
  if (typeof window === 'undefined') return;
  // The website's Download button opens `./app/?install`: show the install
  // card even if it was offered before, then take the word out of the address.
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.has('install')) {
      fromDownload = true;
      window.sessionStorage.setItem(ASKED_KEY, '1');
      url.searchParams.delete('install');
      window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash);
    }
  } catch { /* storage blocked: the app still opens */ }
  // Opened from its icon: it is installed. On Android the browser shares this
  // storage with the app, so the browser will not offer it again either.
  if (isStandalone()) markOffered();
  window.addEventListener('beforeinstallprompt', (event) => {
    // Without this Chrome shows its own banner as well as ours.
    event.preventDefault();
    deferred = event as PromptEvent;
    emit();
  });
  window.addEventListener('appinstalled', () => {
    deferred = null;
    installed = true;
    markOffered();
    emit();
  });
}

export function isStandalone(): boolean {
  try {
    if (window.matchMedia('(display-mode: standalone)').matches) return true;
    if (window.matchMedia('(display-mode: fullscreen)').matches) return true;
  } catch { /* old browser: fall through */ }
  return (navigator as Navigator & { standalone?: boolean }).standalone === true;
}

function isIos(ua: string): boolean {
  if (/iPhone|iPad|iPod/.test(ua)) return true;
  // iPadOS asks for the desktop site and says "Macintosh"; only touch gives it away.
  return /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
}

function isTouchDevice(): boolean {
  try {
    return window.matchMedia('(pointer: coarse)').matches;
  } catch {
    return false;
  }
}

/** Not Safari: Chrome, Firefox, Edge, Opera, Google's app and the browsers
 *  inside Facebook, Instagram, WhatsApp and LINE. */
const IOS_NOT_SAFARI = /CriOS|FxiOS|EdgiOS|OPiOS|OPT\/|GSA\/|FBAN|FBAV|Instagram|WhatsApp|Line\//;

/** How this phone can install the app right now, or null. */
export function installWay(): InstallWay | null {
  // The site's own computer serves the app at `/`; it is installed from the website only.
  if ((import.meta.env.BASE_URL ?? '/') === '/') return null;
  if (installed || isStandalone() || !isTouchDevice()) return null;
  const ua = navigator.userAgent;
  if (isIos(ua)) return IOS_NOT_SAFARI.test(ua) ? 'ios-other' : 'ios-safari';
  if (deferred) return 'prompt';
  return fromDownload && /Android/.test(ua) ? 'android-menu' : null;
}

function storage(): Storage | null {
  try { return window.localStorage; } catch { return null; }
}

export function wasOffered(): boolean {
  return storage()?.getItem(OFFERED_KEY) === '1';
}

export function markOffered(): void {
  try { storage()?.setItem(OFFERED_KEY, '1'); } catch { /* private window */ }
}

/** True once if the website asked for the card; the request is used up here. */
export function takeAskedFromWebsite(): boolean {
  try {
    if (window.sessionStorage.getItem(ASKED_KEY) !== '1') return false;
    window.sessionStorage.removeItem(ASKED_KEY);
    return true;
  } catch {
    return false;
  }
}

/** Ask the phone's own install question (Android). Resolves true when the
 *  person accepted. The question can be asked once per event. */
export async function askToInstall(): Promise<boolean> {
  const event = deferred;
  if (!event) return false;
  deferred = null;
  try {
    await event.prompt();
    const choice = await event.userChoice;
    if (choice.outcome === 'accepted') installed = true;
    return choice.outcome === 'accepted';
  } catch {
    return false;
  } finally {
    emit();
  }
}

function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  let media: MediaQueryList | null = null;
  try {
    media = window.matchMedia('(display-mode: standalone)');
    media.addEventListener('change', fn);
  } catch { /* old browser */ }
  return () => {
    listeners.delete(fn);
    media?.removeEventListener('change', fn);
  };
}

/** The current way to install, kept up to date as Chrome's event arrives. */
export function useInstallWay(): InstallWay | null {
  useSyncExternalStore(subscribe, () => version, () => version);
  return installWay();
}
