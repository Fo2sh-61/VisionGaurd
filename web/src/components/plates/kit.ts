/** Small shared pieces of the one-page Car plates screen (console v2).
 *
 *  The page joins four engine reads the browser already has — the day's
 *  passes, the visits, the register and the gate reader — so a row, a tile and
 *  the car profile all say the same thing about the same car. Nothing here
 *  asks the engine for anything. */

import type { MessageKey } from '@/i18n';
import { foldDigits, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';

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
