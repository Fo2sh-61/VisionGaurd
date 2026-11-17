/** The Cameras list and the wall share one state, kept in the address:
 *
 *    filter   all (left out) | attendance | counting | vehicles | intrusion |
 *             stations | offline
 *    q        the search text
 *    p        the wall's page, counted from 1
 *
 *  In the address so the wall opens on exactly what the list showed, a link
 *  from another page lands on the right chip, and a camera opened from either
 *  can walk the same selection. The phone has no grid size (the console's
 *  `n`). */

import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { parseFilter } from './board';
import type { BoardFilter } from './board';

export interface BoardParams {
  filter: BoardFilter;
  q: string;
  /** Counted from 0. */
  page: number;
  /** Change some at once; `replace` keeps the history entry (typing in the
   *  search box), so Back is not a keystroke. */
  set: (changes: Partial<{ filter: BoardFilter; q: string; page: number }>, replace?: boolean) => void;
  /** The same state as a query string, for a link to another screen. */
  query: (extra?: Record<string, string | null>) => string;
}

export function useBoardParams(): BoardParams {
  const [params, setParams] = useSearchParams();
  const filter = parseFilter(params.get('filter'));
  const q = params.get('q') ?? '';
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
      if ('page' in changes) put('p', changes.page ? String(changes.page + 1) : null);
      return next;
    }, { replace });
  }, [setParams]);

  const query = useCallback((extra: Record<string, string | null> = {}) => {
    const out = new URLSearchParams();
    if (filter !== 'all') out.set('filter', filter);
    if (q) out.set('q', q);
    for (const [k, v] of Object.entries(extra)) {
      if (v === null) out.delete(k);
      else out.set(k, v);
    }
    const text = out.toString();
    return text ? `?${text}` : '';
  }, [filter, q]);

  return useMemo(() => ({ filter, q, page, set, query }), [filter, q, page, set, query]);
}
