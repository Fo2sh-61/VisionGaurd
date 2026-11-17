import '@/styles/population.css';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  HINT_KEY, HISTORY_WINDOW, LEVEL_TONE, RANGES, RANGE_KEY, REFRESH_MS, areaFacts, chartTicks, populationTotal,
  rangeFromParam, sparkPoints, type Range,
} from '@/app/populationView';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useCameraBoard } from '@/app/useCameraBoard';
import { usePageTitle } from '@/app/PageChrome';
import { useAsync } from '@/app/useAsync';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { LiveStrip, stripCount } from '@/components/v2/LiveStrip';
import { Segmented } from '@/components/v2/Segmented';
import { getCount } from '@/services/api';
import { formatCount, populationLevel } from '@/services/format';
import type { Camera, CountArea, CountBar, CountResult } from '@/types';

/*  Population on a phone (spec 030, slice 2): the console's page
 *  (`web/src/pages/Counting.tsx`) in one column. What is true and how it is
 *  worded comes from `app/populationView.ts`, shared with the console.
 *
 *  An area opens full screen through `?place=` pushed on open, so the shell's
 *  Back closes it. Ask links here with `?place=` and `?when=` too. */

export function Counting() {
  const t = useT();
  const { language } = useLanguage();
  const capability = useCapability('count');
  const [params, setParams] = useSearchParams();
  const board = useCameraBoard();

  // `?when=` from Ask seeds the range once; the range is not kept in the URL.
  const [range, setRange] = useState<Range>(() => rangeFromParam(params.get('when')));
  const selected = params.get('place');

  const live = useAsync<CountResult | null>(
    () => getCount({ place: 'All', when: 'Right now' }, language),
    [language], null, REFRESH_MS);
  const history = useAsync<CountResult | null>(
    () => getCount({ place: 'All', when: HISTORY_WINDOW[range] }, language),
    [language, range], null, REFRESH_MS);

  const areas = live.data?.areas ?? [];
  const { total, measured, unmeasured } = populationTotal(areas);
  const bars = history.data?.bars;
  // An unknown `?place=` opens nothing, as in the console.
  const selectedArea = areas.find((a) => a.name === selected) ?? null;

  const here = useAsync<CountResult | null>(
    () => (selectedArea ? getCount({ place: selectedArea.name, when: 'Right now' }, language) : Promise.resolve(null)),
    [language, selectedArea?.name], null, REFRESH_MS);

  usePageTitle(selectedArea?.name);

  // A newly opened area starts at the top.
  useEffect(() => {
    if (selectedArea) document.querySelector('.app__content')?.scrollTo(0, 0);
  }, [selectedArea?.name]); // eslint-disable-line react-hooks/exhaustive-deps

  const open = (name: string) => {
    const next = new URLSearchParams(params);
    next.set('place', name);
    setParams(next); // pushes, so Back closes the area
  };

  const counting = useMemo(() => board.entries.filter((e) => e.features.includes('counting')), [board.entries]);
  const up = stripCount(counting);
  const stripTitle = board.status === 'ready'
    ? t('v2.scene.stripTitle', { up: formatCount(up.up, language), total: formatCount(up.total, language) })
    : undefined;

  if (selectedArea) {
    return (
      <div className="pop">
        <DataNotice capability={capability} />
        <LoadError error={live.error} onRetry={live.reload} what="v2.population.loadWhat" />
        <AreaDetail
          area={selectedArea}
          range={range}
          bars={bars}
          cameras={here.data?.cameras ?? []}
          camerasLoaded={here.data !== null}
        />
      </div>
    );
  }

  return (
    <div className="pop">
      <DataNotice capability={capability} />
      <LoadError error={live.error} onRetry={live.reload} what="v2.population.loadWhat" />

      <div className="pop__head">
        <div>
          <h1 className="ph1">{t('counting.title')}</h1>
          <div className="plead">{t('v2.population.lead')}</div>
        </div>
        <div className="pop__total">
          {live.data && measured.length > 0 ? (
            <>
              <div className="pop__totaln">{formatCount(total, language)}</div>
              <div className="pop__totall">
                <i aria-hidden="true" />
                {t('v2.population.onSiteNow')}
              </div>
              {unmeasured.length > 0 && (
                <div className="pop__note">
                  {t('v2.population.notIncluded', { areas: unmeasured.map((a) => a.name).join(', ') })}
                </div>
              )}
            </>
          ) : (
            live.data && <div className="pop__note">{t('v2.population.noTotal')}</div>
          )}
        </div>
      </div>

      <div className="pop__range">
        <span className="pop__rangelabel">{t('v2.population.when')}</span>
        <Segmented
          value={range}
          onChange={setRange}
          label={t('v2.population.when')}
          options={RANGES.map((r) => ({ value: r, label: t(RANGE_KEY[r]) }))}
        />
        <span className="pop__note">{t(HINT_KEY[range])}</span>
      </div>

      {live.data && <LiveStrip feature="counting" title={stripTitle} />}

      {areas.length === 0 && !live.error && (
        <Empty>{t(live.data ? 'v2.population.noAreas' : 'v2.population.loading')}</Empty>
      )}

      <div className="pop__grid">
        {areas.map((a) => (
          <AreaCard key={a.name} area={a} range={range} bars={bars} onPick={() => open(a.name)} />
        ))}
      </div>

      {areas.length > 0 && <div className="pop__note">{t('v2.population.overlapNote')}</div>}
    </div>
  );
}

function LevelChip({ area }: { area: CountArea }) {
  const t = useT();
  if (!area.live) {
    return <span className="pop__chip pop__chip--mute">{t('v2.population.notMeasured')}</span>;
  }
  // No capacity set means no level at all (rule 5), so no chip.
  const level = populationLevel(area.value, area.capacity);
  return level ? (
    <span className={`pop__chip pop__chip--${LEVEL_TONE[level]}`}>{t(`counting.level.${level}` as const)}</span>
  ) : null;
}

function AreaCard({ area, range, bars, onPick }: {
  area: CountArea;
  range: Range;
  bars: CountBar[] | undefined;
  onPick: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const { hasCap, tone, barPct, values, peak, rangeLine } = areaFacts(area, range, bars, t, language);

  return (
    <button type="button" className="pop__card" onClick={onPick}>
      <div className="pop__cardtop">
        <span className="pop__cardname">{area.name}</span>
        <LevelChip area={area} />
      </div>
      <div className="pop__cardnum">
        <span className="pop__n">{area.live ? formatCount(area.value, language) : '—'}</span>
        <span className="pop__cap">
          {hasCap
            ? t('v2.population.ofCap', { capacity: formatCount(area.capacity, language) })
            : t('v2.population.noCapacity')}
        </span>
      </div>
      {barPct !== null && (
        <div className="pop__bar">
          <div className={`pop__barfill pop__tone--${tone}`} style={{ width: `${barPct}%` }} />
        </div>
      )}
      {area.live && peak !== null && values.length > 1 && (
        <svg aria-hidden="true" viewBox="0 0 200 26" preserveAspectRatio="none" className="pop__spark">
          {sparkPoints(values).map((pts) => (
            <polyline key={pts} points={pts} fill="none" stroke="var(--tx3)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          ))}
        </svg>
      )}
      {rangeLine && <span className="pop__rangeline">{rangeLine}</span>}
    </button>
  );
}

function AreaDetail({ area, range, bars, cameras, camerasLoaded }: {
  area: CountArea;
  range: Range;
  bars: CountBar[] | undefined;
  cameras: Camera[];
  camerasLoaded: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const { hasCap, tone, pct, labels, values, peak } = areaFacts(area, range, bars, t, language);
  const scale = Math.max(peak ?? 0, 1);
  const ticks = chartTicks(labels);

  return (
    <>
      <div>
        <h1 className="ph1">{area.name}</h1>
        <div className="plead">
          {hasCap
            ? t('v2.population.ofCap', { capacity: formatCount(area.capacity, language) })
            : t('v2.population.noCapacity')}
        </div>
      </div>

      <div className="pop__dnum">
        <span className="pop__dbig">{area.live ? formatCount(area.value, language) : '—'}</span>
        {pct !== null && <span className={`pop__dpct pop__fg--${tone}`}>{pct}%</span>}
        {!area.live && <span className="pop__dpct pop__fg--mute">{t('v2.population.notMeasured')}</span>}
      </div>
      {!area.live && <div className="pop__note">{t('v2.population.notMeasuredNote')}</div>}

      <div className="pop__chart">
        <div className="pop__charthead">
          <span className="pop__charttitle">
            {t(range === 'week' ? 'v2.population.chartDay' : 'v2.population.chartHour')}
          </span>
          {peak !== null && (
            <span className="pop__peak">{t('v2.population.peak')} {formatCount(peak, language)}</span>
          )}
        </div>
        {peak === null ? (
          <div className="pop__note">{t('v2.population.noHistory')}</div>
        ) : (
          <>
            <div dir="ltr" className="pop__bars">
              {values.map((v, i) => (
                <div
                  key={`${labels[i]}-${i}`}
                  className={`pop__col${i === values.length - 1 ? ' pop__col--last' : ''}`}
                  style={{ height: v === null ? '2px' : `${(v / scale) * 100}%`, opacity: v === null ? 0.35 : undefined }}
                />
              ))}
            </div>
            <div dir="ltr" className="pop__ticks">
              {ticks.map((k, i) => <span key={`${k}-${i}`}>{k}</span>)}
            </div>
            {range === 'today' && <div className="pop__note">{t('v2.population.fillsIn')}</div>}
          </>
        )}
      </div>

      <div>
        <div className="pop__camshead">{t('v2.population.cams')}</div>
        <div className="pop__cams">
          {cameras.map((c) => (
            <div key={c.id} className="pop__cam">
              <span>{c.name}</span>
              <span className={`pop__camst ${c.offline ? 'pop__fg--rd' : 'pop__fg--ok'}`}>
                <i aria-hidden="true" />
                {t(c.offline ? 'v2.population.camOffline' : 'v2.population.camLive')}
              </span>
            </div>
          ))}
          {camerasLoaded && cameras.length === 0 && <div className="pop__note">{t('v2.population.noCams')}</div>}
        </div>
      </div>
    </>
  );
}
