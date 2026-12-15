/** What Home's three feature cards read, from endpoints that already exist.
 *
 *  Each loader says only what the engine said. When a figure cannot be stood
 *  behind it returns a reason (`kind: 'unavailable'`), never a zero: a card
 *  reading "0 not arrived" while nothing is recorded would read as "everyone
 *  is here". */

import { getVehiclePasses, getVehicleSummary } from './api';
import { get } from './http';
import type { AttendanceResult, CountResult, VehiclePass } from './wire';

export type Unavailable = { kind: 'unavailable'; why: 'notRecorded' | 'nobodyExpected' };

export interface AttendanceToday {
  kind: 'ok';
  expected: number;
  present: number;
  late: number;
  absent: number;
  /** Did not come, and a person has accounted for it. */
  excused: number;
}

/** Today's register. Not recorded (recognition off, no day yet)
 *  and nobody expected both come back as reasons, not as zeroes.
 *  `type` narrows it to one kind of person ("Staff" in the nursery console). */
export async function getAttendanceToday(
  today: string,
  type?: 'Student' | 'Staff' | 'Visitor',
): Promise<AttendanceToday | Unavailable> {
  const result = await get<AttendanceResult>('/attendance', {
    mode: 'group', subject: 'Everyone', date: today, type,
  });
  if (!result.recorded) return { kind: 'unavailable', why: 'notRecorded' };
  if (result.expected <= 0) return { kind: 'unavailable', why: 'nobodyExpected' };
  return {
    kind: 'ok',
    expected: result.expected,
    present: result.present,
    late: result.late,
    absent: result.absent,
    excused: result.excused,
  };
}

export interface PopulationNow {
  kind: 'ok';
  /** People counted, summed over the areas a camera measured. An upper bound. */
  total: number;
  /** Areas nobody is counting: the total leaves them out. */
  notCounted: string[];
  /** The busiest measured area. `pct` only when a capacity is set for it. */
  busiest: { name: string; count: number; pct: number | null } | null;
  /** Today's count per hour, for the line. Empty when there is no history. */
  hours: number[];
}

export interface NoCounting { kind: 'unavailable'; why: 'noCamera' }

export async function getPopulationNow(place: string): Promise<PopulationNow | NoCounting> {
  const [now, today] = await Promise.all([
    get<CountResult>('/count', { place, when: 'Right now' }),
    get<CountResult>('/count', { place, when: 'Today by hour' }).catch(() => null),
  ]);
  const live = now.areas.filter((a) => a.live);
  if (live.length === 0) return { kind: 'unavailable', why: 'noCamera' };

  const total = live.reduce((sum, a) => sum + a.count, 0);
  const withCap = live.filter((a) => a.capacity > 0 && a.count > 0);
  let busiest: PopulationNow['busiest'] = null;
  if (withCap.length > 0) {
    const top = withCap.reduce((a, b) => (b.count / b.capacity > a.count / a.capacity ? b : a));
    busiest = { name: top.name, count: top.count, pct: Math.round((top.count / top.capacity) * 100) };
  } else {
    const top = live.reduce((a, b) => (b.count > a.count ? b : a));
    if (top.count > 0) busiest = { name: top.name, count: top.count, pct: null };
  }
  return {
    kind: 'ok',
    total,
    notCounted: now.areas.filter((a) => !a.live).map((a) => a.name),
    busiest,
    hours: today ? today.bars.map((b) => b.value) : [],
  };
}

export interface GatesToday {
  entered: number | null;
  unknown: number | null;
  blacklist: number | null;
  /** The engine's own words for why the counts are absent. */
  reason: string | null;
  last: VehiclePass | null;
}

export async function getGatesToday(): Promise<GatesToday> {
  const [summary, passes] = await Promise.all([
    getVehicleSummary(),
    getVehiclePasses({ limit: 1 }).catch(() => [] as VehiclePass[]),
  ]);
  return {
    entered: summary.entered,
    unknown: summary.unknown,
    blacklist: summary.blacklist,
    reason: summary.reason,
    last: passes[0] ?? null,
  };
}
