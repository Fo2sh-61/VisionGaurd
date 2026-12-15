/** Choices that belong to this device, not the site or the account: which page
 *  opens after signing in here, and whether new alerts make a sound here. Kept
 *  in the browser like the theme. A browser that refuses storage (a private
 *  window) simply keeps the defaults; nothing breaks. */

const START = 'vg.startPage';
const SOUND = 'vg.alertSound';

export const START_PAGES = ['/', '/intrusion', '/cameras', '/attendance', '/system'] as const;
export type StartPage = (typeof START_PAGES)[number];

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Storage refused: the choice lasts for this page only.
  }
}

export function startPage(): StartPage {
  const saved = read(START);
  return (START_PAGES as readonly string[]).includes(saved ?? '') ? (saved as StartPage) : '/';
}

export function setStartPage(page: StartPage): void {
  write(START, page);
}

/** On unless somebody switched it off here. */
export function alertSound(): boolean {
  return read(SOUND) !== 'off';
}

export function setAlertSound(on: boolean): void {
  write(SOUND, on ? 'on' : 'off');
}

let audio: AudioContext | null = null;

/** A short two-note chime. Browsers allow sound only after the person has
 *  clicked something on the page; until then this stays silent rather than
 *  failing, which is the browser's rule, not ours. */
export function chime(): void {
  try {
    const Ctx = window.AudioContext
      ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return;
    audio ??= new Ctx();
    if (audio.state === 'suspended') void audio.resume();
    const now = audio.currentTime;
    [880, 1320].forEach((freq, i) => {
      const ctx = audio as AudioContext;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq;
      const at = now + i * 0.16;
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(0.18, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.28);
      osc.connect(gain).connect(ctx.destination);
      osc.start(at);
      osc.stop(at + 0.3);
    });
  } catch {
    // No sound device, or the browser refused: silence, never an error.
  }
}
