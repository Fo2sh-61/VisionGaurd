/** What the licence says, in words (spec 029, shared with the phone by spec 030).
 *
 *  The console and the phone draw the plan differently - a desktop strip and a
 *  centred dialog there, a wrapping banner and a bottom sheet here - but they
 *  must never SAY different things. Every sentence about the plan is built
 *  here once, from the engine's answer, and both apps hold this file
 *  byte-for-byte (`tools/check_parity.py`).
 *
 *  Nothing here reads the browser's clock: every date and number of days is
 *  the engine's (`validUntil`, `graceUntil`, `daysLeft`). */

import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { formatCount, formatDayMonthYear, formatList } from '@/services/format';
import type { Licence, LicenceActivation } from '@/services/wire';

/** Sales contacts (owner, 16 Nov 2026). No office hours: nobody confirmed them. */
export const SALES = {
  email: 'sales@vision-guard.org',
  phoneDigits: '201002535081',
  phoneShown: '+20 100 253 5081',
} as const;

/** The features a page explains when the plan does not run them. Only the
 *  ones both apps have pages for; the engine decides which are Pro. */
export const LOCKED_FEATURES: Record<string, { name: MessageKey; does: MessageKey; gets: MessageKey[] }> = {
  vehicles: {
    name: 'v2.licence.featVehicles', does: 'v2.licence.lkVehiclesDoes',
    gets: ['v2.licence.lkVehiclesGet1', 'v2.licence.lkVehiclesGet2', 'v2.licence.lkVehiclesGet3', 'v2.licence.lkVehiclesGet4'],
  },
  stations: {
    name: 'v2.licence.featStations', does: 'v2.licence.lkStationsDoes',
    gets: ['v2.licence.lkStationsGet1', 'v2.licence.lkStationsGet2', 'v2.licence.lkStationsGet3', 'v2.licence.lkStationsGet4'],
  },
};

const date = (iso: string | null | undefined, language: Language) =>
  (iso ? formatDayMonthYear(iso, language) : '');

/** Pro only while the engine says Pro and it has not ended: an ended Pro
 *  licence reads as Free everywhere (chip, tint, plan page). */
export function isProLive(licence: Licence | null): boolean {
  return Boolean(licence && licence.plan === 'pro' && licence.state !== 'expired');
}

// ---------------------------------------------------------------- banner

export type NoteLevel = 1 | 2 | 3;

export interface LicenceNote {
  id: string;
  level: NoteLevel;
  text: string;
  /** Offers Renew (a licence that is ending or ended). */
  renew?: boolean;
  /** Ends with "Ask your administrator to renew it." for IT. */
  itTail?: boolean;
  dismissable?: boolean;
  /** The note can be closed with its X until the next, more urgent step
   *  (owner, 17 Nov 2026). The key names the licence's end date and the
   *  step, so closing "ends in 6 days" never hides "the last day", and a new
   *  key's warning is never hidden by the old one's. */
  closeKey?: string;
}

/** The step an ending or grace note is at, from the engine's days left:
 *  closing a note lasts until the step changes. "Pro ended" has no step: it
 *  cannot be closed, because features have stopped. */
function closeStep(state: Licence['state'], days: number): string | null {
  if (state === 'expiring') return days <= 1 ? 'end-1' : days <= 3 ? 'end-3' : 'end-7';
  if (state === 'grace') return days <= 1 ? 'grace-1' : 'grace';
  return null;
}

/** Notes that have not been closed at their current step. */
export function openNotes(notes: LicenceNote[], closed: readonly string[]): LicenceNote[] {
  return notes.filter((n) => !n.closeKey || !closed.includes(n.closeKey));
}

/** The banner's notes, most severe first (the order below breaks ties).
 *
 *  A yearly licence is silent (owner, 17 Nov 2026): nothing is said when a
 *  key is accepted, and the end date first appears when the licence counts
 *  as ending (the engine's last 7 days). */
export function licenceNotes(
  licence: Licence,
  t: Translate,
  language: Language,
): LicenceNote[] {
  // What an ending Pro licence would stop: the engine marks which features
  // Free keeps (`free`), and only features with a page are named - never a
  // raw code name on screen.
  const names = formatList(
    licence.features.filter((f) => !f.free && LOCKED_FEATURES[f.feature])
      .map((f) => t(LOCKED_FEATURES[f.feature].name)),
    language);
  const days = licence.daysLeft;
  const n = days === null || days === undefined ? '' : formatCount(days, language);

  const notes: LicenceNote[] = [];

  const step = days === null || days === undefined ? null : closeStep(licence.state, days);
  const closeKey = step && licence.validUntil ? `${licence.validUntil}:${step}` : undefined;

  if (licence.state === 'expiring' && days !== null && days !== undefined) {
    notes.push({
      id: 'expiring', level: 2, renew: true, itTail: true, closeKey,
      text: t(days === 0 ? 'v2.licence.bnExpiringLast' : days === 1 ? 'v2.licence.bnExpiringOne' : 'v2.licence.bnExpiring',
        { d: date(licence.validUntil, language), n, list: names }),
    });
  } else if (licence.state === 'grace' && days !== null && days !== undefined) {
    notes.push({
      id: 'grace', level: 2, renew: true, itTail: true, closeKey,
      text: t(days === 0 ? 'v2.licence.bnGraceLast' : days === 1 ? 'v2.licence.bnGraceOne' : 'v2.licence.bnGrace',
        { d: date(licence.validUntil, language), g: date(licence.graceUntil, language), n, list: names }),
    });
  } else if (licence.state === 'expired') {
    notes.push({
      id: 'expired', level: 3, renew: true, itTail: true,
      text: t('v2.licence.bnExpired', {
        d: date(licence.validUntil, language), g: date(licence.graceUntil, language), list: names,
      }),
    });
  }

  if (licence.placesOver > 0 && licence.placesAllowed !== null && licence.placesAllowed !== undefined) {
    notes.push({
      id: 'over', level: 3,
      text: t('v2.licence.bnOver', {
        n: formatCount(licence.placesOver, language),
        used: formatCount(licence.placesInUse, language),
        allowed: formatCount(licence.placesAllowed, language),
      }),
    });
  }

  if (licence.problem) {
    notes.push({ id: 'problem', level: 2, text: t('v2.licence.bnProblem', { problem: licence.problem }) });
  }

  return [...notes].sort((a, b) => b.level - a.level);
}

// ------------------------------------------------------------- plan page

export type PlanTone = 'good' | 'warn' | 'bad';

/** The status sentence and its tone, from the engine's state and days. */
export function planStatus(licence: Licence, t: Translate, language: Language): { text: string; tone: PlanTone } {
  const days = licence.daysLeft;
  const n = (value: number) => formatCount(value, language);
  const text = (() => {
    if (licence.plan === 'free') return t('v2.licence.stFree');
    switch (licence.state) {
      case 'expiring':
        if (days === null || days === undefined) return t('v2.licence.stActive');
        return days === 0 ? t('v2.licence.stExpiringLast')
          : days === 1 ? t('v2.licence.stExpiringOne') : t('v2.licence.stExpiring', { n: n(days) });
      case 'grace':
        if (days === null || days === undefined) return t('v2.licence.stGrace', { n: '?' });
        return days === 0 ? t('v2.licence.stGraceLast')
          : days === 1 ? t('v2.licence.stGraceOne') : t('v2.licence.stGrace', { n: n(days) });
      case 'expired':
        return t('v2.licence.stExpired');
      default:
        return t('v2.licence.stActive');
    }
  })();
  const tone: PlanTone = licence.state === 'expired' ? 'bad'
    : licence.state === 'expiring' || licence.state === 'grace' ? 'warn' : 'good';
  return { text, tone };
}

/** What Pro adds over Free: the engine marks which features Free keeps; only
 *  features with a page are named. */
export function proFeatures(licence: Licence): Licence['features'] {
  return licence.features.filter((f) => !f.free && LOCKED_FEATURES[f.feature]);
}

export function featureName(feature: string, t: Translate): string {
  return LOCKED_FEATURES[feature] ? t(LOCKED_FEATURES[feature].name) : feature;
}

export function featureStatusText(status: string, t: Translate): string {
  return status === 'included' ? t('v2.licence.featIncluded')
    : status === 'paused' ? t('v2.licence.featPaused') : t('v2.licence.featNotIn');
}

/** Share of the Free camera places in use, 0..1; 0 when there is no limit. */
export function placesShare(licence: Licence): number {
  const allowed = licence.placesAllowed ?? null;
  return allowed && allowed > 0 ? Math.min(1, licence.placesInUse / allowed) : 0;
}

// ------------------------------------------------------------ activation

/** The key was accepted (or was already in): the box keeps working. */
export function activationDone(answer: LicenceActivation): boolean {
  return answer.outcome === 'activated' || answer.outcome === 'unchanged';
}

/** The success title, and the one sentence under it on a new activation.
 *  No end date: a yearly licence is silent until its last days (owner,
 *  17 Nov 2026). */
export function activationOk(answer: LicenceActivation, t: Translate): { title: string; sub: string | null } {
  const title = answer.outcome === 'unchanged'
    ? t('v2.licence.actUnchanged')
    : answer.kind === 'renew'
      ? t('v2.licence.actOkRenew')
      : t('v2.licence.actOkPro');
  return { title, sub: answer.outcome === 'activated' ? t('v2.licence.actOkSub') : null };
}

/** Why the engine refused a key, in words. */
export function activationRefusal(
  answer: LicenceActivation,
  licence: Licence | null,
  t: Translate,
  language: Language,
): string {
  const serial = licence?.serial ?? null;
  switch (answer.outcome) {
    case 'damaged':
      return t('v2.licence.actDamaged');
    case 'other_box':
      return t('v2.licence.actOther', { b: answer.otherSerial ?? '?', s: serial ?? '?' });
    case 'past_date':
      return t('v2.licence.actPast', { d: date(answer.validUntil, language) });
    case 'does_not_fit':
      return answer.kind === 'renew' && licence?.plan !== 'pro'
        ? t('v2.licence.actRenewOnFree')
        : t('v2.licence.actEarlier', { d: date(answer.validUntil, language) });
    case 'no_serial':
      return t('v2.licence.actNoSerial');
    default:
      return '';
  }
}

/** A key long enough to be worth sending. The engine tidies spaces and dashes. */
export function keyReady(key: string): boolean {
  return key.trim().length >= 20;
}

// ---------------------------------------------------------- request a key

/** "Request a key": an email to sales with the serial, plan and site name
 *  filled in, and the two other ways to reach them. Nothing is sent from the
 *  app; these are links the phone or computer opens. */
export function requestKeyLinks(
  licence: Licence | null,
  siteName: string,
  t: Translate,
  feature?: string,
): { mail: string; whatsapp: string; tel: string; phoneShown: string } {
  const serial = licence?.serial ?? null;
  // An ended Pro licence is not "Pro" any more - say so in the email too.
  const plan = !licence ? ''
    : licence.plan !== 'pro' ? t('v2.licence.free')
      : licence.state === 'expired' ? t('v2.licence.proEnded') : t('v2.licence.pro');
  const name = feature && LOCKED_FEATURES[feature] ? t(LOCKED_FEATURES[feature].name) : null;

  const serialPart = serial ? ` · S/N ${serial}` : '';
  const subject = `${t('v2.licence.mailSubject')}${serialPart}`;
  const lines = [
    name ? t('v2.licence.mailBodyFeature', { f: name }) : t('v2.licence.mailBody'),
    plan ? t('v2.licence.mailPlan', { plan }) : '',
  ].filter(Boolean);
  const body = `${lines.join('\n')}\n\n${siteName}${serialPart}`.trim();
  return {
    mail: `mailto:${SALES.email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`,
    whatsapp: `https://wa.me/${SALES.phoneDigits}?text=${encodeURIComponent(`${subject}\n${lines.join('\n')}`)}`,
    tel: `tel:+${SALES.phoneDigits}`,
    phoneShown: SALES.phoneShown,
  };
}
