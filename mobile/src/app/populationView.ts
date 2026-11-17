import type { Translate } from '@/app/LanguageContext';
import { formatCount, populationLevel } from '@/services/format';
import type { Language } from '@/i18n';
import type { CountArea, CountBar, CountWindow, PopulationLevel } from '@/types';

/** What Population decides and says, once, for the console and the phone.
 *
 *  The rules that keep it honest live here: no capacity means no level, no
 *  percentage and no bar (rule 5); an area nobody measures shows a dash, never
 *  a zero; a history bar with nothing recorded for an area is "no data", not
 *  zero people. Markup and styling stay in each app. */

/** The three ranges of the design, each tied to the window the engine knows.
 *  "Right now" shows the live count on the cards; its sparkline and chart are
 *  today by hour, the finest history the engine records. */
export type Range = 'now' | 'today' | 'week';
export const RANGES: Range[] = ['now', 'today', 'week'];
export const RANGE_KEY = {
  now: 'v2.population.rangeNow',
  today: 'v2.population.rangeToday',
  week: 'v2.population.rangeWeek',
} as const;
export const HINT_KEY = {
  now: 'v2.population.hintNow',
  today: 'v2.population.hintToday',
  week: 'v2.population.hintWeek',
} as const;
export const HISTORY_WINDOW: Record<Range, CountWindow> = {
  now: 'Today by hour',
  today: 'Today by hour',
  week: 'This week by day',
};

/** Design tones: empty and quiet are grey, busy green, near amber, over red. */
export type LevelTone = 'mute' | 'ok' | 'am' | 'rd';
export const LEVEL_TONE: Record<PopulationLevel, LevelTone> = {
  empty: 'mute',
  quiet: 'mute',
  busy: 'ok',
  near: 'am',
  over: 'rd',
};

export const REFRESH_MS = 10_000;

/** `?when=` from Ask is an English window name; anything else is "right now". */
export function rangeFromParam(asked: string | null): Range {
  return asked === 'Today by hour' ? 'today' : asked === 'This week by day' ? 'week' : 'now';
}

/** One area's value in every bar of the history, oldest first. */
export function seriesOf(bars: CountBar[] | undefined, area: string): { labels: string[]; values: (number | null)[] } {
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
export function highest(values: (number | null)[]): number | null {
  const real = values.filter((v): v is number => v !== null);
  return real.length ? Math.max(...real) : null;
}

/** Sparkline points in the design's 200 x 26 box. */
export function sparkPoints(values: (number | null)[]): string[] {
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

/** The site total: the sum of the areas a camera measures. Unmeasured areas
 *  are listed, never added in as zero. */
export function populationTotal(areas: CountArea[]): { total: number; measured: CountArea[]; unmeasured: CountArea[] } {
  const measured = areas.filter((a) => a.live);
  const unmeasured = areas.filter((a) => !a.live);
  return { total: measured.reduce((sum, a) => sum + a.value, 0), measured, unmeasured };
}

/** The labels under a chart: all of them when few, else first, middle, last. */
export function chartTicks(labels: string[]): string[] {
  return labels.length > 5
    ? [labels[0], labels[Math.floor(labels.length / 2)], labels[labels.length - 1]]
    : labels;
}

/** Everything one area says about itself, decided in one place. */
export interface AreaFacts {
  hasCap: boolean;
  /** null when not measured or no capacity is set. */
  level: PopulationLevel | null;
  tone: LevelTone;
  /** Rounded share of capacity; null without a capacity or a measurement. */
  pct: number | null;
  /** The bar's width, 0..100; null when there is no bar to draw. */
  barPct: number | null;
  labels: string[];
  values: (number | null)[];
  peak: number | null;
  rangeLine: string;
}

export function areaFacts(area: CountArea, range: Range, bars: CountBar[] | undefined, t: Translate, lang: Language): AreaFacts {
  const hasCap = area.capacity > 0;
  const level = area.live ? populationLevel(area.value, area.capacity) : null;
  const { labels, values } = seriesOf(bars, area.name);
  const peak = highest(values);

  let rangeLine = '';
  if (!area.live) rangeLine = t('v2.population.notMeasuredNote');
  else if (range === 'today' && peak !== null) rangeLine = t('v2.population.peakToday', { n: formatCount(peak, lang) });
  else if (range === 'week' && peak !== null) rangeLine = t('v2.population.peakWeek', { n: formatCount(peak, lang) });

  const share = hasCap && area.live ? area.value / area.capacity : null;
  return {
    hasCap,
    level,
    tone: level ? LEVEL_TONE[level] : 'mute',
    pct: share === null ? null : Math.round(share * 100),
    barPct: share === null ? null : Math.min(100, share * 100),
    labels,
    values,
    peak,
    rangeLine,
  };
}
