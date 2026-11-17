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
