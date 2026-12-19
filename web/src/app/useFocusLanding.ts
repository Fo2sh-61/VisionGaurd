import { useEffect } from 'react';
import { isFocusKey, settingId } from '@/app/settingsIndex';

/** `?focus=<key>` (from Ctrl K) lands on one row or section and lights it
 *  (three pulses, then the ring stays until the next landing or the page is
 *  left). It lands again on every visit, even to the same row. `ready` is false
 *  while the page above the row is still growing: the hook waits, scrolls, and
 *  looks again twice in case the page moved, unless the person has scrolled. A
 *  key the page does not draw lights nothing. */
export function useFocusLanding(focus: string | null, ready: boolean, visit: string) {
  useEffect(() => {
    if (!isFocusKey(focus) || !ready) return;
    // The alert rules, the delivery card and the remote card load on their own
    // reads, so the row may not be there yet: look again for a few seconds.
    let cleanup: (() => void) | null = null;
    let poll: number | undefined;
    const land = (el: HTMLElement) => {
      el.scrollIntoView({ block: 'start' });
      el.classList.remove('set-focus');
      void el.offsetWidth;   // so a second landing on the same row pulses again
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
        else if (++tries >= 40) window.clearInterval(poll);   // 6 s: a row this role does not draw
      }, 150);
    }
    return () => {
      if (poll !== undefined) window.clearInterval(poll);
      cleanup?.();
    };
  }, [focus, ready, visit]);
}
