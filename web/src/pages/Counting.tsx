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
import {
  HINT_KEY, HISTORY_WINDOW, LEVEL_TONE, RANGES, RANGE_KEY, REFRESH_MS, areaFacts, chartTicks, populationTotal,
  rangeFromParam, sparkPoints, type Range,
} from '@/app/populationView';
import { getCount } from '@/services/api';
import { formatCount, populationLevel } from '@/services/format';
import type { Camera, CountArea, CountBar, CountResult } from '@/types';

export function Counting() {
  const t = useT();
  const { language } = useLanguage();
  const capability = useCapability('count');
  const [params] = useSearchParams();

  const asked = params.get('when');
  const [range, setRange] = useState<Range>(rangeFromParam(asked));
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
  const { total, measured, unmeasured } = populationTotal(areas);
  const bars = history.data?.bars;
  const selectedArea = areas.find((a) => a.name === selected) ?? null;

  // The strip puts the chosen area's cameras first, like the design.
  const cameras = useMemo<Camera[]>(() => {
    const all = live.data?.cameras ?? [];
    if (!selected) return all;
    const mine = all.filter((c) => c.area === selected);
    return [...mine, ...all.filter((c) => c.area !== selected)];
  }, [live.data, selected]);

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
  const { hasCap, tone, barPct, values, peak, rangeLine } = areaFacts(area, range, bars, t, language);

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
      {barPct !== null && (
        <div className="vp__bar">
          <div className={`vp__barfill vp__tone--${tone}`} style={{ width: `${barPct}%` }} />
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
  const { hasCap, tone, pct, labels, values, peak } = areaFacts(area, range, bars, t, language);
  const scale = Math.max(peak ?? 0, 1);
  const ticks = chartTicks(labels);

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
        {pct !== null && (
          <span className={`vp__dpct vp__fg--${tone}`}>{pct}%</span>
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
