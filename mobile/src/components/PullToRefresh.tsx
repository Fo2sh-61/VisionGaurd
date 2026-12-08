import { useEffect, useRef, useState, type RefObject } from 'react';

/** Pull down at the top of a screen to refresh it (owner, 7 Dec 2026).
 *
 *  An installed app has no browser around it, so the phone's own pull to
 *  refresh is gone; this puts it back. Drag down from the top of the page:
 *  a round arrow follows the finger and turns. Let go past the line and the
 *  app reloads - fresh data, and the newest version if one was published.
 *  Let go before it and nothing happens.
 *
 *  It only starts when the page is already at its top and the touch did not
 *  begin inside something that scrolls on its own, so it never fights a
 *  list, a map or a camera picture. The intro does not replay on a refresh
 *  (app/intro.ts plays it once per opening). */

const TRIGGER_PX = 70; // how far the arrow must travel before a release refreshes
const MAX_PX = 110;
const RESIST = 0.5; // the arrow moves half as far as the finger: it feels held

export function PullToRefresh({ target, off = false }: { target: RefObject<HTMLElement | null>; off?: boolean }) {
  const [pull, setPull] = useState(0);
  const [busy, setBusy] = useState(false);
  const pullRef = useRef(0);

  useEffect(() => {
    const el = target.current;
    if (!el || off) return;
    let startY: number | null = null;

    const scrolledInside = (node: EventTarget | null) => {
      for (let n = node as HTMLElement | null; n && n !== el; n = n.parentElement) {
        if (n.scrollTop > 0) return true;
      }
      return false;
    };
    const set = (px: number) => {
      pullRef.current = px;
      setPull(px);
    };

    const onStart = (e: TouchEvent) => {
      startY = e.touches.length === 1 && el.scrollTop <= 0 && !scrolledInside(e.target)
        ? e.touches[0].clientY
        : null;
    };
    const onMove = (e: TouchEvent) => {
      if (startY === null) return;
      const dy = e.touches[0].clientY - startY;
      if (dy <= 0 || el.scrollTop > 0) {
        if (pullRef.current) set(0);
        if (dy < 0) startY = null; // the finger went up: this is a scroll
        return;
      }
      e.preventDefault(); // the page stays put while the arrow is pulled
      set(Math.min(MAX_PX, dy * RESIST));
    };
    const onEnd = () => {
      if (startY === null) return;
      startY = null;
      if (pullRef.current >= TRIGGER_PX) {
        setBusy(true);
        set(TRIGGER_PX);
        window.setTimeout(() => location.reload(), 250); // let the spin be seen
      } else {
        set(0);
      }
    };

    el.addEventListener('touchstart', onStart, { passive: true });
    el.addEventListener('touchmove', onMove, { passive: false });
    el.addEventListener('touchend', onEnd);
    el.addEventListener('touchcancel', onEnd);
    return () => {
      el.removeEventListener('touchstart', onStart);
      el.removeEventListener('touchmove', onMove);
      el.removeEventListener('touchend', onEnd);
      el.removeEventListener('touchcancel', onEnd);
    };
  }, [target, off]);

  if (!pull && !busy) return null;
  const ready = pull >= TRIGGER_PX;
  return (
    <div
      className={`ptr${busy ? ' ptr--busy' : ''}${ready ? ' ptr--ready' : ''}`}
      style={{ transform: `translate(-50%, ${pull - 44}px)`, opacity: Math.min(1, pull / 40) }}
      aria-hidden="true"
    >
      <svg viewBox="0 0 24 24" width="22" height="22" style={busy ? undefined : { transform: `rotate(${pull * 3.2}deg)` }}>
        <path d="M20 12a8 8 0 1 1-2.34-5.66" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M20 4v4.5h-4.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </div>
  );
}
