/** Small shared pieces of the one-page Car plates screen (console v2).
 *
 *  The page joins four engine reads the browser already has — the day's
 *  passes, the visits, the register and the gate reader — so a row, a tile and
 *  the car profile all say the same thing about the same car. Nothing here
 *  asks the engine for anything. */

import type { Language, MessageKey } from '@/i18n';
import { foldDigits, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';
import type { Camera } from '@/types';

/** What the gate made of a car: the pass's own status, or the register's. */
export type Kind = 'known' | 'unknown' | 'expired' | 'blacklist';

/** The box drawn around a plate, in the detection colours: green registered,
 *  amber not registered or expired, red blacklisted. */
export const BOX: Record<Kind, string> = {
  known: 'var(--det-green)',
  unknown: 'var(--det-amber)',
  expired: 'var(--det-amber)',
  blacklist: 'var(--det-red)',
};

export const KIND_LABEL: Record<Kind, MessageKey> = {
  known: 'v2.plates.kRegistered',
  unknown: 'v2.plates.kNotReg',
  expired: 'v2.plates.kExpired',
  blacklist: 'v2.plates.kBlack',
};

/** The chip class suffix in plates.css. */
export const KIND_CHIP: Record<Kind, 'ok' | 'am' | 'rd'> = {
  known: 'ok', unknown: 'am', expired: 'am', blacklist: 'rd',
};

export const CATEGORY_LABEL: Record<string, MessageKey> = {
  staff: 'v2.plates.catStaff',
  visitor: 'v2.plates.catVisitor',
  vip: 'v2.plates.catVip',
  blacklist: 'v2.plates.catBlack',
};

export const CATEGORY_CHIP: Record<string, string> = {
  staff: 'ok', vip: 'am', blacklist: 'rd', visitor: 'mute',
};

function asKind(status: string): Kind {
  return status === 'known' || status === 'expired' || status === 'blacklist'
    ? status : 'unknown';
}

/** A pass's status when there is one; otherwise what the register says now. */
export function kindOf(
  pass: Pick<W.VehiclePass, 'status'> | null | undefined,
  vehicle: W.RegisteredVehicle | null | undefined,
): Kind {
  if (pass) return asKind(pass.status);
  if (!vehicle) return 'unknown';
  if (vehicle.category === 'blacklist') return 'blacklist';
  return vehicle.expired ? 'expired' : 'known';
}

/** Everything a search box should find a car by, in one folded string: the
 *  plate as drawn, its Latin form with and without spaces, the stored form,
 *  and any words (owner, car, phone, unit). Digits in either system match. */
export function haystack(display: string, plate: string, ...words: (string | null | undefined)[]) {
  const latin = plateLatin(display);
  return foldDigits([
    display, display.replace(/\s+/g, ''), latin, latin.replace(/\s+/g, ''), plate,
    ...words.filter(Boolean),
  ].join(' ')).toLowerCase();
}

/** The search as typed, folded the same way. Spaces are dropped too, so
 *  "BGD 1234" and "bgd1234" both find the plate. */
export function needle(query: string): string[] {
  const q = foldDigits(query.trim()).toLowerCase();
  if (!q) return [];
  return [q, q.replace(/\s+/g, '')];
}

export function matches(hay: string, wanted: string[]): boolean {
  return wanted.length === 0 || wanted.some((w) => hay.includes(w));
}

/** Which camera at a gate faces which way. `direction` is the engine's own
 *  word for the camera, never guessed from its name. */
export const isExit = (direction: string | null | undefined) =>
  direction === 'exit' || direction === 'out';

/* ---------- what a row, a count and a camera tile are ---------- */

/** One visit of one car: its entry and, when the engine paired one, its exit. */
export interface VisitRow {
  key: string;
  plate: string;
  display: string;
  owner: string | null;
  car: string;
  kind: Kind;
  inAt: W.Instant;
  inGate: string;
  outAt: W.Instant | null;
  minutes: number | null;
  /** An exit nobody saw: estimated. */
  inferred: boolean;
  inside: boolean;
}

export interface RegisterRow {
  vehicle: W.RegisteredVehicle;
  sub: string;
  /** Inside now, left at a time, or not seen today. */
  today: { inside: boolean; leftAt: W.Instant | null } | null;
}

export type View = 'visits' | 'register';
export type Category = 'all' | 'staff' | 'visitor' | 'vip' | 'blacklist';
export type Chip = 'all' | 'inside' | 'left' | 'unknown' | 'blacklist';

export interface Counts {
  entered: number | null;
  left: number | null;
  inside: number | null;
  unknown: number | null;
  blacklist: number | null;
  pairing: boolean;
}

/** One gate camera, joined with what it reads. */
export interface GateCam {
  camera: Camera;
  /** The engine's own facing for this camera; null when the reader does not
   *  know the camera yet. */
  exit: boolean | null;
  gate: number | null;
  gateName: string | null;
  /** The plate in front of it now, or the last one it read today. */
  reading: { display: string; plate: string } | null;
  /** True while a car is in front of it; false for "last read". */
  now: boolean;
  /** The pass the reading became, when it has become one. */
  pass: W.VehiclePass | null;
  kind: Kind | null;
}

/** The visit chips: which rows each keeps. The counts on them are live. */
export const VISIT_CHIPS: { key: Chip; label: MessageKey; test: (v: VisitRow) => boolean }[] = [
  { key: 'all', label: 'v2.plates.cAll', test: () => true },
  { key: 'inside', label: 'v2.plates.insideShort', test: (v) => v.inside },
  { key: 'left', label: 'v2.plates.leftShort', test: (v) => !v.inside },
  { key: 'unknown', label: 'v2.plates.tNotReg', test: (v) => v.kind === 'unknown' },
  { key: 'blacklist', label: 'v2.plates.tBlack', test: (v) => v.kind === 'blacklist' },
];

export const CATEGORY_CHIPS: { key: Category; label: MessageKey }[] = [
  { key: 'all', label: 'v2.plates.cAll' },
  { key: 'staff', label: 'v2.plates.cStaff' },
  { key: 'visitor', label: 'v2.plates.cVisitor' },
  { key: 'vip', label: 'v2.plates.cVip' },
  { key: 'blacklist', label: 'v2.plates.cBlack' },
];

/** The car as the register holds it, in the order each language says it:
 *  "grey Hyundai Elantra", "هيونداي إلنترا رمادي". Empty when nothing is known. */
export function carLine(
  vehicle: Pick<W.RegisteredVehicle, 'carMake' | 'carColour'> | null | undefined,
  language: Language,
): string {
  if (!vehicle) return '';
  const parts = language === 'ar'
    ? [vehicle.carMake, vehicle.carColour] : [vehicle.carColour, vehicle.carMake];
  return parts.filter(Boolean).join(' ');
}

/** The newest instant of a visit: its exit when it has one. */
export const lastOf = (v: VisitRow) => Date.parse((v.outAt ?? v.inAt).utc);

/* ---------- a read and the day it answered for ---------- */

/** A read and the day it answered for, so a slow answer for the day picked
 *  before can never sit under the day picked now. */
export interface ForDay<T> { day: string | null; rows: T }
export const NONE_YET: ForDay<never[]> = { day: null, rows: [] };
export const keyed = async <T,>(day: string, load: Promise<T>): Promise<ForDay<T>> =>
  ({ day, rows: await load });
/** The rows when they answer the day on screen; otherwise none yet. */
export const forDay = <T,>(read: ForDay<T | never[]>, day: string, none: T): T =>
  (read.day === day ? read.rows as T : none);

/** The five counts. Today they are the engine's own summary (a null stays a
 *  null: a dash, never a zero). A past day has the gates' totals and the day's
 *  entries by status; "inside" is only ever now, so a past day has none, and
 *  every count is null until that day's answer has arrived. */
export function visitCounts(a: {
  isToday: boolean;
  summary: W.GateSummary | null;
  gates: W.GateTotals[];
  /** The past day's visits have not arrived yet. */
  pastLoading: boolean;
  /** The past day's passes have arrived (and are not for another day). */
  dayPassesLoaded: boolean;
  dayPasses: W.VehiclePass[];
}): Counts {
  if (a.isToday) {
    const s = a.summary;
    return {
      entered: s?.entered ?? null, left: s?.left ?? null, inside: s?.inside ?? null,
      unknown: s?.unknown ?? null, blacklist: s?.blacklist ?? null,
      pairing: s?.pairingAvailable ?? false,
    };
  }
  const entries = (status: string) => a.dayPasses
    .filter((p) => !isExit(p.direction) && p.status === status).length;
  return {
    entered: a.pastLoading ? null : a.gates.reduce((n, g) => n + g.entered, 0),
    left: a.pastLoading || a.gates.some((g) => g.left === null) ? null
      : a.gates.reduce((n, g) => n + (g.left ?? 0), 0),
    inside: null,
    unknown: a.dayPassesLoaded ? entries('unknown') : null,
    blacklist: a.dayPassesLoaded ? entries('blacklist') : null,
    pairing: a.gates.some((g) => g.pairingAvailable),
  };
}

/* ---------- the plate, in two halves ---------- */

const INDIC = '٠١٢٣٤٥٦٧٨٩';
export const toIndic = (s: string) => s.replace(/[0-9]/g, (d) => INDIC[Number(d)]);
export const toAscii = (s: string) => s.replace(/[٠-٩]/g, (d) => String(INDIC.indexOf(d)));

/** The engine stores a plate as letters joined, one space, ASCII digits. */
export const canonicalFromHalves = (letters: string, digits: string) =>
  `${letters.replace(/\s+/g, '')} ${toAscii(digits).replace(/\s+/g, '')}`.trim();

/** A canonical plate back into the two inputs of the Fix editor. */
export function halvesOf(plate: string): { letters: string; digits: string } {
  const [first = '', second = ''] = plate.trim().split(/\s+/);
  return { letters: first, digits: toIndic(second) };
}

/** "ب ج د ١٢٣٤" back into its two halves for the register form's inputs. */
export function splitPlate(text: string): { letters: string; number: string } {
  const number = foldDigits(text).replace(/[^0-9]/g, '');
  const letters = text.replace(/[0-9٠-٩۰-۹]/g, '').replace(/\s+/g, ' ').trim();
  return { letters, number };
}

/* ---------- the day's traffic bars ---------- */

export const BAR_PX = 26;
export const hourLabel = (h: number) => `${String(h).padStart(2, '0')}:00`;

/** Bar heights scale to the busiest hour, so a bar is never taller than its
 *  share; three ticks under the bars: first, middle, last hour. */
export function trafficScale(traffic: W.TrafficHour[]) {
  const top = Math.max(1, ...traffic.map((h) => Math.max(h.entered, h.left)));
  const ticks = traffic.length === 0 ? []
    : [traffic[0], traffic[Math.floor((traffic.length - 1) / 2)], traffic[traffic.length - 1]]
      .map((h) => hourLabel(h.hour));
  return { top, ticks, px: (n: number) => Math.round((n / top) * BAR_PX) };
}
