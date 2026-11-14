import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAsync } from '@/app/useAsync';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { getCount } from '@/services/api';
import { formatCount, populationLevel } from '@/services/format';
import type { Camera, CountArea, CountBar, CountResult, CountWindow, PopulationLevel } from '@/types';

/** The three ranges of the design, each tied to the window the engine knows.
 *  "Right now" shows the live count on the cards; its sparkline and chart are
 *  today by hour, the finest history the engine records. */
type Range = 'now' | 'today' | 'week';
const RANGES: Range[] = ['now', 'today', 'week'];
const RANGE_KEY = {
  now: 'v2.population.rangeNow',
  today: 'v2.population.rangeToday',
  week: 'v2.population.rangeWeek',
} as const;
const HINT_KEY = {
  now: 'v2.population.hintNow',
  today: 'v2.population.hintToday',
  week: 'v2.population.hintWeek',
} as const;
const HISTORY_WINDOW: Record<Range, CountWindow> = {
  now: 'Today by hour',
  today: 'Today by hour',
  week: 'This week by day',
};

/** Design tones: empty and quiet are grey, busy green, near amber, over red. */
const LEVEL_TONE: Record<PopulationLevel, 'mute' | 'ok' | 'am' | 'rd'> = {
  empty: 'mute',
  quiet: 'mute',
  busy: 'ok',
  near: 'am',
  over: 'rd',
};

const REFRESH_MS = 10_000;

/** One area's value in every bar of the history, oldest first. */
function seriesOf(bars: CountBar[] | undefined, area: string): { labels: string[]; values: (number | null)[] } {
  const labels: string[] = [];
  const values: (number | null)[] = [];
  for (const bar of bars ?? []) {
    labels.push(bar.label);
    // No part for this area means nothing was recorded for it, not zero people.
    values.push(bar.parts.find((p) => p.name === area)?.value ?? null);
  }
  return { labels, values };
}

/** Highest recorded value, or null when nothing was recorded. */
function highest(values: (number | null)[]): number | null {
  const real = values.filter((v): v is number => v !== null);
  return real.length ? Math.max(...real) : null;
}

/** Sparkline points in the design's 200 x 26 box. */
function sparkPoints(values: (number | null)[]): string[] {
  const max = Math.max(...values.map((v) => v ?? 0), 1);
  const runs: string[][] = [[]];
  values.forEach((v, i) => {
    if (v === null) {
      if (runs[runs.length - 1].length) runs.push([]);
      return;
    }
    runs[runs.length - 1].push(`${((i * 200) / (values.length - 1)).toFixed(1)},${(24 - (v / max) * 21).toFixed(1)}`);
  });
  // A single recorded point cannot draw a line; give it a tiny stub.
  return runs.filter((run) => run.length).map((run) => (run.length === 1 ? `${run[0]} ${run[0]}` : run.join(' ')));
}

export function Counting() {
  const t = useT();
  const { language } = useLanguage();
  const capability = useCapability('count');
  const [params] = useSearchParams();

  const asked = params.get('when');
  const [range, setRange] = useState<Range>(
    asked === 'Today by hour' ? 'today' : asked === 'This week by day' ? 'week' : 'now');
  // `?place=Cafeteria` from Ask opens that area's panel.
  const [selected, setSelected] = useState<string | null>(params.get('place'));

  const live = useAsync<CountResult | null>(
    () => getCount({ place: 'All', when: 'Right now' }, language),
    [language], null, REFRESH_MS);
  const history = useAsync<CountResult | null>(
    () => getCount({ place: 'All', when: HISTORY_WINDOW[range] }, language),
    [language, range], null, REFRESH_MS);
  const here = useAsync<CountResult | null>(
    () => (selected ? getCount({ place: selected, when: 'Right now' }, language) : Promise.resolve(null)),
    [language, selected], null, REFRESH_MS);

  const areas = live.data?.areas ?? [];
  const measured = areas.filter((a) => a.live);
  const unmeasured = areas.filter((a) => !a.live);
  const bars = history.data?.bars;
  const selectedArea = areas.find((a) => a.name === selected) ?? null;

  // The strip puts the chosen area's cameras first, like the design.
  const cameras = useMemo<Camera[]>(() => {
    const all = live.data?.cameras ?? [];
    if (!selected) return all;
    const mine = all.filter((c) => c.area === selected);
    return [...mine, ...all.filter((c) => c.area !== selected)];
  }, [live.data, selected]);

  const total = measured.reduce((sum, a) => sum + a.value, 0);

  return (
    <div className="vp">
      <div className="vp__main">
        <DataNotice capability={capability} />
        <LoadError error={live.error} onRetry={live.reload} what="v2.population.loadWhat" />

        <PageHead
          title={t('counting.title')}
          lead={t('v2.population.lead')}
          actions={
            <div className="vp__total">
              {live.data && measured.length > 0 ? (
                <>
                  <div className="vp__totaln">{formatCount(total, language)}</div>
                  <div className="vp__totall">
                    <i />
                    {t('v2.population.onSiteNow')}
                  </div>
                  {unmeasured.length > 0 && (
                    <div className="vp__totalnote">
                      {t('v2.population.notIncluded', { areas: unmeasured.map((a) => a.name).join(', ') })}
                    </div>
                  )}
                </>
              ) : (
                live.data && <div className="vp__totalnote">{t('v2.population.noTotal')}</div>
              )}
            </div>
          }
        />

        <div className="vp__range">
          <span className="vp__rangelabel">{t('v2.population.when')}</span>
          <Segmented
            value={range}
            onChange={setRange}
            label={t('v2.population.when')}
            options={RANGES.map((r) => ({ value: r, label: t(RANGE_KEY[r]) }))}
          />
          <span className="vp__hint">{t(HINT_KEY[range])}</span>
        </div>

        {live.data && (
          <LiveStrip
            cameras={cameras}
            filter="counting"
            feature={() => t('v2.population.camTag')}
          />
        )}

        {areas.length === 0 && !live.error && (
          <Empty className="vp__note">{t(live.data ? 'v2.population.noAreas' : 'v2.population.loading')}</Empty>
        )}

        <div className="vp__grid">
          {areas.map((a) => (
            <AreaCard
              key={a.name}
              area={a}
              range={range}
              bars={bars}
              on={a.name === selected}
              onPick={() => setSelected(a.name)}
            />
          ))}
        </div>

        {areas.length > 0 && <div className="vp__note">{t('v2.population.overlapNote')}</div>}
      </div>

      {selectedArea && (
        <AreaPanel
          area={selectedArea}
          range={range}
          bars={bars}
          cameras={here.data?.cameras ?? []}
          camerasLoaded={here.data !== null}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function LevelChip({ area }: { area: CountArea }) {
  const t = useT();
  if (!area.live) {
    return <span className="vp__chip vp__chip--mute">{t('v2.population.notMeasured')}</span>;
  }
  // No capacity set means no level at all (rule 5), so no chip.
  const level = populationLevel(area.value, area.capacity);
  return level ? (
    <span className={`vp__chip vp__chip--${LEVEL_TONE[level]}`}>{t(`counting.level.${level}` as const)}</span>
  ) : null;
}

function AreaCard({ area, range, bars, on, onPick }: {
  area: CountArea;
  range: Range;
  bars: CountBar[] | undefined;
  on: boolean;
  onPick: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const hasCap = area.capacity > 0;
  const level = area.live ? populationLevel(area.value, area.capacity) : null;
  const tone = level ? LEVEL_TONE[level] : 'mute';
  const { values } = seriesOf(bars, area.name);
  const peak = highest(values);

  let rangeLine = '';
  if (!area.live) rangeLine = t('v2.population.notMeasuredNote');
  else if (range === 'today' && peak !== null) rangeLine = t('v2.population.peakToday', { n: formatCount(peak, language) });
  else if (range === 'week' && peak !== null) rangeLine = t('v2.population.peakWeek', { n: formatCount(peak, language) });

  return (
    <button type="button" className={`vp__card${on ? ' vp__card--on' : ''}`} onClick={onPick}>
      <div className="vp__cardtop">
        <span className="vp__cardname">{area.name}</span>
        <LevelChip area={area} />
      </div>
      <div className="vp__cardnum">
        <span className="vp__n">{area.live ? formatCount(area.value, language) : '—'}</span>
        <span className="vp__cap">
          {hasCap
            ? t('v2.population.ofCap', { capacity: formatCount(area.capacity, language) })
            : t('v2.population.noCapacity')}
        </span>
      </div>
      {hasCap && area.live && (
        <div className="vp__bar">
          <div className={`vp__barfill vp__tone--${tone}`} style={{ width: `${Math.min(100, (area.value / area.capacity) * 100)}%` }} />
        </div>
      )}
      {area.live && peak !== null && values.length > 1 && (
        <svg aria-hidden="true" viewBox="0 0 200 26" preserveAspectRatio="none" className="vp__spark">
          {sparkPoints(values).map((pts) => (
            <polyline key={pts} points={pts} fill="none" stroke="var(--tx3)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          ))}
        </svg>
      )}
      <span className="vp__rangeline">{rangeLine}</span>
    </button>
  );
}

function AreaPanel({ area, range, bars, cameras, camerasLoaded, onClose }: {
  area: CountArea;
  range: Range;
  bars: CountBar[] | undefined;
  cameras: Camera[];
  camerasLoaded: boolean;
  onClose: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const hasCap = area.capacity > 0;
  const level = area.live ? populationLevel(area.value, area.capacity) : null;
  const tone = level ? LEVEL_TONE[level] : 'mute';
  const { labels, values } = seriesOf(bars, area.name);
  const peak = highest(values);
  const scale = Math.max(peak ?? 0, 1);
  const ticks = labels.length > 5
    ? [labels[0], labels[Math.floor(labels.length / 2)], labels[labels.length - 1]]
    : labels;

  return (
    <DetailPanel
      label={area.name}
      onClose={onClose}
      head={
        <>
          <div className="vp__dname">{area.name}</div>
          <div className="vp__dcap">
            {hasCap
              ? t('v2.population.ofCap', { capacity: formatCount(area.capacity, language) })
              : t('v2.population.noCapacity')}
          </div>
        </>
      }
    >
      <div className="vp__dnum">
        <span className="vp__dbig">{area.live ? formatCount(area.value, language) : '—'}</span>
        {hasCap && area.live && (
          <span className={`vp__dpct vp__fg--${tone}`}>{Math.round((area.value / area.capacity) * 100)}%</span>
        )}
        {!area.live && <span className="vp__dpct vp__fg--mute">{t('v2.population.notMeasured')}</span>}
      </div>

      <div className="vp__chart">
        <div className="vp__charthead">
          <span className="vp__charttitle">
            {t(range === 'week' ? 'v2.population.chartDay' : 'v2.population.chartHour')}
          </span>
          {peak !== null && (
            <span className="vp__peak">{t('v2.population.peak')} {formatCount(peak, language)}</span>
          )}
        </div>
        {peak === null ? (
          <div className="vp__charthint">{t('v2.population.noHistory')}</div>
        ) : (
          <>
            <div dir="ltr" className="vp__bars">
              {values.map((v, i) => (
                <div
                  key={`${labels[i]}-${i}`}
                  className={`vp__col${i === values.length - 1 ? ' vp__col--last' : ''}`}
                  title={`${labels[i]} · ${v === null ? t('v2.population.noData') : formatCount(v, language)}`}
                  style={{ height: v === null ? '2px' : `${(v / scale) * 100}%`, opacity: v === null ? 0.35 : undefined }}
                />
              ))}
            </div>
            <div dir="ltr" className="vp__ticks">
              {ticks.map((k, i) => <span key={`${k}-${i}`}>{k}</span>)}
            </div>
            {range === 'today' && <div className="vp__charthint">{t('v2.population.fillsIn')}</div>}
          </>
        )}
      </div>

      <div>
        <div className="vp__camshead">{t('v2.population.cams')}</div>
        <div className="vp__cams">
          {cameras.map((c) => (
            <div key={c.id} className="vp__cam">
              <span>{c.name}</span>
              <span className={`vp__camst ${c.offline ? 'vp__fg--rd' : 'vp__fg--ok'}`}>
                <i />
                {t(c.offline ? 'v2.population.camOffline' : 'v2.population.camLive')}
              </span>
            </div>
          ))}
          {camerasLoaded && cameras.length === 0 && (
            <div className="vp__charthint">{t('v2.population.noCams')}</div>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}
