import { useEffect, useMemo, useState } from 'react';
import { useAccount } from '@/app/AuthContext';
import { getReportList } from '@/services/api';
import type { ReportListItem } from '@/services/wire';

/** The in-app "report ready" notice (spec 038, slice 5, contract section 9).
 *
 *  No new kind of attention item: the bell asks `GET /reports?limit=2` for the
 *  newest report that is final and shows one row for it, linking to the reader.
 *  "Seen" is kept on this browser only (`vg.report.seen`: the refs already
 *  opened). It is the in-app notice, so it needs neither e-mail nor the sender.
 *  Manager only; for anyone else, or while the engine does not answer, there is
 *  simply no row (a missing notice is not a claim). */

export const SEEN_KEY = 'vg.report.seen';
const SEEN_MAX = 60;
const CHECK_MS = 60_000;
const EVENT = 'vg:report-seen';

function readSeen(): string[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(SEEN_KEY) ?? '[]');
    if (Array.isArray(parsed)) return parsed.filter((r): r is string => typeof r === 'string');
    // An older single-string value.
    return typeof parsed === 'string' ? [parsed] : [];
  } catch {
    return [];
  }
}

/** Remember that this report was opened here. Safe where storage is blocked. */
export function markReportSeen(ref: string): void {
  const known = readSeen();
  if (known.includes(ref)) return;
  try {
    localStorage.setItem(SEEN_KEY, JSON.stringify([...known, ref].slice(-SEEN_MAX)));
  } catch {
    /* blocked or full: the notice shows again, nothing worse */
  }
  window.dispatchEvent(new Event(EVENT));
}

export interface ReportNotice {
  item: ReportListItem | null;
  unseen: boolean;
}

export function useReportNotice(): ReportNotice {
  const manager = useAccount().role === 'admin';
  const [item, setItem] = useState<ReportListItem | null>(null);
  const [seen, setSeen] = useState<string[]>(readSeen);

  useEffect(() => {
    if (!manager) {
      setItem(null);
      return undefined;
    }
    let live = true;
    const load = () => {
      void getReportList(undefined, 2)
        .then((list) => {
          if (live) setItem(list.items.find((i) => i.final) ?? null);
        })
        .catch(() => {
          // The notice is a convenience: when the engine does not answer there
          // is nothing to claim, so there is no row.
          if (live) setItem(null);
        });
    };
    load();
    const id = setInterval(load, CHECK_MS);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [manager]);

  useEffect(() => {
    const again = () => setSeen(readSeen());
    window.addEventListener('storage', again);
    window.addEventListener(EVENT, again);
    return () => {
      window.removeEventListener('storage', again);
      window.removeEventListener(EVENT, again);
    };
  }, []);

  return useMemo(
    () => ({ item, unseen: item !== null && !seen.includes(item.ref) }),
    [item, seen],
  );
}
