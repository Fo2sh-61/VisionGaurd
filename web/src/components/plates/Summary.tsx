/** The summary row: five counts that are also filters, and the day's traffic.
 *
 *  A count the engine declined to make (the reader is not running, a gate
 *  has no exit camera) is a dash, never a zero, and is not a filter: there is
 *  nothing behind a dash to show. */

import { useLanguage, useT } from '@/app/LanguageContext';
import { formatCount } from '@/services/format';
import type * as W from '@/services/wire';

export type Chip = 'all' | 'inside' | 'left' | 'unknown' | 'blacklist';

export interface Counts {
  entered: number | null;
  left: number | null;
  inside: number | null;
  unknown: number | null;
  blacklist: number | null;
  pairing: boolean;
}

export function Summary({ counts, gates, traffic, chip, onChip }: {
  counts: Counts;
  gates: W.GateTotals[];
  traffic: W.TrafficHour[];
  /** The pressed count, while the visits list is showing. */
  chip: Chip | null;
  onChip: (chip: Chip) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const n = (v: number | null) => (v === null ? '—' : formatCount(v, language));
  // Gate by gate, folded into the two notes: "Main 38 · Staff 9".
  const byGate = (pick: (g: W.GateTotals) => number | null) => gates
    .map((g) => {
      const v = pick(g);
      return v === null ? null : t('v2.plates.gateCount', { gate: g.name, n: formatCount(v, language) });
    })
    .filter(Boolean).join(' · ');

  const tiles: { key: Chip; label: string; value: number | null; note: string; fg: string }[] = [
    { key: 'all', label: t('v2.plates.tEntered'), value: counts.entered,
      note: byGate((g) => g.entered) || t('v2.plates.nNoGate'), fg: 'var(--tx)' },
    { key: 'left', label: t('v2.plates.tLeft'), value: counts.left,
      note: counts.pairing ? byGate((g) => g.left) || t('v2.plates.nMatched') : t('v2.plates.nNoExitCam'),
      fg: 'var(--tx)' },
    { key: 'inside', label: t('v2.plates.tInside'), value: counts.inside,
      note: t(counts.pairing ? 'v2.plates.nNoExit' : 'v2.plates.nNeedsExit'), fg: 'var(--ac)' },
    { key: 'unknown', label: t('v2.plates.tNotReg'), value: counts.unknown,
      note: t('v2.plates.nLogged'), fg: 'var(--am)' },
    { key: 'blacklist', label: t('v2.plates.tBlack'), value: counts.blacklist,
      note: t('v2.plates.nHome'), fg: 'var(--rd)' },
  ];

  const top = Math.max(1, ...traffic.map((h) => Math.max(h.entered, h.left)));
  const hourLabel = (h: number) => `${String(h).padStart(2, '0')}:00`;
  const ticks = traffic.length === 0 ? []
    : [traffic[0], traffic[Math.floor((traffic.length - 1) / 2)], traffic[traffic.length - 1]]
      .map((h) => hourLabel(h.hour));

  return (
    <div className="pl1__summary">
      {tiles.map((tile) => {
        const on = chip === tile.key && tile.key !== 'all';
        return (
          <button
            type="button"
            key={tile.key}
            className="pl1__kpi"
            aria-pressed={on}
            disabled={tile.value === null}
            style={{ borderColor: on ? tile.fg : 'transparent' }}
            onClick={() => onChip(tile.key)}
          >
            <span className="pl1__kpil">{tile.label}</span>
            <b style={{ color: tile.fg }}>{n(tile.value)}</b>
            <small title={tile.note}>{tile.note}</small>
          </button>
        );
      })}

      <div className="pl1__traffic">
        <div className="pl1__traffichead">
          <span>{t('v2.plates.traffic')}</span>
          <span>
            <span><i style={{ background: 'var(--ac)' }} />{t('v2.plates.inLbl')}</span>
            <span><i style={{ background: 'var(--am)' }} />{t('v2.plates.outLbl')}</span>
          </span>
        </div>
        {traffic.length === 0 ? (
          <div className="pl1__trafficnone">{t('v2.plates.trafficNoneShort')}</div>
        ) : (
          <>
            {/* Time runs left to right in both languages. */}
            <div className="pl1__bars" dir="ltr">
              {traffic.map((h) => (
                <div
                  key={h.hour}
                  className="pl1__bar"
                  title={t('v2.plates.tipHour', {
                    hour: hourLabel(h.hour),
                    in: formatCount(h.entered, language),
                    out: formatCount(h.left, language),
                  })}
                >
                  <div><i style={{ height: `${Math.round((h.entered / top) * 26)}px`, background: 'var(--ac)' }} /></div>
                  <span />
                  <div><i style={{ height: `${Math.round((h.left / top) * 26)}px`, background: 'var(--am)' }} /></div>
                </div>
              ))}
            </div>
            <div className="pl1__ticks" dir="ltr">
              {ticks.map((k, i) => <span key={`${k}${i}`}>{k}</span>)}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
