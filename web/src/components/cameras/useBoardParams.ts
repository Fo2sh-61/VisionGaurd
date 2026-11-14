/** The Cameras page and the wall share one state, kept in the address:
 *
 *    filter   all (left out) | attendance | counting | vehicles | intrusion |
 *             stations | offline         other pages link here with it
 *    q        the search text
 *    n        grid size 2, 3 or 4        also remembered for the session
 *    camera   a camera id: the single-camera view is open on it
 *    p        the wall's page, counted from 1
 *
 *  In the address so the wall opens on exactly what the grid showed, a link
 *  from another page lands on the right filter, and Back closes the single
 *  view. Grid size is also kept in session storage; the page works without it
 *  (private windows, blocked storage). */

import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { parseFilter } from './board';
import type { BoardFilter } from './board';

export type GridSize = 2 | 3 | 4;
export const GRID_SIZES: GridSize[] = [2, 3, 4];

const STORE_KEY = 'vg.cameras.grid';

function remembered(): GridSize | null {
  try {
    const stored = Number(sessionStorage.getItem(STORE_KEY));
    return (GRID_SIZES as number[]).includes(stored) ? (stored as GridSize) : null;
  } catch {
    return null;
  }
}

function remember(n: GridSize): void {
  try {
    sessionStorage.setItem(STORE_KEY, String(n));
  } catch {
    /* a convenience, not a requirement */
  }
}

export interface BoardParams {
  filter: BoardFilter;
  q: string;
  n: GridSize;
  camera: string | null;
  /** Counted from 0. */
  page: number;
  /** Change some of them at once. `null` removes one. `replace` keeps the
   *  history entry (typing in the search box), so Back is not a keystroke. */
  set: (changes: Partial<{
    filter: BoardFilter; q: string; n: GridSize; camera: string | null; page: number;
  }>, replace?: boolean) => void;
  /** The same state as a query string, for a link to the other screen. */
  query: (extra?: Record<string, string | null>) => string;
}

export function useBoardParams(): BoardParams {
  const [params, setParams] = useSearchParams();

  const filter = parseFilter(params.get('filter'));
  const q = params.get('q') ?? '';
  const asked = Number(params.get('n'));
  const n: GridSize = (GRID_SIZES as number[]).includes(asked)
    ? (asked as GridSize)
    : (remembered() ?? 3);
  const camera = params.get('camera');
  const pageAsked = Number(params.get('p'));
  const page = Number.isFinite(pageAsked) && pageAsked >= 1 ? Math.floor(pageAsked) - 1 : 0;

  const set = useCallback<BoardParams['set']>((changes, replace = false) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      const put = (key: string, value: string | null) => {
        if (value === null || value === '') next.delete(key);
        else next.set(key, value);
      };
      if ('filter' in changes) put('filter', changes.filter === 'all' ? null : changes.filter ?? null);
      if ('q' in changes) put('q', changes.q ?? null);
      if ('n' in changes && changes.n) {
        remember(changes.n);
        put('n', String(changes.n));
      }
      if ('camera' in changes) put('camera', changes.camera ?? null);
      if ('page' in changes) put('p', changes.page ? String(changes.page + 1) : null);
      return next;
    }, { replace });
  }, [setParams]);

  const query = useCallback((extra: Record<string, string | null> = {}) => {
    const out = new URLSearchParams();
    if (filter !== 'all') out.set('filter', filter);
    if (q) out.set('q', q);
    out.set('n', String(n));
    for (const [k, v] of Object.entries(extra)) {
      if (v === null) out.delete(k);
      else out.set(k, v);
    }
    const text = out.toString();
    return text ? `?${text}` : '';
  }, [filter, q, n]);

  return useMemo(
    () => ({ filter, q, n, camera, page, set, query }),
    [filter, q, n, camera, page, set, query],
  );
}
