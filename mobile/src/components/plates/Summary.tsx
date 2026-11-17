/** The summary on a phone: five counts that are also filters, then the day's
 *  traffic (the console's `web/src/components/plates/Summary.tsx`, same props).
 *
 *  A count the engine declined to make (the reader is not running, a gate has
 *  no exit camera) is a dash, never a zero, and is not a filter: there is
 *  nothing behind a dash to show. The notes under each tile are drawn in full
 *  here, because a phone has no hover to reveal what a tile cut short. */

import { useLanguage, useT } from '@/app/LanguageContext';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import { formatCount } from '@/services/format';
import type * as W from '@/services/wire';
import type { Tone } from '@/types';
import { type Chip, type Counts, hourLabel, trafficScale } from './kit';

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

  const tiles: { key: Chip; label: string; value: number | null; note: string; tone: Tone }[] = [
    { key: 'all', label: t('v2.plates.tEntered'), value: counts.entered,
      note: byGate((g) => g.entered) || t('v2.plates.nNoGate'), tone: 'neutral' },
    { key: 'left', label: t('v2.plates.tLeft'), value: counts.left,
      note: counts.pairing ? byGate((g) => g.left) || t('v2.plates.nMatched') : t('v2.plates.nNoExitCam'),
      tone: 'neutral' },
    { key: 'inside', label: t('v2.plates.tInside'), value: counts.inside,
      note: t(counts.pairing ? 'v2.plates.nNoExit' : 'v2.plates.nNeedsExit'), tone: 'good' },
    { key: 'unknown', label: t('v2.plates.tNotReg'), value: counts.unknown,
      note: t('v2.plates.nLogged'), tone: 'warn' },
    { key: 'blacklist', label: t('v2.plates.tBlack'), value: counts.blacklist,
      note: t('v2.plates.nHome'), tone: 'bad' },
  ];

  const { ticks, px } = trafficScale(traffic);

  return (
    <div className="plp-summary">
      <StatTiles>
        {tiles.map((tile) => (
          <StatTile
            key={tile.key}
            label={tile.label}
            value={n(tile.value)}
            tone={tile.tone}
            note={tile.note}
            active={chip === tile.key && tile.key !== 'all'}
            onClick={tile.value === null ? undefined : () => onChip(tile.key)}
          />
        ))}
      </StatTiles>

      <div className="plp-traffic">
        <div className="plp-traffic__head">
          <span>{t('v2.plates.traffic')}</span>
          <span className="plp-traffic__key">
            <span><i style={{ background: 'var(--ac)' }} />{t('v2.plates.inLbl')}</span>
            <span><i style={{ background: 'var(--am)' }} />{t('v2.plates.outLbl')}</span>
          </span>
        </div>
        {traffic.length === 0 ? (
          <div className="plp-traffic__none">{t('v2.plates.trafficNoneShort')}</div>
        ) : (
          <>
            {/* Time runs left to right in both languages. */}
            <div className="plp-bars" dir="ltr">
              {traffic.map((h) => (
                <div
                  key={h.hour}
                  className="plp-bar"
                  title={t('v2.plates.tipHour', {
                    hour: hourLabel(h.hour),
                    in: formatCount(h.entered, language),
                    out: formatCount(h.left, language),
                  })}
                >
                  <div><i style={{ height: `${px(h.entered)}px`, background: 'var(--ac)' }} /></div>
                  <span />
                  <div><i style={{ height: `${px(h.left)}px`, background: 'var(--am)' }} /></div>
                </div>
              ))}
            </div>
            <div className="plp-ticks" dir="ltr">
              {ticks.map((k, i) => <span key={`${k}${i}`}>{k}</span>)}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
