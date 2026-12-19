import { useEffect, useRef, useState } from 'react';

/** One extra read for the Ctrl K preview, made when its row becomes the
 *  active one (a report's figures only when asked for, as reading one is audited) (spec 038, search everything, S-D9): an adult's or a child's
 *  profile, a report's figures. It waits a moment first, so arrowing past a row
 *  reads nothing, keeps the answer for a few seconds (and is cleared whenever the search opens), and says `loading` until it
 *  arrives and `failed` if it does not, so the preview never shows a guess. */

export type PreviewRead<T> =
  | { state: 'idle' }
  | { state: 'loading' }
  | { state: 'ready'; data: T }
  | { state: 'failed' };

const WAIT_MS = 250;
const KEEP_MS = 10_000;
const kept = new Map<string, { at: number; data: unknown }>();

/** Forget every kept answer. Called each time the search opens (and when the
 *  role changes), so a profile or report edited meanwhile is read again. */
export function clearPreviewReads(): void { kept.clear(); }

type Held<T> = { key: string; read: PreviewRead<T> };

/** `key` null means nothing to read (the state is `idle`). Include everything
 *  the answer depends on in the key (the person, the date, the role). */
export function usePreviewRead<T>(key: string | null, load: () => Promise<T>): PreviewRead<T> {
  const [held, setHeld] = useState<Held<T> | null>(null);
  const loader = useRef(load);
  loader.current = load;

  useEffect(() => {
    if (key === null) { setHeld(null); return; }
    const hit = kept.get(key);
    if (hit && Date.now() - hit.at < KEEP_MS) {
      setHeld({ key, read: { state: 'ready', data: hit.data as T } });
      return;
    }
    setHeld({ key, read: { state: 'loading' } });
    let live = true;
    const timer = window.setTimeout(() => {
      loader.current().then(
        (data) => {
          if (!live) return;
          kept.set(key, { at: Date.now(), data });
          setHeld({ key, read: { state: 'ready', data } });
        },
        () => { if (live) setHeld({ key, read: { state: 'failed' } }); },
      );
    }, WAIT_MS);
    return () => { live = false; window.clearTimeout(timer); };
  }, [key]);

  if (key === null) return { state: 'idle' };
  return held && held.key === key ? held.read : { state: 'loading' };
}
