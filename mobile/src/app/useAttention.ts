/** The "Needs your attention" feed.
 *
 *  Polls today; this is the seam where the WebSocket lands. When the engine
 *  starts pushing `LiveEvent`s, only this hook changes — Home does not.
 *
 *  Polling rather than a one-shot fetch because the whole point of the feed is
 *  that things appear without the user asking. A weapon detection sitting
 *  unseen until someone reloads the page would defeat it. */

import { useCallback, useEffect, useState } from 'react';
import { useLanguage, type Translate } from '@/app/LanguageContext';
import { pathFor } from '@/app/navigation';
import type { Language, MessageKey } from '@/i18n';
import { acknowledgeAttention, getAttention } from '@/services/api';
import { formatEventTime, formatTime, severityToTone } from '@/services/format';
import { noteText } from '@/services/notes';
import type { AttentionItem, ToolId } from '@/types';
import type { AttentionItem as WireAttentionItem } from '@/services/wire';

const POLL_MS = 15_000;

/** Which page each kind of alert opens. */
const TARGET: Record<WireAttentionItem['kind'], ToolId> = {
  weapon: 'weapons',
  intrusion: 'intrusion',
  station: 'stations',
  room: 'rooms',
  pickup: 'pickup',
  vehicles: 'vehicles',
  camera: 'cameras',
  attendance: 'attendance',
  system: 'system',
};

const ACTION: Record<WireAttentionItem['kind'], MessageKey> = {
  weapon: 'attention.action.weapon',
  intrusion: 'attention.action.intrusion',
  station: 'attention.action.station',
  room: 'attention.action.room',
  pickup: 'attention.action.pickup',
  vehicles: 'attention.action.vehicles',
  camera: 'attention.action.camera',
  attendance: 'attention.action.attendance',
  system: 'attention.action.system',
};

/** Which query parameter names the one thing on that page, and each page
 *  reads its own - a link nothing reads is decoration. The engine's
 *  `targetId` is the id that page lists the item under (held by
 *  test_alerts_feed.py). Attendance and system items name no single thing,
 *  so they open the page. */
const LINK_PARAM: Partial<Record<WireAttentionItem['kind'], string>> = {
  weapon: 'entry',
  intrusion: 'scene',
  station: 'station',
  room: 'room',
  pickup: 'pickup',
  vehicles: 'pass',
  camera: 'camera',
};

/** Where an item opens: its page, at the item itself when the engine named it.
 *  A kind whose page this app no longer has (the nursery console has no
 *  vehicles or stations page) resolves to Home, with no query on it: `pathFor`
 *  answers "/" for an id it does not list, and the phone, which still has
 *  those pages, answers with the real one. */
export function attentionLink(item: WireAttentionItem): string {
  const page = pathFor(TARGET[item.kind] ?? 'system');
  if (page === '/') return page;
  const param = LINK_PARAM[item.kind];
  return param && item.targetId
    ? `${page}?${param}=${encodeURIComponent(item.targetId)}`
    : page;
}

/** A plain function, called from a promise callback - so it takes the
 *  language as an argument. It used to call `useLanguage()` itself, which is
 *  a hook outside render; that only went unnoticed because the live feed was
 *  always empty. The console's alert bell words its list with it too. */
export function toAttentionItem(item: WireAttentionItem, t: Translate, language: Language): AttentionItem {
  // What happened: the engine's note, worded here in the reader's language,
  // or the demo store's own detail line.
  const said = noteText(t, item.note) || item.detail;
  const when = formatEventTime(item.at, language);
  const link = attentionLink(item);
  // The phone has no Pickup page: a link that lands on Home is not "See the
  // pickup", so it says where the log is instead of offering a button.
  const consoleOnly = item.kind === 'pickup' && link === '/';
  return {
    id: item.id,
    kind: t(item.severity === 'critical'
      ? 'attention.needsReview' : 'attention.forInformation'),
    icon: item.severity === 'critical' ? '!' : 'i',
    tone: severityToTone(item.severity),
    title: item.title,
    sub: said ? `${when} · ${said}` : when,
    time: formatTime(item.at, language),
    said,
    action: consoleOnly ? t('attention.action.pickupConsole') : t(ACTION[item.kind] ?? 'attention.action.open'),
    consoleOnly: consoleOnly || undefined,
    to: TARGET[item.kind] ?? 'system',
    link,
    bellOnly: item.note?.code === 'attention.room.ratio' || undefined,
  };
}

export interface Attention {
  items: AttentionItem[];
  /** Whether the list could be read. A failed poll leaves the last list up,
   *  and `items.length` alone cannot tell "none waiting" from "could not
   *  read", so a screen that shows the number (the camera wall) reads this
   *  too. */
  status: 'loading' | 'ready' | 'error';
  /** Acknowledge one item under the signed-in account - the engine takes the
   *  name from the session. True when it was acknowledged; on failure the item
   *  stays, because it has not been dealt with. */
  acknowledge: (id: string) => Promise<boolean>;
}

export function useAttention(): Attention {
  const [items, setItems] = useState<AttentionItem[]>([]);
  const [status, setStatus] = useState<Attention['status']>('loading');
  const [tick, setTick] = useState(0);
  const { language, t } = useLanguage();

  const acknowledge = useCallback(async (id: string) => {
    try {
      await acknowledgeAttention(id);
    } catch {
      setTick((n) => n + 1);
      return false;
    }
    setItems((current) => current.filter((i) => i.id !== id));
    setTick((n) => n + 1);
    return true;
  }, []);

  useEffect(() => {
    let cancelled = false;

    const load = () =>
      getAttention()
        .then((next) => {
          if (cancelled) return;
          // Acknowledged items drop off the feed but are never deleted — the
          // history endpoints still return them.
          setItems(next.filter((i) => !i.acknowledged)
            .map((i) => toAttentionItem(i, t, language)));
          setStatus('ready');
        })
        .catch(() => {
          /* leave the last known feed rather than blanking it on one bad poll,
             but say it could not be read */
          if (!cancelled) setStatus('error');
        });

    void load();
    const timer = setInterval(() => void load(), POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
    // `t` and `language` are dependencies so switching language re-renders
    // the feed with the new wording rather than leaving the last language on
    // screen until the next poll; `tick` re-reads after an acknowledgement.
  }, [t, language, tick]);

  return { items, status, acknowledge };
}
