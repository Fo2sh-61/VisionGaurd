/** Full screen for one element, on a phone: the browser's real full screen
 *  where it allows it, otherwise (an iPhone's browser, or an app already in
 *  full screen from the wall) the page's own full-screen state, drawn by CSS.
 *  It never turns the phone (no `screen.orientation.lock`).
 *
 *  `on` is what the page should draw. Only a tap may ask the browser, so
 *  `toggle` is for a button. It is kept in step with `fullscreenchange`
 *  (a system gesture can leave full screen without the button) and it always
 *  gives full screen back when the page goes away. */

import { useCallback, useEffect, useRef, useState } from 'react';

export function useFullscreen<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [on, setOn] = useState(false);
  /** The browser, not just the page, holds this element in full screen. */
  const native = useRef(false);

  useEffect(() => {
    const onChange = () => {
      if (native.current && document.fullscreenElement !== ref.current) {
        native.current = false;
        setOn(false);
      }
    };
    document.addEventListener('fullscreenchange', onChange);
    return () => {
      document.removeEventListener('fullscreenchange', onChange);
      if (native.current && document.fullscreenElement === ref.current) {
        void document.exitFullscreen().catch(() => {});
      }
      native.current = false;
    };
  }, []);

  const exit = useCallback(() => {
    if (native.current && document.fullscreenElement === ref.current) {
      void document.exitFullscreen().catch(() => {});
    }
    native.current = false;
    setOn(false);
  }, []);

  const toggle = useCallback(() => {
    if (on) {
      exit();
      return;
    }
    const el = ref.current;
    // Something else (the whole wall) is already full screen: leave that
    // alone and draw this one inside it.
    if (el && document.fullscreenEnabled && !document.fullscreenElement && el.requestFullscreen) {
      setOn(true);
      void el.requestFullscreen().then(
        () => { native.current = true; },
        () => { /* refused: the page's own state stands */ },
      );
      return;
    }
    setOn(true);
  }, [on, exit]);

  return { ref, on, toggle, exit };
}
