/** What the phone's camera screens say, and which rules decide it, written
 *  once (spec 030, slice 3): the list tile, the wall tile and the one-camera
 *  page all read their words and their rules from here, so they cannot say two
 *  different things about one camera.
 *
 *  Pure functions, no React. Everything is worked out from the camera board's
 *  entry (`board.ts`); nothing here invents a value.
 *
 *  `overlayFor` (rules 1 and 3: the face overlay is an administrator's) lives
 *  in the shared board.ts and is only passed on from here. The rest are phone
 *  wording; the console writes its own inline in CameraView and CameraWall. */

import type { Translate } from '@/app/LanguageContext';
import type { Language } from '@/i18n';
import { formatCount } from '@/services/format';
import { liveStatus, liveViewNote } from '@/services/liveWords';
import type { CameraWallEntry, WallFeature } from '@/services/wire';
import { ageText, featureLabelKey } from './board';
import type { PictureKind, Read } from './board';

/** The face-overlay rule, from the shared board.ts (one copy for both apps). */
export { overlayFor } from './board';

/** "Live", "Stale · 6 seconds", "Offline", "Switched off". */
export function statusText(
  t: Translate, language: Language, entry: CameraWallEntry, kind: PictureKind,
): string {
  switch (kind) {
    case 'live': return liveStatus(t);
    case 'stale': return t('v2.cameras.stale', { age: ageText(t, entry.ageSeconds ?? 0, language) });
    case 'noSignal': return t('v2.scene.offline');
    default: return t('v2.cameras.switchedOff');
  }
}

/** For a camera that is down or switched off: since when. Empty otherwise. */
export function sinceText(
  t: Translate, language: Language, entry: CameraWallEntry, kind: PictureKind,
): string {
  if (kind === 'off') return t('v2.cameras.switchedOffNote');
  if (kind !== 'noSignal') return '';
  return entry.ageSeconds !== null && entry.ageSeconds !== undefined
    ? t('v2.cameras.lastPicture', { age: ageText(t, entry.ageSeconds, language) })
    : t('v2.cameras.neverPicture');
}

/** The line under the camera's name on its own page. */
export function viewSub(
  t: Translate, language: Language, entry: CameraWallEntry, kind: PictureKind,
  feature: WallFeature | null, read: Read | null,
): string {
  const featureName = feature ? t(featureLabelKey(feature)) : t('v2.cameras.noAnalysis');
  if (kind === 'noSignal' || kind === 'off') {
    const since = kind === 'off'
      ? t('v2.cameras.switchedOff')
      : sinceText(t, language, entry, kind);
    return `${since} · ${featureName}`;
  }
  return read ? `${featureName} · ${read.text}` : featureName;
}

/** The sentence under the picture. */
export function viewNote(
  t: Translate, language: Language,
  o: {
    entry: CameraWallEntry; kind: PictureKind; feature: WallFeature | null;
    admin: boolean; recording: boolean;
  },
): string {
  const { entry, kind, feature, admin, recording } = o;
  if (kind === 'off') return t('v2.cameras.switchedOffNote');
  if (kind === 'noSignal') return t('v2.scene.lastFrame');
  if (recording) return t('v2.scene.recNote');
  if (kind === 'stale') {
    return t('v2.cameras.stalePicture', { age: ageText(t, entry.ageSeconds ?? 0, language) });
  }
  if (feature === 'attendance') {
    return `${liveViewNote(t)} ${t(admin ? 'v2.cameras.entranceNote' : 'v2.cameras.itNoNames')}`;
  }
  return liveViewNote(t);
}

/** What the licence lets this camera do, read from the board and nothing else
 *  (no second licence read).
 *    analysed        it has features and at least one is running
 *    none            no feature is set up (the console's "No analysis")
 *    recordingOnly   every feature is outside the plan
 *    paused          every feature is paused (the Pro licence ended)
 *    overLimit       up, but beyond the Free plan's camera places */
export type PlanState = 'analysed' | 'none' | 'recordingOnly' | 'paused' | 'overLimit';

export function planState(entry: CameraWallEntry): PlanState {
  const reasons = entry.readings.map((r) => (r.kind === 'unavailable' ? r.reason ?? null : null));
  if (entry.overLimit || reasons.includes('over_limit')) return 'overLimit';
  // Nothing set up is not a licence matter: the line under the name already
  // says "No analysis", as on the console, and there is no plan to point at.
  if (entry.features.length === 0) return 'none';
  const mine = entry.readings.filter((r) => entry.features.includes(r.feature));
  if (mine.length > 0 && mine.every((r) => r.kind === 'unavailable' && r.reason === 'not_in_plan')) {
    return 'recordingOnly';
  }
  if (mine.length > 0 && mine.every((r) => r.kind === 'unavailable' && r.reason === 'paused')) {
    return 'paused';
  }
  return 'analysed';
}

/** The tool page a feature's readings live on. */
export function featurePath(feature: WallFeature): string {
  switch (feature) {
    case 'attendance': return '/attendance';
    case 'counting': return '/counting';
    case 'vehicles': return '/vehicles';
    case 'intrusion': return '/intrusion';
    default: return '/stations';
  }
}

/** The camera one step away in a list, wrapping round. */
export function stepIn<T extends { id: string }>(list: T[], id: string, d: number): T | null {
  const i = list.findIndex((x) => x.id === id);
  if (i < 0 || list.length < 2) return null;
  return list[(i + d + list.length) % list.length];
}

/** One page of a list. A page past the end comes back as the last page that
 *  exists (the selection shrank). Pages count from 0. */
export function pageSlice<T>(
  list: T[], per: number, wanted: number,
): { tiles: T[]; page: number; pages: number } {
  const pages = Math.max(1, Math.ceil(list.length / per));
  const page = Math.min(Math.max(0, wanted), pages - 1);
  return { tiles: list.slice(page * per, page * per + per), page, pages };
}

/** The wall's alerts line: nothing while loading or when there are none, a
 *  plain "could not be read" when the engine would not say. */
export function wallAlertsText(
  t: Translate, language: Language,
  attention: { status: 'loading' | 'ready' | 'error'; items: unknown[] },
): string | null {
  if (attention.status === 'error') return t('v2.cameras.wallAlertsUnavailable');
  if (attention.status === 'loading') return null;
  const n = attention.items.length;
  if (n === 1) return t('v2.cameras.wallAlert');
  return n > 1 ? t('v2.cameras.wallAlerts', { n: formatCount(n, language) }) : null;
}
