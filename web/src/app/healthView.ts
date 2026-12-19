import type { Translate } from '@/app/LanguageContext';
import type { Language } from '@/i18n';
import { ageText } from '@/components/cameras/board';
import { capacityShare, capacityTone } from '@/services/format';
import type { Licence } from '@/services/wire';
import type { SystemHealth, Tone } from '@/types';

/** What the System health page decides, in one place for the console and the
 *  phone: the sentence that sums the machine up, how long a camera has been
 *  dark, what a stage's badge says, which cameras the licence leaves
 *  unanalysed, and how a reading is drawn as a bar. No markup here. */

/** The one-line summary, built from the engine's counts in the reader's
 *  language. It used to arrive as English text from api.ts. */
export function healthSummary(t: Translate, health: SystemHealth): string {
  const notAnalysed = health.camerasTotal - health.camerasOnline;
  const troubled = health.pipeline.filter((p) => p.tone !== 'good');
  const parts = [
    ...(notAnalysed > 0
      ? [t(notAnalysed === 1 ? 'v2.health.notAnalysedOne' : 'v2.health.notAnalysed',
           { count: notAnalysed })]
      : []),
    ...troubled.map((p) => `${p.name}: ${p.detail.toLowerCase()}`),
  ];
  return parts.length ? `${parts.join('; ')}.` : t('v2.health.allWell');
}

/** The summary plus, when some cameras are switched off, how many. */
export function healthSub(t: Translate, health: SystemHealth): string {
  const summary = healthSummary(t, health);
  return health.camerasDisabled > 0
    ? `${summary} ${t('health.camerasDisabled', { count: health.camerasDisabled })}`
    : summary;
}

/** The cameras that need attention: down, and not switched off on purpose.
 *  Off is not down (types.ts `switchedOff`), and the summary above already
 *  says those are "not counted as offline" - listing them here as Offline
 *  contradicted it. */
export function downCameras(health: SystemHealth): SystemHealth['cameras'] {
  return health.cameras.filter((c) => c.offline && !c.switchedOff);
}

/** How long ago the last good picture arrived. A camera that has never sent
 *  one says so, rather than showing nothing. */
export function cameraSince(t: Translate, utc: string | undefined, language: Language): string {
  if (!utc) return t('v2.cameras.neverPicture');
  const seconds = (Date.now() - new Date(utc).getTime()) / 1000;
  return t('v2.cameras.lastPicture', {
    age: ageText(t, Number.isFinite(seconds) ? seconds : 0, language),
  });
}

/** The badge words for a stage. The engine rates every stage; hardcoding the
 *  tone drew "Needs attention" inside a healthy green badge. */
export function stageLabel(t: Translate, tone: Tone): string {
  return tone === 'good' ? t('v2.health.running') : t('health.needsAttention');
}

/** The licence notice for cameras beyond the places: named from the engine's
 *  own wall when it has them, counted otherwise. Null when none are over. */
export function overLimitText(
  t: Translate,
  language: Language,
  licence: Licence | null | undefined,
  names: string[],
): string | null {
  if (!licence || licence.placesOver <= 0) return null;
  return names.length > 0
    ? t('v2.licence.healthOver', { names: names.join(language === 'ar' ? '، ' : ', ') })
    : t('v2.licence.healthOverNoNames', {
      n: licence.placesOver, used: licence.placesInUse, allowed: licence.placesAllowed ?? 0,
    });
}

/** One reading as a bar. `percent` is the driver's or the OS's own figure for
 *  the whole device; absent means "could not be asked", which is not an empty
 *  bar. The bar stops at its own end; the number does not. The colours are the
 *  page's status colours, so a full bar reads like a red badge elsewhere. */
export function capacityBarView(percent: number | undefined): {
  known: boolean; share: number; colour: string;
} {
  if (percent == null) return { known: false, share: 0, colour: 'var(--ac)' };
  const tone = capacityTone(percent, 100);
  return {
    known: true,
    share: capacityShare(percent, 100),
    colour: tone === 'bad' ? 'var(--rd)' : tone === 'warn' ? 'var(--am)' : 'var(--ac)',
  };
}

/* ---------- the page as a person reads it (design, 23 Nov 2026) ----------
 *
 * Is everything running, and if not, what to do. Status only: how things are
 * set up lives in Settings, and each problem carries one plain action that
 * goes there. Every figure is the engine's; nothing here is invented. */

export type BoardTone = 'good' | 'warn' | 'bad' | 'neutral';

export interface BoardTile {
  key: 'cameras' | 'sources' | 'ai' | 'load';
  label: string;
  value: string;
  sub: string;
  tone: BoardTone;
  /** Where the tile goes when pressed. */
  to: string;
}

export type BoardAction = { label: string; to: string } | { label: string; toggle: 'down' };

export interface BoardIssue {
  key: string;
  tone: 'bad' | 'warn';
  title: string;
  sub: string;
  /** One action: a page to open, or (for dark cameras) show them in place. */
  action?: BoardAction;
}

export interface BoardStage {
  name: string;
  sub: string;
  tone: BoardTone;
  status: string;
}

/** The engine's own opening words for a feature that is not built or not
 *  started. Such a row is neutral and says "Not running yet": it is not a
 *  fault to fix, and never "Keeping up". */
export const NOT_RUNNING_PREFIX = 'Not running yet';
const notRunning = (p: SystemHealth['pipeline'][number]) =>
  p.detail.startsWith(NOT_RUNNING_PREFIX);

/** The face engine row (`key: 'faceEngine'`), in the reader's language. The
 *  engine sends English: "GPU (TensorRT FP16)", or "Processor." with the
 *  reason after it when the card was wanted and not used. The reason is the
 *  engine's own sentence and stays as it came. */
function stageWords(t: Translate, p: SystemHealth['pipeline'][number]) {
  if (p.key !== 'faceEngine') return { name: p.name, detail: p.detail };
  const gpu = /^GPU \(TensorRT (\w+)\)/.exec(p.detail);
  if (gpu) return { name: t('v2.health.faceEngine'), detail: t('v2.health.faceGpu', { precision: gpu[1] }) };
  const reason = p.detail.replace(/^Processor\.\s*/, '');
  return {
    name: t('v2.health.faceEngine'),
    detail: reason ? `${t('v2.health.faceCpu')} ${reason}` : t('v2.health.faceCpu'),
  };
}

export interface BoardBar {
  label: string;
  /** Absent when the reading could not be taken: not an empty bar. */
  percent?: number;
  share: number;
  colour: string;
  sub: string;
}

export interface HealthBoard {
  verdict: { tone: BoardTone; title: string; sub: string };
  tiles: BoardTile[];
  issues: BoardIssue[];
  stages: BoardStage[];
  load: { tone: BoardTone; label: string; bars: BoardBar[] };
  /** The cameras behind "show no picture", for the tiles under it. */
  down: SystemHealth['cameras'];
}

/** The cameras and recorders as the health page needs them: from the
 *  Settings list when this account may read it (it carries the wrong-password
 *  state), else the health payload's own connected / not connected. */
export interface BoardSource {
  id: string;
  name: string;
  status: 'ok' | 'down' | 'auth';
  enabled: boolean;
}

const loadTone = (p: number): BoardTone => (p >= 90 ? 'bad' : p >= 75 ? 'warn' : 'good');

function loadWords(t: Translate, tone: BoardTone): string {
  if (tone === 'bad') return t('v2.health.loadFull');
  if (tone === 'warn') return t('v2.health.loadBusy');
  if (tone === 'good') return t('v2.health.loadRoom');
  return t('v2.health.loadUnread');
}

export type SettingsTab = 'general' | 'cameras' | 'ai' | 'alerts' | 'look';

/** Settings deep links. `source` opens that camera's edit panel. */
export const settingsLink = (tab: SettingsTab, source?: string) =>
  `/settings?tab=${tab}${source ? `&source=${encodeURIComponent(source)}` : ''}`;

const num = (language: Language, v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');

export function healthBoard(
  t: Translate,
  language: Language,
  health: SystemHealth,
  listed: BoardSource[] | null,
): HealthBoard {
  const n = (v: number) => num(language, v);
  const sources: BoardSource[] = (listed ?? health.recorders.map((r) => ({
    id: r.id, name: r.name, status: r.online ? 'ok' as const : 'down' as const, enabled: true,
  }))).filter((s) => s.enabled);
  const auth = sources.filter((s) => s.status === 'auth');
  // A camera that refused its password is listed once, as that - not again
  // as one more camera with no picture.
  const authIds = new Set(auth.map((s) => s.id));
  const down = downCameras(health).filter((c) => !authIds.has(c.id) && c.offlineReason !== 'auth');
  const issues: BoardIssue[] = [];

  // Wrong passwords first: the one fault a person can fix from here.
  if (auth.length === 1) {
    issues.push({
      key: `auth-${auth[0].id}`, tone: 'warn',
      title: t('v2.health.issueAuth', { name: auth[0].name }),
      sub: t('v2.health.issueAuthSub'),
      action: { label: t('v2.health.fixPassword'), to: settingsLink('cameras', auth[0].id) },
    });
  } else if (auth.length > 1) {
    issues.push({
      key: 'auth', tone: 'warn',
      title: t('v2.health.issueAuthMany', { n: n(auth.length) }),
      sub: auth.map((s) => s.name).join(language === 'ar' ? '، ' : ', '),
      action: { label: t('v2.health.fixPassword'), to: settingsLink('cameras', auth[0].id) },
    });
  }
  if (down.length > 0) {
    issues.push({
      key: 'down', tone: 'bad',
      title: down.length === 1
        ? t('v2.health.issueDownOne', { name: down[0].name })
        : t('v2.health.issueDown', { n: n(down.length) }),
      sub: t('v2.health.issueDownSub'),
      action: { label: t('v2.health.seeThem'), toggle: 'down' },
    });
  }
  for (const stage of health.pipeline) {
    if (stage.tone === 'good' || notRunning(stage)) continue;
    // Camera intake is unwell exactly when cameras are; the lines above
    // already say which and what to do, so it is not a third line.
    if (stage.key === 'ingest' && (auth.length > 0 || down.length > 0)) continue;
    const behind = (stage.workers ?? []).some((w) => w.behind);
    const words = stageWords(t, stage);
    issues.push({
      key: `stage-${stage.name}`, tone: stage.tone === 'bad' ? 'bad' : 'warn',
      title: behind ? t('v2.health.issueBehind', { name: words.name }) : words.name,
      sub: behind ? t('v2.health.issueBehindSub') : words.detail,
      action: behind ? { label: t('v2.health.lowerRate'), to: settingsLink('ai') } : undefined,
    });
  }

  const worst: BoardTone = issues.some((i) => i.tone === 'bad') ? 'bad' : issues.length ? 'warn' : 'good';
  const verdict = {
    tone: worst,
    title: issues.length === 0
      ? t('v2.health.verdictGood')
      : issues.length === 1
        ? t('v2.health.verdictOne')
        : t('v2.health.verdictMany', { n: n(issues.length) }),
    sub: issues.length === 0 ? t('v2.health.verdictGoodSub') : t('v2.health.verdictIssueSub'),
  };

  // The load: three whole-device readings, each a reading or "could not be read".
  const memPct = health.gpuMemoryUsedMb != null && health.gpuMemoryTotalMb
    ? (health.gpuMemoryUsedMb / health.gpuMemoryTotalMb) * 100 : undefined;
  const gb = (mb: number) => (mb / 1024).toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB',
    { maximumFractionDigits: 1 });
  const bar = (label: string, percent: number | undefined, sub: string): BoardBar => {
    const view = capacityBarView(percent);
    return {
      label, percent: percent == null ? undefined : Math.round(percent),
      share: view.share, colour: view.colour, sub,
    };
  };
  const bars = [
    bar(t('v2.health.barGpu'), health.gpuPercent, t('v2.health.barGpuSub')),
    bar(t('v2.health.barGpuMemory'), memPct,
      memPct == null ? t('v2.health.barGpuMemorySub')
        : t('v2.health.barOf', { used: gb(health.gpuMemoryUsedMb ?? 0), total: gb(health.gpuMemoryTotalMb ?? 0) })),
    bar(t('v2.health.barCpu'), health.cpuMachinePercent,
      health.capacity ? t('v2.health.barCores', { n: n(health.capacity.cores) }) : t('v2.health.barCpuSub')),
  ];
  const read = bars.filter((b) => b.percent != null).map((b) => b.percent as number);
  const peak = read.length ? Math.max(...read) : undefined;
  const lt: BoardTone = peak == null ? 'neutral' : loadTone(peak);

  const stages: BoardStage[] = health.pipeline.map((p) => (p.key === 'pickupAgeEngine'
    || (p.key === 'roomAgeEngine' && p.tone === 'good' && p.detail.startsWith('Off'))
    // An adult-or-child engine that is off on purpose (no model, or still
    // starting) says "Off" in its own words: neutral, never a fault. The
    // rooms one running reads as running; one that failed to start is a fault.
    ? { name: p.name, sub: p.detail, tone: 'neutral' as const, status: t('v2.health.off') }
    : notRunning(p)
    ? {
      name: p.name, sub: p.detail.slice(NOT_RUNNING_PREFIX.length).replace(/^[.\s]+/, ''),
      tone: 'neutral' as const, status: t('v2.health.notRunningYet'),
    }
    : { name: stageWords(t, p).name, sub: stageWords(t, p).detail, tone: p.tone,
        status: stageLabel(t, p.tone) }));
  // Rows that are not built yet are listed, but they are not "running" and
  // not "needing attention", so the AI tile does not count them either way.
  const counted = stages.filter((s) => s.tone !== 'neutral');
  const stagesOk = counted.filter((s) => s.tone === 'good').length;
  const okSources = sources.filter((s) => s.status === 'ok').length;
  const sourcesDown = sources.filter((s) => s.status === 'down').length;
  // The tile counts every camera with no picture, wrong password included.
  const dark = downCameras(health).length;
  const cameraTone: BoardTone = health.camerasTotal === 0 ? 'neutral'
    : dark === 0 ? 'good' : dark >= health.camerasTotal ? 'bad' : 'warn';

  const tiles: BoardTile[] = [
    {
      key: 'cameras', label: t('v2.health.tileCameras'), to: '/cameras',
      value: `${n(health.camerasOnline)} / ${n(health.camerasTotal)}`,
      sub: dark ? t('v2.health.nOffline', { n: n(dark) }) : t('v2.health.allAnsweringShort'),
      tone: cameraTone,
    },
    {
      key: 'sources', label: t('v2.health.tileSources'), to: settingsLink('cameras'),
      value: `${n(okSources)} / ${n(sources.length)}`,
      sub: [
        sourcesDown ? t('v2.health.nOffline', { n: n(sourcesDown) }) : '',
        auth.length ? t('v2.health.nWrongPassword', { n: n(auth.length) }) : '',
      ].filter(Boolean).join(' · ') || (sources.length ? t('v2.health.allConnected') : t('v2.health.noneAdded')),
      tone: sources.length === 0 ? 'neutral' : sourcesDown ? 'bad' : auth.length ? 'warn' : 'good',
    },
    {
      key: 'ai', label: t('v2.health.tileAi'), to: settingsLink('ai'),
      value: `${n(stagesOk)} / ${n(counted.length)}`,
      sub: stagesOk < counted.length
        ? t('v2.health.nNeedAttention', { n: n(counted.length - stagesOk) })
        : t('v2.health.allRunning'),
      tone: counted.length === 0 ? 'neutral' : counted.some((s) => s.tone === 'bad') ? 'bad'
        : stagesOk < counted.length ? 'warn' : 'good',
    },
    {
      key: 'load', label: t('v2.health.tileLoad'), to: '#load',
      value: peak == null ? '—' : `${n(Math.round(peak))}%`,
      sub: loadWords(t, lt), tone: lt,
    },
  ];

  return { verdict, tiles, issues, stages, down, load: { tone: lt, label: loadWords(t, lt), bars } };
}

/** "Running for 12 days", from the engine's own uptime. Empty when unknown. */
export function uptimeText(t: Translate, language: Language, seconds: number | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return '';
  const n = (v: number) => num(language, v);
  const days = Math.floor(seconds / 86_400);
  if (days >= 1) return days === 1 ? t('v2.health.upDay') : t('v2.health.upDays', { n: n(days) });
  const hours = Math.floor(seconds / 3600);
  if (hours >= 1) return hours === 1 ? t('v2.health.upHour') : t('v2.health.upHours', { n: n(hours) });
  return t('v2.health.upJust');
}

/** What a person pastes into a message to support: what is running and what
 *  is wrong, in English whatever the console's language, because support
 *  reads English. Stage names and details are the engine's own words. No
 *  names of people, no camera addresses. */
export function supportReport(health: SystemHealth, serial: string | null | undefined): string {
  const pct = (v: number | undefined) => (v == null ? 'not read' : `${Math.round(v)}%`);
  const memPct = health.gpuMemoryUsedMb != null && health.gpuMemoryTotalMb
    ? (health.gpuMemoryUsedMb / health.gpuMemoryTotalMb) * 100 : undefined;
  return [
    `VisionGuard${serial ? ` · S/N ${serial}` : ''}`,
    `Cameras answering: ${health.camerasOnline} of ${health.camerasTotal}`,
    ...health.pipeline.map((p) => `${p.name}: ${p.tone === 'good' ? 'running' : 'needs attention'} - ${p.detail}`),
    `Graphics card: ${pct(health.gpuPercent)} · graphics memory: ${pct(memPct)} · processor: ${pct(health.cpuMachinePercent)}`,
    health.uptimeSeconds != null ? `Running for ${Math.floor(health.uptimeSeconds / 3600)} hours` : '',
  ].filter(Boolean).join('\n');
}

/* ---------- Settings › AI analysis: how much the person detector is asked ----------
 *
 * The one shared person pass serves counting, rooms, restricted zones, tracking and
 * work stations. Each camera that carries one of them asks it for `fps`
 * frames a second; the sum is the load. What the server can take is worked
 * out from the pass's own measured cost per frame - and only when it HAS been
 * measured. Before that the page says so, rather than inventing a ceiling. */

/** The features that read the shared person pass. */
export const PERSON_PASS: readonly string[] = ['counting', 'rooms', 'intrusion', 'track', 'stations'];
/** The rates Settings offers for a camera, frames a second. */
export const RATE_OPTIONS: readonly number[] = [1, 2, 3, 5];

export interface RateRow {
  id: string;
  name: string;
  fps: number;
  options: number[];
  /** False when the camera is off or not answering: it asks nothing now. */
  counted: boolean;
  sub: string;
}

export interface AnalysisView {
  /** Frames a second the person pass can take. Absent until measured. */
  capacity?: number;
  /** Frames a second asked of it now, by cameras that are up. */
  load: number;
  percent?: number;
  tone: BoardTone;
  status: string;
  /** One change that brings the load back under the capacity. */
  suggest?: { id: string; name: string; to: number };
  people: RateRow[];
  others: RateRow[];
}

interface RateSource {
  id: string;
  name: string;
  status: 'ok' | 'down' | 'auth';
  enabled: boolean;
  features: string[];
  fps: number;
}

export function analysisView(
  t: Translate,
  health: SystemHealth | null,
  sources: RateSource[],
): AnalysisView {
  const row = (s: RateSource): RateRow => {
    const counted = s.enabled && s.status === 'ok';
    const options = RATE_OPTIONS.includes(s.fps) ? [...RATE_OPTIONS] : [...RATE_OPTIONS, s.fps].sort((a, b) => a - b);
    return {
      id: s.id, name: s.name, fps: s.fps, options, counted,
      // The rate itself is in the column beside it; this says only why a
      // camera adds nothing to the load right now.
      sub: !s.enabled ? t('v2.health.switchedOff') : counted ? '' : t('v2.health.notCounted'),
    };
  };
  const usesPerson = (s: RateSource) => s.features.some((f) => PERSON_PASS.includes(f));
  const peopleSources = sources.filter(usesPerson);
  const others = sources.filter((s) => !usesPerson(s) && s.features.length > 0);
  const load = peopleSources
    .filter((s) => s.enabled && s.status === 'ok')
    .reduce((sum, s) => sum + s.fps, 0);

  const pass = health?.capacity?.rows.find((r) => r.shared);
  let capacity: number | undefined;
  if (pass && pass.measured && pass.msPerFrame > 0 && health?.capacity) {
    const budget = pass.pool === 'cpu' ? health.capacity.cpuBudgetMs : health.capacity.gpuBudgetMs;
    capacity = Math.floor(budget / pass.msPerFrame);
  }
  const percent = capacity ? Math.round((load / capacity) * 100) : undefined;
  const tone: BoardTone = percent == null ? 'neutral' : percent > 100 ? 'bad' : percent > 85 ? 'warn' : 'good';
  const status = percent == null ? t('v2.health.aiNotMeasured')
    : tone === 'bad' ? t('v2.health.aiBehind') : tone === 'warn' ? t('v2.health.aiNear') : t('v2.health.aiRoom');

  let suggest: AnalysisView['suggest'];
  if (capacity != null && load > capacity) {
    const candidate = peopleSources
      .filter((s) => s.enabled && s.status === 'ok' && s.fps > 1)
      .sort((a, b) => b.fps - a.fps)[0];
    if (candidate) {
      const lower = [...RATE_OPTIONS].reverse().find((r) => r < candidate.fps) ?? 1;
      suggest = { id: candidate.id, name: candidate.name, to: lower };
    }
  }
  return {
    capacity, load, percent, tone, status, suggest,
    people: peopleSources.map(row), others: others.map(row),
  };
}
