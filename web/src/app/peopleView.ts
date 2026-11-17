import type { useT } from '@/app/LanguageContext';
import type { MessageKey } from '@/i18n';
import type { DirectoryPerson, GroupSummary } from '@/types';

/** What the People page decides, in one place for the console and the phone:
 *  who is shown, how they are counted, and the wording of the facts. No
 *  markup here. */

type T = ReturnType<typeof useT>;

/** The engine's group that holds everyone. A filter on it is no filter. */
export const EVERYONE = 'Everyone';

/** The design's chips: everyone, staff, visitors. A person of any other type
 *  the engine may still hold shows under All with their own type written out. */
export type TypeFilter = 'All' | 'Staff' | 'Visitor';

export function typeLabel(t: T, type: DirectoryPerson['type']): string {
  if (type === 'Staff') return t('v2.people.personStaff');
  if (type === 'Visitor') return t('v2.people.personVisitor');
  return t(`person.type.${type}` as MessageKey);
}

/** Real counts, from the rows the engine sent. */
export function countByType(people: DirectoryPerson[]): Record<TypeFilter, number> {
  const c: Record<TypeFilter, number> = { All: people.length, Staff: 0, Visitor: 0 };
  for (const p of people) {
    if (p.type === 'Staff') c.Staff += 1;
    else if (p.type === 'Visitor') c.Visitor += 1;
  }
  return c;
}

/** Type, then group (Everyone is no filter), then the name typed. */
export function filterPeople(
  people: DirectoryPerson[],
  { type, group, query }: { type: TypeFilter; group: string; query: string },
): DirectoryPerson[] {
  const q = query.trim().toLowerCase();
  return people.filter(
    (p) => (type === 'All' || p.type === type)
      && (!group || group === EVERYONE || p.group === group)
      && (!q || p.name.toLowerCase().includes(q)),
  );
}

/** What the cameras can do with this person: how many faces are on file, or
 *  plainly that there is none. */
export function photosText(p: DirectoryPerson, t: T): string {
  return p.photoOnFile
    ? t(p.photos === 1 ? 'v2.people.photosOne' : 'v2.people.photosN', { n: p.photos })
    : t('v2.people.noFace');
}

/** The figure with the days it rests on, or "no data": never a 0% for a
 *  period nothing was watching. `pct` is null when there is no figure. */
export function groupAttendance(g: GroupSummary, t: T): { pct: number | null; label: string } {
  const pct = g.attendance30d === null ? null : Math.round(g.attendance30d * 100);
  const label = g.recordedDays >= 30
    ? t('v2.people.attTerm')
    : g.recordedDays === 1
      ? t('v2.people.attOneDay')
      : t('v2.people.attDays', { n: g.recordedDays });
  return { pct, label };
}

export function groupOnSite(g: GroupSummary, t: T): string {
  return g.here === null
    ? t('v2.people.onSiteUnknown')
    : t('v2.people.onSiteToday', { n: g.here });
}
