import type { Translate } from '@/app/LanguageContext';
import { rollCallReceivedAt } from '@/services/wire';
import type { Instant, RollCall, RollMember } from '@/services/wire';

/** Pure helpers for the emergency roll call screen (spec 038, slice 4). */

export const instantMs = (i: Instant): number => Date.parse(i.utc);

/** "03:07" under an hour, else "1:03:07". Never negative: the browser's clock
 *  may be a little behind the engine's. */
export function clockText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, '0');
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${String(m).padStart(2, '0')}:${ss}`;
}

/** Seconds a call has run: to now while it runs, to its end once ended. */
/** The box's elapsed seconds at the reply, plus the time since the reply by
 *  this browser's clock. Never start-time vs this PC's clock: a skewed clock
 *  would show a wrong timer in an emergency. */
export function elapsedSeconds(call: RollCall, nowMs: number): number {
  if (call.endedAt) return Math.max(0, call.elapsedSeconds);
  const at = rollCallReceivedAt.get(call) ?? nowMs;
  return Math.max(0, call.elapsedSeconds + (nowMs - at) / 1000);
}

export const notOutOf = (call: RollCall): RollMember[] => call.members.filter((m) => !m.out);

/** Newest first. A member without a time goes last. */
export function outOf(call: RollCall): RollMember[] {
  const at = (m: RollMember) => (m.outAt ? instantMs(m.outAt) : 0);
  return call.members.filter((m) => m.out).sort((a, b) => at(b) - at(a));
}

export interface NotOutGroup { key: string; label: string; members: RollMember[] }

/** Children by their own room from People, then a Staff group. Never "where
 *  they are on camera": no camera names a child, and a name is never carried
 *  by tracking. */
export function groupNotOut(t: Translate, members: RollMember[]): NotOutGroup[] {
  const byName = (a: RollMember, b: RollMember) => a.name.localeCompare(b.name);
  const rooms = new Map<string, NotOutGroup>();
  const noRoom: RollMember[] = [];
  const staff: RollMember[] = [];
  for (const m of members) {
    if (m.kind === 'staff') { staff.push(m); continue; }
    if (!m.roomName) { noRoom.push(m); continue; }
    const key = `room:${m.roomId ?? m.roomName}`;
    const g = rooms.get(key) ?? { key, label: m.roomName, members: [] };
    g.members.push(m);
    rooms.set(key, g);
  }
  const out = [...rooms.values()].sort((a, b) => a.label.localeCompare(b.label));
  if (noRoom.length) out.push({ key: 'noroom', label: t('v2.rollcall.groupNoRoom'), members: noRoom });
  if (staff.length) out.push({ key: 'staff', label: t('v2.rollcall.groupStaff'), members: staff });
  for (const g of out) g.members.sort(byName);
  return out;
}

/** Which of the two door sentences to say. Exactly as the engine reports it:
 *  no door, reading off (with its reason), or reading on. */
export type DoorLine =
  | { kind: 'none' }
  | { kind: 'off'; reason: string | null }
  | { kind: 'on'; online: string[]; offline: string[] };

export function doorLine(call: RollCall): DoorLine {
  if (call.doors.length === 0) return { kind: 'none' };
  if (!call.reading) return { kind: 'off', reason: call.readingReason };
  return {
    kind: 'on',
    online: call.doors.filter((d) => d.online).map((d) => d.name),
    offline: call.doors.filter((d) => !d.online).map((d) => d.name),
  };
}
