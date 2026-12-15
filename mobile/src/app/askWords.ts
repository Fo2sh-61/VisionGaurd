/** What Ask says, in words (spec 029; shared with the phone by spec 030).
 *
 *  The console docks Ask beside Home and the phone opens it full screen, but
 *  the two must word every answer the same way, offer the same starters and
 *  count the same allowance. Everything that decides those lives here, and
 *  both apps hold this file byte-for-byte (`tools/check_parity.py`). The
 *  panels only draw.
 *
 *  **Every sentence is built here from what the engine sent**: the query it
 *  ran, its parameters, its figures and its rows. The engine writes no prose
 *  and neither does the model that read the question. */

import { useEffect, useRef, useState } from 'react';
import type { Translate } from '@/app/LanguageContext';
import type { ChatMessage } from '@/app/askChat';
import { NAV } from '@/app/navigation';
import { isKnownKey, type Language, type MessageKey } from '@/i18n';
import { getAskClip, startAskClip } from '@/services/api';
import { SUGGESTED_QUESTIONS } from '@/services/content';
import { formatCount, formatMetric, formatShortDate, formatTime } from '@/services/format';
import { ApiError } from '@/services/http';
import { noteSentence } from '@/services/notes';
import type { AttentionItem, ToolId } from '@/types';
import type * as W from '@/services/wire';

/** How many evidence rows an answer draws. The rest are on the page. */
export const ROWS_SHOWN = 6;

/** Starter questions about car plates: not offered when the plan does not run
 *  that feature, because the engine could only refuse them. */
export const PLATE_STARTERS: MessageKey[] = ['ask.q.carsInside', 'ask.q.carsToday'];

/** The meter turns amber when less than this share of the day is left. */
export const LOW_SHARE = 0.15;

/** A brief row asks this when clicked. Kinds no question covers open the
 *  item's own page instead — an answer to a different question is not one. */
export const BRIEF_QUESTION: Partial<Record<ToolId, MessageKey>> = {
  attendance: 'ask.q.absent',
  intrusion: 'ask.q.danger',
  cameras: 'v2.home.askQCameras',
  // Not vehicles or system: a blacklisted car, an expired permit and a full
  // disk each need their own answer, and "how many cars came in" is not it.
  // Those rows open the item itself.
};

export function briefKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.askBrief';
  if (hour < 18) return 'v2.home.askBriefAfternoon';
  return 'v2.home.askBriefEvening';
}

/** The name of the page a deep link opens, or null for one the menu lacks. */
export function pageName(to: string, t: Translate): string | null {
  const path = to.split(/[?#]/)[0];
  const entry = NAV.find((n) => path === n.path || path.startsWith(`${n.path}/`));
  return entry ? t(`nav.${entry.id}.label` as MessageKey) : null;
}

/** Seconds of video either side of a row's moment: 10 s in all. */
export const CLIP_HALF_SECONDS = 5;

/** How often a clip being fetched is asked about. */
export const CLIP_POLL_MS = 1000;

export interface Worded {
  text: string;
  stats: { n: string; l: string; tone: string }[];
  /** `clip` when the row has a camera and a moment: its 10-second video. */
  rows: { k: string; v: string; clip: { cameraId: string; at: W.Instant } | null }[];
  /** The asked time range as long clips, offered — never fetched unasked. */
  spans: W.AskSpan[];
  /** The model's closing question, shown last; `yes` offers the chip. */
  say: string | null;
  yes: boolean;
  more: number;
  plate: string | null;
  note: string | null;
  open: string | null;
  /** Interactive pieces under the reply (spec 031 part 2). */
  blocks: W.AskBlock[];
}

export const TONE: Record<string, string> = {
  info: 'var(--tx)', warn: 'var(--am)', critical: 'var(--rd)',
};

export function wordAnswer(a: W.AskAnswer, t: Translate, lang: Language): Worded {
  const out: Worded = {
    text: '', stats: [], rows: [], spans: a.spans ?? [], say: a.say ?? null,
    // "Yes" answers a closing question. A clarifying one needs a reply.
    yes: Boolean(a.say) && a.outcome !== 'needs_detail',
    more: 0, plate: null, note: null, open: a.deepLink, blocks: [],
  };

  // The model's own reply (spec 031), already checked by the engine against
  // the real result. It replaces the fixed sentence; for an answer, the
  // stats, rows, clips and the page button stay under it as the evidence.
  // Its closing question gets the "Yes" chip, except a clarifying one.
  if (a.reply) {
    const evidence = a.outcome === 'answered'
      ? wordAnswer({ ...a, reply: null, say: null }, t, lang)
      : out;
    const blocks = a.blocks ?? [];
    // A table or a chart IS the list: the short row list would say it twice.
    const table = blocks.some((b) => b.kind === 'table' || b.kind === 'chart');
    const choices = blocks.some((b) => b.kind === 'choices');
    return {
      ...evidence,
      text: a.reply,
      say: null,
      // The table IS the list: the short row list would say it twice.
      rows: table ? [] : evidence.rows,
      more: table ? 0 : evidence.more,
      blocks,
      // Choice buttons answer the closing question; "Yes" would be a fifth.
      yes: !choices && a.outcome !== 'needs_detail' && /[?؟]\s*$/.test(a.reply),
    };
  }

  // A clarifying question IS the answer ("cars, or people?"), so it is not
  // said twice.
  if (a.outcome === 'needs_detail' && a.say) {
    out.text = a.say;
    out.say = null;
    return out;
  }

  // Small talk ("hello", "thanks"): the model's own reply is the answer.
  // Nothing was looked up, so there is no "Yes" to a closing question.
  if (a.outcome === 'chat' && a.say) {
    out.text = a.say;
    out.say = null;
    out.yes = false;
    return out;
  }

  // Not about the site (weather, maths): the engine sends no reason, only the
  // model's one friendly line declining it — which usually offers something
  // the site can answer, so "Yes" stays.
  if (a.outcome === 'unsupported' && !a.note && a.say) {
    out.text = a.say;
    out.say = null;
    return out;
  }

  if (a.outcome !== 'answered') {
    // The engine's own reason is the whole answer. The allowance is a
    // figure, so it gets its digits grouped like every other figure.
    if (a.note?.code === 'ask.quota_spent') {
      out.text = t('note.ask.quota_spent', {
        allowance: formatCount(Number(a.note.args.allowance ?? 0), lang),
      });
    } else {
      out.text = noteSentence(t, a.note) ?? t('ask.noMatch');
    }
    return out;
  }

  const query = a.understood?.query ?? '';
  const p = a.understood?.params ?? {};
  const n = a.rows.length;
  const args = {
    n: formatCount(n, lang),
    date: p.date ? formatShortDate(p.date, lang) : '',
    subject: p.subject ?? '',
    person: p.person ?? '',
    group: p.group ?? '',
    place: p.place ?? '',
  };
  const zeroKey = `v2.home.a.${query}0`;
  const key = n === 0 && isKnownKey(zeroKey) ? zeroKey : `v2.home.a.${query}`;
  out.text = t((isKnownKey(key) ? key : 'v2.home.a.other') as MessageKey, args);

  out.stats = a.headline.map((m) => {
    const s = formatMetric(m, lang);
    return { n: s.value, l: s.label, tone: TONE[m.severity ?? 'info'] ?? 'var(--tx)' };
  });
  out.rows = a.rows.slice(0, ROWS_SHOWN).map((r) => ({
    k: r.label,
    v: [
      r.at ? formatTime(r.at, lang) : '',
      // "3" is a gate number, not a camera anybody could find by name.
      r.camera && r.camera !== r.label && !/^\d+$/.test(r.camera) ? r.camera : '',
      r.confidence !== null && r.confidence !== undefined
        ? `${formatCount(Math.round(r.confidence * 100), lang)}%` : '',
    ].filter(Boolean).join(' · ') || '—',
    clip: r.cameraId && r.at ? { cameraId: r.cameraId, at: r.at } : null,
  }));
  out.more = Math.max(0, n - ROWS_SHOWN);
  if ((query === 'vehicle_passes' || query === 'vehicle_registered') && p.plate && n > 0) {
    out.plate = a.rows[0].label;
  }
  // Words that left the site, said under the answer rather than instead of it.
  out.note = noteSentence(t, a.note);
  return out;
}

/** The plan and the Free meter, from `/ask/usage`. A null plan means it could
 *  not be read: then no plan and no meter are drawn, never a guess. */
export function askMeter(usage: W.AskUsage | null) {
  const limited = usage?.plan === 'limited' && usage.allowance !== null;
  const allowance = limited ? usage.allowance ?? 0 : 0;
  const left = limited ? Math.max(0, allowance - usage.used) : 0;
  return {
    limited,
    allowance,
    left,
    spent: limited && left <= 0,
    /** 0..1 of today's allowance still left. */
    share: limited && allowance > 0 ? left / allowance : 0,
    low: limited && allowance > 0 && left / allowance < LOW_SHARE,
    countedInMemory: limited && Boolean(usage.countedInMemory),
    plan: usage === null ? null : limited ? 'limited' as const : 'unlimited' as const,
  };
}

/** The small line under the input: what the plan allows. */
export function askFootNote(plan: 'limited' | 'unlimited' | null, allowance: number, t: Translate, lang: Language): string {
  return plan === 'limited'
    ? t('v2.home.askNoteL', { m: formatCount(allowance, lang) })
    : plan === 'unlimited' ? t('v2.home.askNoteU') : t('v2.home.askNoteBare');
}

/** The starter questions the brief did not already ask. An IT account never
 *  sees attendance ones (the engine would only refuse them), and plate ones
 *  go when the plan does not run car plates. */
export function askStarters(shownBrief: AttentionItem[], isAdmin: boolean, runsVehicles: boolean): MessageKey[] {
  const briefQuestions = shownBrief
    .map((b) => BRIEF_QUESTION[b.to])
    .filter((q): q is MessageKey => Boolean(q));
  return SUGGESTED_QUESTIONS
    .filter((q) => isAdmin || (q !== 'ask.q.absent' && q !== 'ask.q.late'))
    .filter((q) => runsVehicles || !PLATE_STARTERS.includes(q))
    .filter((q) => !briefQuestions.includes(q))
    .slice(0, 3);
}

/** A bot message, worded. Null for one of the person's own. */
export function wordMessage(message: ChatMessage, t: Translate, language: Language, allowance: number): Worded | null {
  if (message.who === 'me') return null;
  if (message.kind === 'answer') return wordAnswer(message.answer, t, language);
  if (message.kind === 'upsell') {
    return {
      text: t('v2.home.askUpsell'),
      stats: [],
      rows: [
        { k: t('v2.home.askUpNow'), v: t('v2.home.askUpNowV', { m: formatCount(allowance, language) }), clip: null },
        { k: t('v2.home.askUpWith'), v: t('v2.home.askUpWithV'), clip: null },
      ],
      spans: [], say: null, yes: false, more: 0, plate: null, note: null, open: null, blocks: [],
    };
  }
  if (message.kind === 'slow') {
    return {
      text: t('v2.home.askSlow'), stats: [], rows: [], spans: [], say: null,
      yes: false, more: 0, plate: null, note: null, open: null, blocks: [],
    };
  }
  if (message.kind === 'refused') {
    return {
      text: message.detail
        ? t('v2.home.askRefusedWhy', { why: message.detail })
        : t('v2.home.askRefused', { status: String(message.status) }),
      stats: [], rows: [], spans: [], say: null,
      yes: false, more: 0, plate: null, note: null, open: null, blocks: [],
    };
  }
  return {
    text: t('ask.engineUnreachable'), stats: [], rows: [], spans: [], say: null,
    yes: false, more: 0, plate: null, note: null, open: null, blocks: [],
  };
}

/** The start and end of the 10 seconds around one row's moment. */
export function clipWindow(at: W.Instant): { start: string; end: string } {
  const moment = Date.parse(at.utc);
  return {
    start: new Date(moment - CLIP_HALF_SECONDS * 1000).toISOString(),
    end: new Date(moment + CLIP_HALF_SECONDS * 1000).toISOString(),
  };
}

/** A recording being fetched, and what can be played of it so far. */
export type ClipState =
  | { at: 'idle' }
  | { at: 'fetching'; job: W.LegJob | null }
  | { at: 'failed'; reason: string };

function reasonOf(error: unknown): string {
  if (error instanceof ApiError) return error.detail ?? error.message;
  return error instanceof Error ? error.message : String(error);
}

/** Ask the recorder for a span, and keep asking how it is going until it is
 *  done. Stops polling when the message leaves the screen. */
export function useClip() {
  const [clip, setClip] = useState<ClipState>({ at: 'idle' });
  const alive = useRef(true);
  // Set on mount as well as cleared on unmount: React's development mode
  // mounts twice, and a ref only cleared left polling stopped after its
  // first answer — the row said "Fetching…" for ever.
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  async function fetchSpan(cameraId: string, start: string, end: string) {
    setClip({ at: 'fetching', job: null });
    try {
      let job = await startAskClip({ cameraId, start, end });
      while (alive.current) {
        setClip({ at: 'fetching', job });
        if (job.job.state === 'done' || job.job.state === 'failed') break;
        await new Promise((r) => { setTimeout(r, CLIP_POLL_MS); });
        job = await getAskClip(job.job.id);
      }
      if (alive.current && job.job.state === 'failed' && job.chunkUrls.length === 0) {
        setClip({ at: 'failed', reason: job.gapReason ?? job.job.error ?? '' });
      }
    } catch (error) {
      if (alive.current) setClip({ at: 'failed', reason: reasonOf(error) });
    }
  }
  return { clip, fetchSpan };
}
