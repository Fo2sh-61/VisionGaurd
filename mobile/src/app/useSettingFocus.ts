import { useEffect } from 'react';
import { isFocusKey, settingId } from '@/app/settingsIndex';

/** `?focus=<key>` (from search) lands on one row or section and lights it.
 *
 *  The sections above it grow while data loads, so it waits for `ready`,
 *  scrolls, and looks again twice in case the page moved, unless the person
 *  has scrolled. A key the page does not draw lights nothing (it stops looking
 *  after six seconds). `visit` makes a second landing on the same row pulse
 *  again. Used by Settings and by System health, which now holds the camera
 *  cards. */
export function useSettingFocus(focus: string | null, ready: boolean, visit: string) {
  useEffect(() => {
    if (!isFocusKey(focus) || !ready) return;
    let cleanup: (() => void) | null = null;
    let poll: number | undefined;
    const land = (el: HTMLElement) => {
      el.scrollIntoView({ block: 'start' });
      el.classList.remove('set-focus');
      void el.offsetWidth;
      el.classList.add('set-focus');
      let moved = false;
      const stop = () => { moved = true; };
      const events = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const;
      events.forEach((e) => window.addEventListener(e, stop, { passive: true }));
      const again = [350, 900].map((ms) => window.setTimeout(() => {
        if (!moved) el.scrollIntoView({ block: 'start' });
      }, ms));
      cleanup = () => {
        again.forEach(window.clearTimeout);
        events.forEach((e) => window.removeEventListener(e, stop));
        el.classList.remove('set-focus');
      };
    };
    const first = document.getElementById(settingId(focus));
    if (first) land(first);
    else {
      let tries = 0;
      poll = window.setInterval(() => {
        const el = document.getElementById(settingId(focus));
        if (el) { window.clearInterval(poll); land(el); }
        else if (++tries >= 40) window.clearInterval(poll);
      }, 150);
    }
    return () => {
      if (poll !== undefined) window.clearInterval(poll);
      cleanup?.();
    };
  }, [focus, ready, visit]);
}
