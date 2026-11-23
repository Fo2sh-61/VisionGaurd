/** Interactive pieces under Ask's reply (spec 031, part 2): a table that
 *  sorts and exports, choice buttons, next-question chips.
 *
 *  The model picked which pieces to show; every value in them came from the
 *  engine, filled from the real result. This file only draws them and words
 *  the values the way format.ts words them everywhere else.
 *
 *  Shared byte-for-byte with mobile/ - the class prefix (`ask` on the
 *  console, `pask` on the phone) is the only difference, and it is a prop. */

import { useEffect, useMemo, useRef, useState } from 'react';
import type { Translate } from '@/app/LanguageContext';
import { isKnownKey, type Language, type MessageKey } from '@/i18n';
import { refreshAsk } from '@/services/api';
import { formatCount, formatTime } from '@/services/format';
import type * as W from '@/services/wire';

/** A live answer (spec 031 part 2): while `active`, re-read its lookup
 *  every `every` seconds - no model, no audit row - and swap in the fresh
 *  figures, table and chart. The reply's sentence is not rewritten: it was
 *  true when written, and the console says when that was.
 *
 *  Stops when a newer answer takes over (`active` false), while the tab is
 *  hidden, and after three failures in a row; it then says the figures are
 *  from the last good read, never shows old numbers as live. */
export function useLiveAnswer(answer: W.AskAnswer | null, active: boolean) {
  const live = answer?.blocks?.find((b) => b.kind === 'live') ?? null;
  const [fresh, setFresh] = useState<W.AskRefresh | null>(null);
  const [stopped, setStopped] = useState(false);
  const fails = useRef(0);
  const writtenAt = useRef(new Date());

  useEffect(() => {
    if (!live?.query || !active) {
      if (live && fresh) setStopped(true);
      return undefined;
    }
    setStopped(false);
    fails.current = 0;
    const kinds = (answer?.blocks ?? [])
      .map((b) => b.kind).filter((k) => k === 'table' || k === 'chart');
    const body = { query: live.query, params: live.params ?? {}, kinds };
    const tick = async () => {
      if (document.hidden) return;
      try {
        setFresh(await refreshAsk(body));
        fails.current = 0;
      } catch {
        fails.current += 1;
        if (fails.current >= 3) setStopped(true);
      }
    };
    const id = window.setInterval(() => { if (fails.current < 3) void tick(); },
      Math.max(5, live.every ?? 10) * 1000);
    return () => window.clearInterval(id);
    // The answer object is stable per message; re-run only on turn-over.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, live?.query]);

  if (!answer || !live) return { answer, at: null, stopped: false, writtenAt: null };
  if (!fresh) return { answer, at: null, stopped, writtenAt: writtenAt.current };
  // Fresh table and chart in place of the old ones, in the same order.
  const pick = (kind: string) => fresh.blocks.find((b) => b.kind === kind);
  const blocks = (answer.blocks ?? []).map((b) =>
    (b.kind === 'table' || b.kind === 'chart') ? (pick(b.kind) ?? b) : b);
  return {
    answer: { ...answer, headline: fresh.headline, rows: fresh.rows, blocks },
    at: fresh.at,
    stopped,
    writtenAt: writtenAt.current,
  };
}

/** "Live · updated 14:02", or that live updates stopped; the sentence's own
 *  time beside it, so nobody reads an old sentence as new. */
export function LiveLine({ at, stopped, writtenAt, t, lang, cls }: {
  at: W.Instant | null; stopped: boolean; writtenAt: Date | null;
  t: Translate; lang: Language; cls: string;
}) {
  if (!at) return null;
  const time = formatTime(at, lang);
  const written = writtenAt
    ? formatTime({ utc: writtenAt.toISOString(), tzOffsetMinutes: at.tzOffsetMinutes }, lang)
    : '';
  return (
    <div className={`${cls}__live${stopped ? ` ${cls}__live--off` : ''}`} role="status">
      <span aria-hidden="true" className={`${cls}__livedot`} />
      <span>{stopped ? t('v2.home.askLiveStopped', { time }) : t('v2.home.askLive', { time })}</span>
      {!stopped && written && <span className={`${cls}__livenote`}>{t('v2.home.askLiveNote', { time: written })}</span>}
    </div>
  );
}

function isInstant(v: W.AskCell): v is W.Instant {
  return typeof v === 'object' && v !== null && 'utc' in v;
}

/** A cell as text: times in site time, shares as a percentage, statuses in
 *  the reader's language. */
export function cellText(column: string, v: W.AskCell, t: Translate, lang: Language): string {
  if (v === null || v === undefined || v === '') return '—';
  if (isInstant(v)) return formatTime(v, lang);
  if (typeof v === 'number') {
    return column === 'confidence'
      ? `${formatCount(Math.round(v * 100), lang)}%`
      : formatCount(v, lang);
  }
  if (column === 'status') {
    const key = `v2.home.askStatus.${v}`;
    return isKnownKey(key) ? t(key) : v;
  }
  return v;
}

function columnLabel(column: string, t: Translate): string {
  const key = `v2.home.askCol.${column}`;
  return isKnownKey(key) ? t(key as MessageKey) : column;
}

/** For sorting: times by the moment, numbers as numbers, text as text. */
function sortValue(v: W.AskCell): string | number {
  if (v === null || v === undefined) return '';
  if (isInstant(v)) return v.utc;
  return v;
}

function AskTable({ block, t, lang, cls }: {
  block: W.AskBlock; t: Translate; lang: Language; cls: string;
}) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const rows = useMemo(() => {
    if (!sort) return block.rows;
    return [...block.rows].sort((a, b) => {
      const x = sortValue(a.cells[sort.key]);
      const y = sortValue(b.cells[sort.key]);
      if (x === y) return 0;
      if (x === '') return 1;           // blanks last, whichever way
      if (y === '') return -1;
      return (typeof x === 'number' && typeof y === 'number'
        ? x - y : String(x).localeCompare(String(y), lang)) * sort.dir;
    });
  }, [block.rows, sort, lang]);

  function onSort(key: string) {
    setSort((s) => (s?.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: 1 }));
  }

  function exportCsv() {
    // What is on screen, worded as on screen, in the order on screen. The
    // byte-order mark makes Excel read Arabic as Arabic.
    const quote = (s: string) => `"${s.replace(/"/g, '""')}"`;
    const lines = [
      block.columns.map((c) => quote(columnLabel(c, t))).join(','),
      ...rows.map((r) => block.columns.map((c) => quote(cellText(c, r.cells[c] ?? null, t, lang))).join(',')),
    ];
    const blob = new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `visionguard-ask-${new Date().toISOString().slice(0, 16).replace(':', '')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className={`${cls}__table`}>
      <div className={`${cls}__tablescroll`}>
        <table>
          <thead>
            <tr>
              {block.columns.map((c) => (
                <th key={c} aria-sort={sort?.key === c ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
                  <button type="button" onClick={() => onSort(c)}
                    title={t('v2.home.askSort', { column: columnLabel(c, t) })}>
                    {columnLabel(c, t)}
                    {sort?.key === c && <span aria-hidden="true">{sort.dir === 1 ? ' ▲' : ' ▼'}</span>}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              // Two rows can be identical (one camera seen twice).
              // eslint-disable-next-line react/no-array-index-key
              <tr key={i}>
                {block.columns.map((c) => (
                  <td key={c} data-status={c === 'status' ? String(r.cells[c] ?? '') : undefined}>
                    {cellText(c, r.cells[c] ?? null, t, lang)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className={`${cls}__export`} onClick={exportCsv}>
        {t('v2.home.askExport')}
      </button>
    </div>
  );
}

/** A point's label as text: status values in the reader's language, hours
 *  and names as they are. */
function pointLabel(label: string, t: Translate): string {
  const key = `v2.home.askStatus.${label}`;
  return isKnownKey(key) ? t(key) : label;
}

/** One measure, so one colour: the accent. Bars from the baseline with
 *  rounded tops; the tallest is labelled; every bar answers hover or tap
 *  with its value; an unmeasured point is an outlined gap, never a zero. */
function AskChart({ block, t, lang, cls }: {
  block: W.AskBlock; t: Translate; lang: Language; cls: string;
}) {
  const points = block.points ?? [];
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...points.map((p) => p.value ?? 0));
  const peak = points.reduce((best, p, i) =>
    (p.value ?? -1) > (points[best]?.value ?? -1) ? i : best, 0);
  // Every label when there is room; else every n-th, so they never collide.
  const every = Math.max(1, Math.ceil(points.length / 8));
  const measureKey = `v2.home.askMeasure.${block.measure ?? ''}`;
  const measure = isKnownKey(measureKey) ? t(measureKey) : '';
  const shown = hover ?? peak;
  const p = points[shown];

  return (
    <figure className={`${cls}__chart`} aria-label={measure}>
      <figcaption className={`${cls}__chartcap`}>
        <span>{measure}</span>
        {p && (
          <span className={`${cls}__chartval`}>
            {pointLabel(p.label, t)}: <b>{p.value === null ? t('v2.home.askNotMeasured') : formatCount(p.value, lang)}</b>
          </span>
        )}
      </figcaption>
      <div className={`${cls}__bars`} onMouseLeave={() => setHover(null)}>
        {points.map((pt, i) => (
          <button
            // Two points may share a label (an hour on two days).
            // eslint-disable-next-line react/no-array-index-key
            key={i}
            type="button"
            className={`${cls}__bar`}
            aria-label={`${pointLabel(pt.label, t)}: ${pt.value === null ? t('v2.home.askNotMeasured') : formatCount(pt.value, lang)}`}
            aria-pressed={hover === i}
            onMouseEnter={() => setHover(i)}
            onFocus={() => setHover(i)}
            onClick={() => setHover(i)}
          >
            <span
              className={`${cls}__barfill${pt.value === null ? ` ${cls}__barfill--gap` : ''}${i === shown ? ` ${cls}__barfill--on` : ''}`}
              style={{ height: `${pt.value === null ? 100 : Math.max(2, (pt.value / max) * 100)}%` }}
            />
            <span className={`${cls}__barlabel`}>
              {i % every === 0 || i === peak ? pointLabel(pt.label, t) : ''}
            </span>
          </button>
        ))}
      </div>
    </figure>
  );
}

export function AskBlocks({ blocks, t, lang, cls, onAsk }: {
  blocks: W.AskBlock[];
  t: Translate;
  lang: Language;
  /** Class prefix: `ask` on the console, `pask` on the phone. */
  cls: string;
  /** Send a tapped choice as the next question. Null once a newer answer
   *  has replaced this one: old buttons stay visible but do nothing. */
  onAsk: ((text: string) => void) | null;
}) {
  if (blocks.length === 0) return null;
  return (
    <>
      {blocks.map((b, i) => {
        if (b.kind === 'table') {
          // eslint-disable-next-line react/no-array-index-key
          return <AskTable key={i} block={b} t={t} lang={lang} cls={cls} />;
        }
        if (b.kind === 'chart') {
          // eslint-disable-next-line react/no-array-index-key
          return <AskChart key={i} block={b} t={t} lang={lang} cls={cls} />;
        }
        // `live` draws nothing itself: `useLiveAnswer` reads it.
        if (b.kind === 'live') return null;
        const next = b.kind === 'suggestions';
        return (
          // eslint-disable-next-line react/no-array-index-key
          <div key={i} className={`${cls}__${next ? 'next' : 'choices'}`}>
            {next && <span className={`${cls}__nextlabel`}>{t('v2.home.askNext')}</span>}
            {b.options.map((o) => (
              <button key={o.label} type="button" className={`${cls}__${next ? 'chip' : 'choice'}`}
                disabled={!onAsk} onClick={() => onAsk?.(o.ask)}>
                {o.label}
              </button>
            ))}
          </div>
        );
      })}
    </>
  );
}
