/** What the Cameras page and the wall know how to do with the engine's one
 *  camera read (`GET /cameras/wall`): which filter a camera belongs to, what
 *  state its picture is in, what it reads, and how to word that.
 *
 *  Pure functions, no React: the page, the wall and the single-camera view all
 *  share them, so a tile and its wall copy cannot say two different things.
 *
 *  Nothing here invents a value. A reading the engine could not give comes back
 *  as words with the reason, never as a zero. */

import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { clockSince, rangeText, secondsSince } from '@/app/roomsView';
import { formatCount } from '@/services/format';
import { assetUrl } from '@/services/http';
import type { CameraFeature } from '@/services/api';
import type { CameraWallEntry, WallFeature, WallReading } from '@/services/wire';
import type { Camera } from '@/types';

/* ---------- filters ---------- */

/** The nursery's chips. Each one is a kind of camera, worked out from the
 *  features the camera runs (see `kindOf`); "offline" is a state. */
export type BoardFilter = 'all' | 'rooms' | 'danger' | 'pickup' | 'staff' | 'offline';

/** Order of the chips, as the design draws them. */
export const FILTERS: BoardFilter[] = ['all', 'rooms', 'danger', 'pickup', 'staff', 'offline'];

const FILTER_LABEL: Record<BoardFilter, MessageKey> = {
  all: 'v2.cameras.fAll',
  rooms: 'v2.cameras.fRooms',
  danger: 'v2.cameras.fDanger',
  pickup: 'v2.cameras.fPickup',
  staff: 'v2.cameras.fStaff',
  offline: 'v2.cameras.fOffline',
};

export const filterLabelKey = (f: BoardFilter): MessageKey => FILTER_LABEL[f];

export function parseFilter(value: string | null | undefined): BoardFilter {
  return (FILTERS as string[]).includes(value ?? '') ? (value as BoardFilter) : 'all';
}

/** The engine feature a chip stands for. */
const CHIP_FEATURE: Partial<Record<BoardFilter, string>> = {
  rooms: 'rooms', danger: 'intrusion', pickup: 'pickup', staff: 'attendance',
};

/** The feature names on a camera. The engine's list is typed for the features
 *  it knew when the console was built; a name it adds later still arrives. */
const featuresOf = (e: CameraWallEntry): string[] => e.features as string[];

/** What kind of camera this is, from the features it runs. No new field: the
 *  camera's own list decides, by priority. A camera that runs nothing a chip
 *  knows (an older office feature only) has no kind and appears under All. */
export type CameraKind = 'pickup' | 'staff' | 'danger' | 'rooms';

export function kindOf(e: CameraWallEntry): CameraKind | null {
  const f = featuresOf(e);
  if (f.includes('pickup')) return 'pickup';
  if (f.includes('attendance') && !f.includes('rooms') && !f.includes('intrusion')) return 'staff';
  if (f.includes('intrusion')) return 'danger';
  if (f.includes('rooms')) return 'rooms';
  return null;
}

const KIND_WORD: Record<CameraKind, MessageKey> = {
  rooms: 'v2.cameras.kindRoom',
  danger: 'v2.cameras.kindDanger',
  pickup: 'v2.cameras.kindPickup',
  staff: 'v2.cameras.kindStaff',
};

export const kindLabelKey = (k: CameraKind): MessageKey => KIND_WORD[k];

/** A camera with several features appears under each chip (rule 9). "Offline"
 *  holds exactly the cameras that should be up and have no current picture;
 *  one switched off on purpose is not in it. */
export function inFilter(e: CameraWallEntry, f: BoardFilter): boolean {
  if (f === 'all') return true;
  if (f === 'offline') return e.signal === 'down';
  const feature = CHIP_FEATURE[f];
  return feature !== undefined && featuresOf(e).includes(feature);
}

export function countIn(entries: CameraWallEntry[], f: BoardFilter): number {
  return entries.filter((e) => inFilter(e, f)).length;
}

const KIND_FEATURE: Record<CameraKind, string> = {
  pickup: 'pickup', staff: 'attendance', danger: 'intrusion', rooms: 'rooms',
};

/** The feature a tile is shown for: the one the chosen chip stands for, else
 *  the one that gives the camera its kind, else its first. */
export function tileFeature(e: CameraWallEntry, f: BoardFilter | WallFeature): WallFeature | null {
  // A feature name asks for that feature (the phone's strip does); a chip asks
  // for the feature it stands for.
  const chosen = CHIP_FEATURE[f as BoardFilter] ?? (f === 'all' || f === 'offline' ? undefined : f);
  if (chosen && featuresOf(e).includes(chosen)) return chosen as WallFeature;
  const kind = kindOf(e);
  if (kind) return KIND_FEATURE[kind] as WallFeature;
  return e.features[0] ?? null;
}

/** The word on a tile's pill and in the full view's sub-line. For a feature
 *  that is a kind of camera it is the kind; an older office feature keeps its
 *  own name. */
const FEATURE_WORD: Record<string, MessageKey> = {
  rooms: 'v2.cameras.kindRoom',
  intrusion: 'v2.cameras.kindDanger',
  pickup: 'v2.cameras.kindPickup',
  attendance: 'v2.cameras.kindStaff',
  vehicles: 'v2.cameras.fVehicles',
  stations: 'v2.cameras.fStations',
};

export const featureLabelKey = (f: WallFeature): MessageKey =>
  FEATURE_WORD[f as string] ?? 'v2.cameras.noAnalysis';

/** Search by camera name, area, its kind or the name of the chip it sits
 *  under, as the design does. */
export function matchesSearch(e: CameraWallEntry, query: string, t: Translate): boolean {
  const q = query.toLowerCase().trim();
  if (!q) return true;
  const kind = kindOf(e);
  const hay = [
    e.name, e.area,
    ...(kind ? [t(kindLabelKey(kind))] : []),
    ...FILTERS.filter((f) => f !== 'all' && inFilter(e, f)).map((f) => t(filterLabelKey(f))),
    ...e.features.map((f) => t(featureLabelKey(f))),
  ].join(' ').toLowerCase();
  return hay.includes(q);
}

export function select(
  entries: CameraWallEntry[], filter: BoardFilter, query: string, t: Translate,
): CameraWallEntry[] {
  return entries.filter((e) => inFilter(e, filter) && matchesSearch(e, query, t));
}

/* ---------- picture state ---------- */

/** Live only while the picture is current. Late but not yet counted down by
 *  the engine is Stale: a state the engine does not have, worked out here from
 *  the picture's age. A slow camera (one picture every few seconds) is not
 *  called Stale for being slow. */
export type PictureKind = 'live' | 'stale' | 'noSignal' | 'off';

export const STALE_FLOOR_SECONDS = 3;

export function pictureKind(e: CameraWallEntry): PictureKind {
  if (e.signal === 'off') return 'off';
  if (e.signal === 'down') return 'noSignal';
  const limit = Math.max(STALE_FLOOR_SECONDS, 2 * (e.pictureEverySeconds || 0));
  if (e.ageSeconds !== null && e.ageSeconds !== undefined && e.ageSeconds > limit) return 'stale';
  return 'live';
}

/** "6 seconds", "3 minutes", "2 hours": a number with its unit. */
export function ageText(t: Translate, seconds: number, language: Language): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return t('v2.cameras.ageSeconds', { n: formatCount(s, language) });
  const m = Math.round(s / 60);
  if (m < 60) return m === 1 ? t('v2.cameras.ageMinute') : t('v2.cameras.ageMinutes', { n: formatCount(m, language) });
  const h = Math.round(m / 60);
  if (h < 48) return h === 1 ? t('v2.cameras.ageHour') : t('v2.cameras.ageHours', { n: formatCount(h, language) });
  return t('v2.cameras.ageDays', { n: formatCount(Math.round(h / 24), language) });
}

/** The camera as the picture components want it. The pictures are the same
 *  snapshot and stream addresses every other page uses. */
export function cameraOf(e: CameraWallEntry): Camera {
  const picture = e.signal !== 'off';
  return {
    id: e.id,
    name: e.name,
    area: e.area || undefined,
    status: '',
    offline: e.signal !== 'ok' ? true : undefined,
    snapshotUrl: picture ? assetUrl(`/cameras/${encodeURIComponent(e.id)}/snapshot`) : undefined,
    streamUrl: picture ? assetUrl(`/cameras/${encodeURIComponent(e.id)}/stream`) : undefined,
    lastPictureUtc: e.lastPictureAt?.utc,
  };
}

/* ---------- readings ---------- */

export type ReadTone = 'normal' | 'dim' | 'amber' | 'red';

export interface Read {
  /** The reading as one line: what a grid tile and the single view show. */
  text: string;
  /** Just the figure, for the wall's big number. */
  figure?: string;
  /** The word after the figure ("people"). */
  unit?: string;
  tone: ReadTone;
  /** A plate, which the wall draws as a plate chip. */
  plate?: { text: string; amber: boolean };
  /** A second line under the reading (rooms: the children range). */
  badge?: string;
  /** Why there is no reading, when the engine knows more than the sentence. */
  detail?: string;
}

/** What one feature reads on one camera, in words. Attendance has no reading on
 *  this screen: it would be an identity-based count (spec 027). A camera with no
 *  signal has none either; the tile says so instead. */
export function readOf(
  t: Translate, language: Language, e: CameraWallEntry, feature: WallFeature | null,
  nowMs: number = Date.now(),
): Read | null {
  if (!feature || feature === 'attendance') return null;
  if (e.signal !== 'ok') return null;
  const name = feature as string;
  const r: WallReading | undefined = e.readings.find((x) => (x.feature as string) === name);
  if (!r) return null;

  if (r.kind === 'unavailable') {
    const key: MessageKey =
      r.reason === 'subsystem_off' ? 'v2.cameras.notRunning'
        : r.reason === 'none_today' ? 'v2.cameras.noPlateToday'
          : r.reason === 'not_watched' ? 'v2.cameras.notWatched'
            : r.reason === 'over_limit' ? 'v2.cameras.overLimit'
              : r.reason === 'not_in_plan' ? 'v2.cameras.notInPlan'
                : r.reason === 'paused' ? 'v2.cameras.paused'
                  : 'v2.cameras.notMeasured';
    return { text: t(key), tone: 'dim', detail: r.detail ?? undefined };
  }

  if (r.kind === 'count' && r.count !== null && r.count !== undefined) {
    const figure = formatCount(r.count, language);
    return {
      text: r.count === 1 ? t('v2.cameras.onePerson') : t('v2.cameras.nPeople', { n: figure }),
      figure, unit: t('v2.cameras.people'), tone: 'normal',
    };
  }

  if (r.kind === 'plate' && r.plate) {
    const amber = r.plate.status !== 'known';
    return { text: r.plate.plateDisplay, tone: amber ? 'amber' : 'normal', plate: { text: r.plate.plateDisplay, amber } };
  }

  if (r.kind === 'zone') {
    const n = r.inZone ?? 0;
    return n > 0
      ? { text: t('v2.cameras.inZoneN', { n: formatCount(n, language) }), tone: 'red' }
      : { text: t('v2.cameras.zoneClear'), tone: 'normal' };
  }

  if (r.kind === 'station' && r.stationState) {
    const s = r.stationState;
    const key: MessageKey =
      s === 'on' ? 'v2.cameras.stOn'
        : s === 'away' ? 'v2.cameras.stAway'
          : s === 'absent' ? 'v2.cameras.stAbsent'
            : s === 'notStarted' ? 'v2.cameras.stNotStarted'
              : 'v2.cameras.stClosed';
    return { text: t(key), tone: s === 'absent' ? 'red' : s === 'away' ? 'amber' : 'normal' };
  }

  if (r.kind === 'room' && r.roomState) {
    const s = r.roomState;
    // A face claim only when the engine says every room has one; an adult seen
    // by the model reads as such; no answer keeps the wording that claims neither.
    const key: MessageKey =
      s === 'withTeacher'
        ? (r.roomTeacherBy === 'face' ? 'v2.rooms.stateWith'
          : r.roomTeacherBy === 'model' ? 'v2.rooms.stateAdult' : 'v2.rooms.stateWithWall')
        : s === 'alone' ? 'v2.rooms.stateAloneBare'
          : s === 'cantConfirm' ? 'v2.rooms.stateCant'
            : 'v2.rooms.stateNoOne';
    const waited = s === 'cantConfirm' ? secondsSince(r.roomSince, nowMs) : null;
    const range = rangeText(r.roomChildren, language);
    return {
      text: waited != null ? t('v2.rooms.stateCantFor', { t: clockSince(waited) }) : t(key),
      tone: s === 'alone' ? 'red' : s === 'cantConfirm' ? 'amber' : 'normal',
      badge: range ? t('v2.rooms.wallBadge', { n: range }) : undefined,
    };
  }
  return null;
}

export const READ_COLOUR: Record<ReadTone, string> = {
  normal: '#dfe7e2',
  dim: '#9aa59f',
  amber: '#dfa23f',
  red: '#ef8c80',
};

/** The ring, named in words so it is never colour alone. */
export function ringText(t: Translate, e: CameraWallEntry): string | null {
  switch (e.ring?.cause) {
    case 'unknown_plate': return t('v2.cameras.ringUnknownPlate');
    case 'zone_breach': return t('v2.cameras.ringZoneBreach');
    case 'station_away': return t('v2.cameras.ringStationAway');
    case 'station_absent': return t('v2.cameras.ringStationAbsent');
    default: return null;
  }
}

/** The dot beside a tile's state: green only for a current picture. */
export const STATUS_COLOUR: Record<PictureKind, string> = {
  live: 'var(--det-green)',
  stale: 'var(--det-amber)',
  noSignal: 'var(--det-red)',
  off: '#9aa59f',
};

/** The overlay a feature draws if the account may see it. The face overlay
 *  carries names, so only an administrator draws it (rules 1 and 3); every
 *  other feature draws its own boxes. One copy for both apps. */
export function overlayFor(feature: WallFeature | null, admin: boolean): CameraFeature | null {
  switch (feature) {
    case 'attendance': return admin ? 'attendance' : null;
    case 'rooms': return 'rooms';
    case 'counting': return 'counting';
    case 'vehicles': return 'vehicles';
    default: return null;
  }
}
