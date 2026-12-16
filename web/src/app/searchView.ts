import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { kindLabel, placeLabel, whenText } from '@/app/incidentsView';
import { typeLabel } from '@/app/peopleView';
import type { DirectoryPerson } from '@/types';
import type { Incident, PickupRow, Room } from '@/services/wire';

/** What the Ctrl K search finds and where each result goes (spec 038 slice 5,
 *  contracts/insights-api.md section 11). Everything here is a pure function
 *  of the lists the signed-in role is already allowed to read: nothing is
 *  invented, and a group the role cannot read is simply not here. The groups
 *  are drawn in this order. */

export type SearchGroup = 'rooms' | 'staff' | 'children' | 'adults' | 'incidents' | 'pages';

export const GROUP_ORDER: SearchGroup[] = ['rooms', 'staff', 'children', 'adults', 'incidents', 'pages'];

export const GROUP_KEY: Record<SearchGroup, MessageKey> = {
  rooms: 'v2.search.groupRooms',
  staff: 'v2.search.groupStaff',
  children: 'v2.search.groupChildren',
  adults: 'v2.search.groupAdults',
  incidents: 'v2.search.groupIncidents',
  pages: 'v2.search.groupPages',
};

/** The fewest letters that search; a single letter matches too much to help. */
export const MIN_LETTERS = 2;
const CAP: Record<SearchGroup, number> = {
  rooms: 5, staff: 5, children: 5, adults: 5, incidents: 4, pages: 5,
};

/** What one fetch brings back. `failed` groups could not be read (anything but
 *  a plain "not allowed", which leaves a group out without a word). */
export interface SearchSource {
  rooms: Room[];
  people: DirectoryPerson[];
  /** A Teacher's only way to a child's name: today's pickup log. */
  pickups: PickupRow[];
  incidents: Incident[];
  failed: SearchGroup[];
}

export interface SearchResult {
  key: string;
  group: SearchGroup;
  title: string;
  context: string;
  path: string;
}

const norm = (s: string) => s.trim().toLowerCase();

interface PageEntry { path: string; label: MessageKey; admin: boolean; key: string }

/** The pages and the two report openers. A Teacher never receives a
 *  Manager-only page, by name or by keyword: they are not in the list. */
const PAGES: PageEntry[] = [
  { key: 'home', path: '/', label: 'nav.home', admin: false },
  { key: 'rooms', path: '/rooms', label: 'nav.rooms.label', admin: false },
  { key: 'incidents', path: '/incidents', label: 'nav.incidents.label', admin: false },
  { key: 'pickup', path: '/pickup', label: 'nav.pickup.label', admin: false },
  { key: 'insights', path: '/insights', label: 'nav.insights.label', admin: true },
  { key: 'attendance', path: '/attendance', label: 'nav.attendance.label', admin: true },
  { key: 'people', path: '/people', label: 'nav.people.label', admin: true },
  { key: 'settings', path: '/settings', label: 'v2.settings.title', admin: true },
  { key: 'settings-reports', path: '/settings#reports', label: 'v2.search.pageSettingsReports', admin: true },
  { key: 'weekly', path: '/report/weekly', label: 'v2.report.weeklyTitle', admin: true },
  { key: 'daily', path: '/report/daily', label: 'v2.report.dailyTitle', admin: true },
];

export function pagesFor(admin: boolean): PageEntry[] {
  return PAGES.filter((p) => admin || !p.admin);
}

const q = (s: string) => encodeURIComponent(s);

/** The results for what was typed. An empty list for fewer than MIN_LETTERS. */
export function searchResults(
  t: Translate,
  language: Language,
  admin: boolean,
  source: SearchSource | null,
  typed: string,
): SearchResult[] {
  const needle = norm(typed);
  if (needle.length < MIN_LETTERS) return [];
  const has = (...parts: string[]) => parts.some((p) => norm(p).includes(needle));
  const out: SearchResult[] = [];
  const take = (group: SearchGroup, items: SearchResult[]) =>
    out.push(...items.slice(0, CAP[group]));

  if (source) {
    take('rooms', source.rooms
      .filter((r) => has(r.name))
      .map((r) => ({
        key: `room:${r.id}`, group: 'rooms' as const, title: r.name,
        context: t('v2.search.room'), path: `/rooms?room=${q(r.id)}`,
      })));

    if (admin) {
      const person = (type: DirectoryPerson['type'][], group: SearchGroup, path: (p: DirectoryPerson) => string) =>
        take(group, source.people
          .filter((p) => type.includes(p.type) && has(p.name))
          .map((p) => ({
            key: `${group}:${p.id}`, group, title: p.name,
            context: p.sub || p.group || typeLabel(t, p.type), path: path(p),
          })));
      person(['Staff'], 'staff', (p) => `/attendance?person=${q(p.id)}`);
      person(['Child', 'Student'], 'children', (p) => `/people?query=${q(p.name)}`);
      person(['Adult'], 'adults', (p) => `/people?query=${q(p.name)}`);
    } else {
      // A Teacher finds a child only where the pickup door already named them
      // today. One result per child, linked to that day's row.
      const seen = new Set<string>();
      const kids: SearchResult[] = [];
      for (const row of source.pickups) {
        if (row.childRemoved || !row.childName || !has(row.childName)) continue;
        const id = row.childId ?? row.childName;
        if (seen.has(id)) continue;
        seen.add(id);
        kids.push({
          key: `children:${id}`, group: 'children', title: row.childName,
          context: t('v2.search.pickupToday'), path: `/pickup?pickup=${q(row.id)}`,
        });
      }
      take('children', kids);
    }

    take('incidents', source.incidents
      .filter((i) => has(kindLabel(t, i.kind), i.placeName))
      .map((i) => ({
        key: `incident:${i.id}`, group: 'incidents' as const,
        title: `${kindLabel(t, i.kind)} · ${placeLabel(t, i)}`,
        context: whenText(t, language, i), path: `/incidents?incident=${q(i.id)}`,
      })));
  }

  take('pages', pagesFor(admin)
    .filter((p) => has(t(p.label)))
    .map((p) => ({
      key: `page:${p.key}`, group: 'pages' as const, title: t(p.label),
      context: t('v2.search.page'), path: p.path,
    })));

  return out;
}
