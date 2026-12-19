import type { Translate } from '@/app/LanguageContext';
import { translate, type Language, type MessageKey } from '@/i18n';
import { kindLabel, placeLabel, whenText } from '@/app/incidentsView';
import { navFor } from '@/app/navigation';
import { dailyLink, weeklyLink } from '@/app/reportView';
import {
  SECTIONS, drawnCtx, focusPath, pageOf, pathWord, sectionsFor, settingsFor, type FocusKey, type SettingDef, type SettingValue, type SectionKey,
} from '@/app/settingsIndex';
import { rangeText } from '@/app/roomsView';
import type { Camera, DirectoryPerson, ToolId } from '@/types';
import type {
  Incident, PickupRow, ReportListItem, Room, SchoolProfile,
} from '@/services/wire';

/** What the Ctrl K search finds and where each result goes (spec 038, search
 *  everything, S-D1, S-D6, S-D8, S-D9). Pure functions of the lists the
 *  signed-in role is already allowed to read: nothing is invented, and an item
 *  the role cannot open is never built (not greyed out, not there).
 *
 *  Scoring follows the design: the title's first word starts with what was
 *  typed = 3, any word = 2, the title contains it = 1, the subtitle or the
 *  keywords contain it = 0.5, else it is dropped. Equal scores are broken by
 *  kind (KIND_ORDER). Typing is normalised first (case, Arabic diacritics and
 *  tatweel, alef forms, a leading "ال" on a word). */

/* ---------- kinds and groups ---------- */

export type ResultKind =
  | 'camera' | 'room' | 'staff' | 'child' | 'adult' | 'incident'
  | 'report' | 'day' | 'setting' | 'action' | 'page';

/** Equal scores are broken in this order. */
export const KIND_ORDER: ResultKind[] = [
  'page', 'report', 'day', 'camera', 'room', 'staff', 'child', 'adult', 'incident', 'action', 'setting',
];

/** The groups a typed search draws, in this order. Reports and days share one. */
export type SearchGroup =
  | 'cameras' | 'rooms' | 'staff' | 'children' | 'adults' | 'incidents'
  | 'reports' | 'actions' | 'settings' | 'pages';

export const GROUP_ORDER: SearchGroup[] = [
  'cameras', 'rooms', 'staff', 'children', 'adults', 'incidents', 'reports', 'actions', 'settings', 'pages',
];

/** Everything the list can show as a heading. */
export type ViewGroupId = 'best' | 'recent' | 'suggested' | SearchGroup;

export const GROUP_KEY: Record<ViewGroupId, MessageKey> = {
  best: 'v2.search.groupBest',
  recent: 'v2.search.groupRecent',
  suggested: 'v2.search.groupSuggested',
  cameras: 'v2.search.groupCameras',
  rooms: 'v2.search.groupRooms',
  staff: 'v2.search.groupStaff',
  children: 'v2.search.groupChildren',
  adults: 'v2.search.groupAdults',
  incidents: 'v2.search.groupIncidents',
  reports: 'v2.search.groupReports',
  actions: 'v2.search.groupActions',
  settings: 'v2.search.groupSettings',
  pages: 'v2.search.groupPages',
};

/** The fewest letters that search; a single letter matches too much to help. */
export const MIN_LETTERS = 2;

/** How many a group shows; the rest are counted as "N more". */
export const CAP: Record<SearchGroup, number> = {
  cameras: 3, rooms: 2, staff: 3, children: 3, adults: 3, incidents: 3,
  reports: 4, actions: 4, settings: 6, pages: 4,
};

/** What an empty box shows. */
export const RECENT_CAP = 3;

/* ---------- what is read, what comes out ---------- */

/** What one fetch brings back. `failed` groups could not be read (anything but
 *  a plain "not allowed", which leaves a group out without a word). The extra
 *  lists are optional so a fetch that does not read them yet still works. */
export interface SearchSource {
  rooms: Room[];
  people: DirectoryPerson[];
  /** A Teacher's only way to a child's name: today's pickup log. */
  pickups: PickupRow[];
  incidents: Incident[];
  failed: SearchGroup[];
  /** The roster the console already holds (no new call). */
  cameras?: Camera[];
  /** Report list, Manager only. */
  reports?: ReportListItem[];
  /** The nursery profile, for the current value of a setting. */
  profile?: SchoolProfile | null;
  /** The alert kinds the engine sent a rule for (Manager); null when unread. */
  alertKinds?: string[] | null;
  /** The website-link status was read (Manager). */
  websiteLoaded?: boolean;
  /** Today's pickup log was read, so a fact about today's doors may be stated. */
  pickupsRead?: boolean;
  /** When the daily and weekly reports are due, from the report list. */
  reportTimes?: { daily: string; weekly: string } | null;
}

/** Who is asking, and the facts that are not in a list. */
export interface SearchEnv {
  t: Translate;
  language: Language;
  admin: boolean;
  /** The nursery's own date (ISO), from the site. Empty until it is known:
   *  then no day or report is built. */
  today: string;
  dark: boolean;
  /** Pages the developer console has hidden (as `navFor` takes them). */
  hidden?: readonly string[];
  /** False while the roll-call state cannot be read: the header button is not
   *  drawn then, so "Start roll call" would ask nothing. Absent = known. */
  rollCallKnown?: boolean;
}

/** Where a choice goes. `intent` marks the two that are not a plain page. */
export interface Target {
  path: string;
  /** play: open the incident's clip. rollcall: open the confirm dialog. */
  intent?: 'play' | 'rollcall';
}

export type ActionId = 'add-camera' | 'add-child' | 'draw-room' | 'roll-call';

interface Common {
  /** Stable across fetches: Recent keeps these. */
  key: string;
  group: SearchGroup;
  title: string;
  subtitle: string;
  /** The small value chip at the row end, or null. */
  chip: string | null;
  /** Enter (and a click). */
  primary: Target;
  /** Ctrl or Cmd + Enter, when there is a second thing to do. */
  second: Target | null;
  /** Words besides the title that find it; only worth 0.5. */
  keywords: string;
  score: number;
}

type Detail =
  | { kind: 'camera'; camera: Camera; room: Room | null }
  | { kind: 'room'; room: Room; camera: Camera | null; stateText: string }
  | { kind: 'staff'; person: DirectoryPerson }
  | { kind: 'child'; person: DirectoryPerson | null; name: string; pickup: PickupRow | null }
  | { kind: 'adult'; person: DirectoryPerson }
  | { kind: 'incident'; incident: Incident }
  | { kind: 'report'; report: 'daily' | 'weekly'; from: string; to: string; item: ReportListItem | null; inProgress: boolean }
  | { kind: 'day'; what: 'incidents' | 'pickups'; from: string; to: string }
  | { kind: 'setting'; setting: SettingDef | null; section: SectionKey; value: SettingValue }
  | { kind: 'action'; action: ActionId }
  | { kind: 'page'; page: ToolId | 'home' };

export type SearchResult = Common & Detail;

/** One heading and its rows. `more` counts what the cap hid. */
export interface ViewGroup {
  id: ViewGroupId;
  items: SearchResult[];
  more: number;
}

export type SearchNote = 'blank' | 'minimum' | 'none' | 'noneLoaded' | null;

export interface SearchView {
  groups: ViewGroup[];
  /** Every shown row, in the order the arrows walk. */
  flat: SearchResult[];
  note: SearchNote;
  /** Lists that could not be read, drawn as "Could not search X." */
  failed: SearchGroup[];
}

/* ---------- words: normalising and scoring ---------- */

const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';

/** Case, Arabic marks, alef forms, Arabic digits, and the article "ال" at the
 *  start of a word, so "الكاميرات" and "كاميرات" are one thing. */
export function normalise(s: string): string {
  const flat = s
    .toLowerCase()
    .replace(/[ً-ٰٟۖ-ۭ]/g, '')
    .replace(/ـ/g, '')
    .replace(/[أإآٱ]/g, 'ا')
    .replace(/[’‘]/g, "'")
    .replace(/[٠-٩]/g, (d) => String(AR_DIGITS.indexOf(d)))
    .trim();
  return flat
    .split(/\s+/)
    .map((w) => (w.startsWith('ال') && w.length >= 4 ? w.slice(2) : w))
    .join(' ');
}

const wordsOf = (norm: string) => norm.split(/[^\p{L}\p{N}']+/u).filter(Boolean);

/** 3, 2, 1, 0.5 or 0, as in the design. `q` is already normalised. */
export function scoreOf(q: string, title: string, subtitle: string, keywords: string): number {
  const nt = normalise(title);
  const tw = wordsOf(nt);
  if (tw[0]?.startsWith(q) || nt.startsWith(q)) return 3;
  if (tw.some((w) => w.startsWith(q)) || nt.includes(` ${q}`)) return 2;
  if (nt.includes(q)) return 1;
  const rest = normalise(`${subtitle} ${keywords}`);
  if (rest.includes(q)) return 0.5;
  // Several words typed: each may land on a different word of the same item.
  const qw = wordsOf(q);
  if (qw.length > 1) {
    const all = wordsOf(`${nt} ${rest}`);
    if (qw.every((x) => all.some((w) => w.startsWith(x)))) return 0.5;
  }
  return 0;
}

/* ---------- days: names, dates, parsing ---------- */

type Lang = 'en' | 'ar';

// Sunday is 0, as in JavaScript. These are only the words a person may TYPE
// for a day or a month, in both languages, so a query in one language can be
// answered in the other. The names the screen shows are in i18n/v2/search.ts.
const WEEKDAY_WORDS: Record<Lang, string[]> = {
  en: ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'],
  ar: ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'],
};
const MONTH_WORDS: Record<Lang, string[]> = {
  en: ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'],
  ar: ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'],
};

const at = (iso: string) => new Date(`${iso}T00:00:00Z`);
const dow = (iso: string) => at(iso).getUTCDay();
const plus = (iso: string, days: number) => {
  const d = at(iso);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};
/** Whether the nursery works that day. `days` are the profile's working days
 *  (Python numbers, Monday is 0). Until the profile is read the design's
 *  Sunday to Thursday is used. A day that is not worked is never offered a
 *  daily report (its incidents can still be opened). */
export function isWorkingDay(iso: string, days?: readonly number[] | null): boolean {
  const py = (dow(iso) + 6) % 7;
  return days && days.length > 0 ? days.includes(py) : dow(iso) <= 4;
}
/** The weekday (Python numbers, Monday is 0) a working week starts on: the
 *  same rule as the engine's work_week_start. Null until the profile is read. */
export function workWeekStart(days?: readonly number[] | null): number | null {
  if (!days) return null;
  const work = new Set(days.map((d) => ((d % 7) + 7) % 7));
  if (work.size === 0 || work.size === 7) return 0;
  let best: [number, number] | null = null;
  for (const d of [...work].sort((a, b) => a - b)) {
    if (work.has((d + 6) % 7)) continue;
    let run = 0;
    let back = (d + 6) % 7;
    while (!work.has(back)) { run += 1; back = (back + 6) % 7; }
    const key: [number, number] = [-run, d];
    if (!best || key[0] < best[0] || (key[0] === best[0] && key[1] < best[1])) best = key;
  }
  return best ? best[1] : 0;
}
/** The first day of the working week that holds `iso`. Until the profile is
 *  read it is the Sunday. */
export function weekStart(iso: string, days?: readonly number[] | null): string {
  const start = workWeekStart(days);
  if (start === null) return plus(iso, -dow(iso));
  return plus(iso, -((((dow(iso) + 6) % 7) - start + 7) % 7));
}
/** How many days after the week's start its last working day falls. */
function lastWorkingOffset(days: readonly number[]): number {
  const start = workWeekStart(days) ?? 0;
  const work = new Set(days.map((d) => ((d % 7) + 7) % 7));
  let last = 0;
  for (const d of work) last = Math.max(last, (d - start + 7) % 7);
  return last;
}

const monthShort = (n: number, l: Language) => translate(l, `v2.search.mo${n}` as MessageKey);
/** "17 Dec" / "17 ديسمبر". */
export const dayMonth = (iso: string, l: Language) => `${Number(iso.slice(8))} ${monthShort(Number(iso.slice(5, 7)), l)}`;
export const weekdayName = (iso: string, l: Language) => translate(l, `v2.search.wd${dow(iso)}` as MessageKey);
/** "Thursday 17 Dec". */
export const dayFull = (iso: string, l: Language) => `${weekdayName(iso, l)} ${dayMonth(iso, l)}`;
/** "6–10 Dec", "29 Nov–3 Dec", or one date. */
export function dayRange(from: string, to: string, l: Language): string {
  if (from === to) return dayMonth(from, l);
  if (from.slice(0, 7) === to.slice(0, 7)) return `${Number(from.slice(8))}–${dayMonth(to, l)}`;
  return `${dayMonth(from, l)}–${dayMonth(to, l)}`;
}

function monthFromWord(word: string): number | null {
  if (/^[a-z]{3,}$/.test(word)) {
    const i = MONTH_WORDS.en.findIndex((m) => m.startsWith(word));
    return i < 0 ? null : i + 1;
  }
  const i = MONTH_WORDS.ar.findIndex((m) => normalise(m) === word);
  return i < 0 ? null : i + 1;
}

function weekdayFromWord(word: string): number | null {
  if (/^[a-z]{3,}$/.test(word)) {
    const i = WEEKDAY_WORDS.en.findIndex((d) => d.startsWith(word));
    return i < 0 ? null : i;
  }
  const i = WEEKDAY_WORDS.ar.findIndex((d) => normalise(d) === word);
  return i < 0 ? null : i;
}

/** The date a typed phrase names, never in the future, or null: a weekday name
 *  (the latest one, today counted), or "17 dec" / "dec 17" / "17 ديسمبر". Any
 *  day counts, Friday and Saturday too (their incidents can be read); only the
 *  daily report is limited to working days. `q` is already normalised. */
export function dateFromQuery(q: string, today: string): string | null {
  if (!today) return null;
  let found: string | null = null;
  const dm = /^(\d{1,2})\s*([^\d\s]+)$/.exec(q) ?? null;
  const md = /^([^\d\s]+)\s*(\d{1,2})$/.exec(q) ?? null;
  const parts = dm ? { day: Number(dm[1]), word: dm[2] } : md ? { day: Number(md[2]), word: md[1] } : null;
  if (parts) {
    const month = monthFromWord(parts.word);
    if (month === null) return null;
    // This year's date; a month still to come this year means last year's.
    const year = Number(today.slice(0, 4)) - (month > Number(today.slice(5, 7)) ? 1 : 0);
    const d = new Date(Date.UTC(year, month - 1, parts.day));
    if (d.getUTCMonth() === month - 1 && d.getUTCDate() === parts.day) {
      const iso = d.toISOString().slice(0, 10);
      if (iso <= today) found = iso;
    }
  } else if (/^[^\d\s]+$/.test(q)) {
    const wd = weekdayFromWord(q);
    if (wd !== null) found = plus(today, -((dow(today) - wd + 7) % 7));
  }
  return found;
}

/* ---------- building every item ---------- */

const q = (s: string) => encodeURIComponent(s);

const stateText = (room: Room, t: Translate): string => {
  switch (room.state) {
    case 'withTeacher':
      return t(room.teacherBy === 'model' ? 'v2.rooms.stateAdult'
        : room.teacherBy === 'face' ? 'v2.rooms.stateWith' : 'v2.rooms.stateWithNeutral');
    case 'alone': return t('v2.rooms.stateAloneBare');
    case 'cantConfirm': return t('v2.rooms.stateCant');
    case 'noOneSeen': return t('v2.rooms.stateNoOne');
    default: return t('v2.rooms.stateNotWatched');
  }
};

/** The developer console can hide the Cameras page; its pictures are then
 *  hidden here too, not only its sidebar entry. */
const camerasHidden = (env: SearchEnv) => (env.hidden ?? []).includes('cameras');

function cameraResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t } = env;
  if (camerasHidden(env)) return [];
  return (source.cameras ?? []).map((camera) => {
    const room = source.rooms.find((r) => r.cameraId === camera.id) ?? null;
    let sub = room ? t('v2.search.cameraRoom', { room: room.name }) : camera.area || t('v2.search.cameraWord');
    if (camera.switchedOff) sub = t('v2.search.cameraSwitchedOff', { place: sub });
    else if (camera.offline) sub = t('v2.search.cameraOffline', { place: sub });
    const live = !camera.offline && !camera.switchedOff;
    return {
      key: `camera:${camera.id}`, kind: 'camera', group: 'cameras', title: camera.name, subtitle: sub, chip: null,
      primary: { path: `/cameras?camera=${q(camera.id)}` },
      second: live && room ? { path: `/rooms?room=${q(room.id)}` } : null,
      keywords: `camera cam كاميرا ${camera.area ?? ''}`, score: 0, camera, room,
    } satisfies SearchResult;
  });
}

function roomResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t, language } = env;
  return source.rooms.map((room) => {
    const state = stateText(room, t);
    const range = rangeText(room.children, language);
    const count = !room.children ? null
      : room.children.hi === 1 ? t('v2.search.childOne')
        : t('v2.search.childrenN', { n: range ?? '' });
    const camera = camerasHidden(env) ? null
      : (source.cameras ?? []).find((c) => c.id === room.cameraId) ?? null;
    return {
      key: `room:${room.id}`, kind: 'room', group: 'rooms', title: room.name,
      subtitle: count ? t('v2.search.roomSub', { state, count }) : state, chip: null,
      primary: { path: `/rooms?room=${q(room.id)}` },
      second: camera ? { path: `/cameras?camera=${q(camera.id)}` } : null,
      keywords: 'room غرفة camera كاميرا', score: 0, room, camera, stateText: state,
    } satisfies SearchResult;
  });
}

function peopleResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t, admin } = env;
  const out: SearchResult[] = [];
  if (admin) {
    for (const p of source.people) {
      // The room they are filed in, or nothing: never the type word again
      // (the kind chip says it), never a made-up "authorised for" line.
      const sub = p.type === 'Adult' ? '' : p.group;
      if (p.type === 'Staff') {
        out.push({
          key: `staff:${p.id}`, kind: 'staff', group: 'staff', title: p.name, subtitle: sub, chip: null,
          primary: { path: `/attendance?person=${q(p.id)}` },
          second: { path: `/people?query=${q(p.name)}` },
          keywords: '', score: 0, person: p,
        });
      } else if (p.type === 'Child' || p.type === 'Student') {
        const pickup = source.pickups.find((r) => !r.childRemoved && r.childId === p.id) ?? null;
        out.push({
          key: `child:${p.id}`, kind: 'child', group: 'children', title: p.name, subtitle: sub, chip: null,
          primary: { path: `/people?query=${q(p.name)}` },
          second: pickup ? { path: `/pickup?pickup=${q(pickup.id)}` } : null,
          keywords: '', score: 0, person: p, name: p.name, pickup,
        });
      } else if (p.type === 'Adult') {
        out.push({
          key: `adult:${p.id}`, kind: 'adult', group: 'adults', title: p.name, subtitle: sub, chip: null,
          primary: { path: `/people?query=${q(p.name)}` }, second: null,
          keywords: '', score: 0, person: p,
        });
      }
    }
    return out;
  }
  // A Teacher finds a child only where the pickup door already named them
  // today. One result per child, linked to that day's row.
  const seen = new Set<string>();
  for (const row of source.pickups) {
    if (row.childRemoved || !row.childName) continue;
    const id = row.childId ?? row.childName;
    if (seen.has(id)) continue;
    seen.add(id);
    out.push({
      key: `child:${id}`, kind: 'child', group: 'children', title: row.childName,
      subtitle: t('v2.search.pickupToday'), chip: null,
      primary: { path: `/pickup?pickup=${q(row.id)}` }, second: null,
      keywords: '', score: 0, person: null, name: row.childName, pickup: row,
    });
  }
  return out;
}

function incidentResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t, language } = env;
  return source.incidents.map((incident) => {
    const path = `/incidents?incident=${q(incident.id)}`;
    return {
      key: `incident:${incident.id}`, kind: 'incident', group: 'incidents',
      title: `${kindLabel(t, incident.kind)} · ${placeLabel(t, incident)}`,
      subtitle: whenText(t, language, incident), chip: null,
      primary: { path }, second: incident.clip ? { path, intent: 'play' } : null,
      keywords: 'incident حادثة', score: 0, incident,
    } satisfies SearchResult;
  });
}

function settingResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t, language, admin, dark } = env;
  const profile = source.profile ?? null;
  // A result must open a visible row: only what Settings draws with what is
  // loaded is built (the alert rules, the website code, the profile rows).
  const drawn = drawnCtx(source);
  const sectionName = (key: SectionKey) => t(SECTIONS.find((s) => s.key === key)?.label ?? 'v2.settings.title');
  const chipOf = (v: SettingValue): string | null =>
    !v ? null : 'text' in v ? v.text : t(v.on ? 'v2.search.on' : 'v2.search.off');
  const out: SearchResult[] = [];
  for (const s of sectionsFor(admin, drawn)) {
    out.push({
      key: `setting:${s.key}`, kind: 'setting', group: 'settings', title: t(s.label),
      subtitle: t(pageOf(s.key) === '/account' ? 'v2.account.title' : pageOf(s.key) === '/system' ? 'health.title' : 'v2.settings.title'), chip: null,
      primary: { path: focusPath(s.key, s.key) }, second: null,
      keywords: s.synonyms, score: 0, setting: null, section: s.key, value: null,
    });
  }
  for (const s of settingsFor(admin, drawn)) {
    const value = s.value ? s.value(profile, dark, language, t) : null;
    out.push({
      key: `setting:${s.key}`, kind: 'setting', group: 'settings', title: t(s.label),
      subtitle: t(pathWord(s.section), { section: sectionName(s.section) }), chip: chipOf(value),
      primary: { path: focusPath(s.section, s.key as FocusKey) }, second: null,
      keywords: s.synonyms, score: 0, setting: s, section: s.section, value,
    });
  }
  return out;
}

const ACTIONS: { id: ActionId; admin: boolean; title: MessageKey; sub: MessageKey; path: string; intent?: 'rollcall'; keywords: string }[] = [
  { id: 'add-camera', admin: true, title: 'v2.search.actionAddCamera', sub: 'v2.search.actionAddCameraSub',
    path: '/system?focus=section-cameras', keywords: 'camera new connect كاميرا جديدة' },
  { id: 'add-child', admin: true, title: 'v2.search.actionAddChild', sub: 'v2.search.actionAddChildSub',
    path: '/people/enrol', keywords: 'child enrol new register طفل تسجيل جديد' },
  { id: 'draw-room', admin: true, title: 'v2.search.actionDrawRoom', sub: 'v2.search.actionDrawRoomSub',
    path: '/rooms?new=1', keywords: 'room new add floor غرفة جديدة' },
  { id: 'roll-call', admin: false, title: 'v2.search.actionRollCall', sub: 'v2.search.actionRollCallSub',
    path: '/', intent: 'rollcall', keywords: 'emergency headcount roll call طارئ تفقد' },
];

function actionResults(env: SearchEnv): SearchResult[] {
  const { t, admin } = env;
  // The roll-call confirm belongs to the header button, which is not drawn
  // while the roll-call state is unreadable: then there is nothing to ask.
  return ACTIONS.filter((a) => (admin || !a.admin)
    && (a.id !== 'roll-call' || env.rollCallKnown !== false)).map((a) => ({
    key: `action:${a.id}`, kind: 'action', group: 'actions', title: t(a.title), subtitle: t(a.sub), chip: null,
    primary: { path: a.path, intent: a.intent }, second: null,
    keywords: a.keywords, score: 0, action: a.id,
  } satisfies SearchResult));
}

/** Extra words that find a page besides its name. */
const PAGE_WORDS: Partial<Record<string, string>> = {
  // Alert-after is set per danger area, so it is found here, not in Settings.
  intrusion: 'alert after wait تنبيه بعد انتظار',
  pickup: 'collect arrivals door استلام',
};

function pageResults(env: SearchEnv): SearchResult[] {
  const { t, admin, hidden } = env;
  const pages: { page: ToolId | 'home'; path: string; title: string }[] = [
    { page: 'home', path: '/', title: t('nav.home') },
    ...navFor(admin ? 'admin' : 'it', hidden).map((n) => ({
      page: n.id, path: n.path, title: t(`nav.${n.id}.label` as MessageKey),
    })),
  ];
  return pages.map((p) => ({
    key: `page:${p.page}`, kind: 'page', group: 'pages', title: p.title, subtitle: t('v2.search.page'), chip: null,
    primary: { path: p.path }, second: null,
    keywords: PAGE_WORDS[p.page] ?? '', score: 0, page: p.page,
  } satisfies SearchResult));
}

/* days and reports */

function dayResult(env: SearchEnv, what: 'incidents' | 'pickups', from: string, to: string,
  title: string, score = 0): SearchResult {
  const { t, language, today } = env;
  const when = from === to ? dayFull(from, language) : dayRange(from, to, language);
  const path = what === 'pickups' ? '/pickup'
    : from === today && to === today ? '/incidents' : `/incidents?from=${from}&to=${to}`;
  return {
    key: what === 'pickups' ? `day:pickups:${from}` : `day:incidents:${from}:${to}`,
    kind: 'day', group: 'reports', title,
    subtitle: t(what === 'pickups' ? 'v2.search.daySubPickups' : 'v2.search.daySubIncidents', { when }),
    chip: null, primary: { path }, second: null,
    keywords: what === 'pickups' ? 'pickup log pickups collect استلام' : 'incidents day حوادث يوم',
    score, what, from, to,
  };
}

function reportResult(env: SearchEnv, report: 'daily' | 'weekly', from: string, to: string,
  item: ReportListItem | null, score = 0, days?: readonly number[] | null): SearchResult {
  const { t, language, today } = env;
  const inProgress = item ? !item.final : report === 'daily' && from === today;
  let title: string;
  let sub: string;
  if (report === 'daily') {
    const date = dayMonth(from, language);
    const when = from === today ? t('v2.search.whenToday', { date })
      : from === plus(today, -1) ? t('v2.search.whenYesterday', { date })
        : dayFull(from, language);
    title = t('v2.search.reportDaily', { when });
    sub = inProgress ? t('v2.search.reportInProgress') : weekdayName(from, language);
  } else {
    const last = plus(weekStart(today, days), -7);
    title = t('v2.search.reportWeekly', { range: dayRange(from, to, language) });
    const span = t('v2.search.spanTo', { from: weekdayName(from, language), to: weekdayName(to, language) });
    sub = inProgress ? t('v2.search.reportInProgress')
      : from === last ? t('v2.search.weeklyLast', { span })
        : from === plus(last, -7) ? t('v2.search.weeklyPrevious')
          : t('v2.search.weeklyPlain', { span });
  }
  return {
    key: `report:${report}:${from}`, kind: 'report', group: 'reports', title, subtitle: sub, chip: null,
    primary: { path: report === 'daily' ? dailyLink(from) : weeklyLink(from) }, second: null,
    keywords: 'report تقرير daily يومي weekly أسبوعي', score, report, from, to, item, inProgress,
  };
}

/** The days and reports that are always on offer, built from the site's date.
 *  Reports are the Manager's; a Teacher gets today's incidents and pickups. */
function dayAndReportResults(env: SearchEnv, source: SearchSource): SearchResult[] {
  const { t, admin, today } = env;
  if (!today) return [];
  const out: SearchResult[] = [
    dayResult(env, 'incidents', today, today, t('v2.search.dayToday')),
    dayResult(env, 'pickups', today, today, t('v2.search.dayPickups')),
  ];
  if (!admin) return out;
  const yesterday = plus(today, -1);
  const days = source.profile?.workingDays;
  // Incidents can be read for any day, worked or not.
  out.push(dayResult(env, 'incidents', yesterday, yesterday, t('v2.search.dayYesterday')));
  const mon = weekStart(today, days);
  // A week runs to the nursery's last working day (Sunday to Thursday only
  // until the profile says otherwise).
  const end = days ? lastWorkingOffset(days) : 4;
  out.push(dayResult(env, 'incidents', mon, today < plus(mon, end) ? today : plus(mon, end), t('v2.search.dayWeek')));
  const last = plus(mon, -7);
  out.push(dayResult(env, 'incidents', last, plus(last, end), t('v2.search.dayLastWeek')));

  // Reports: the engine's own list first (it knows which are final), then the
  // ones a Manager can open on demand. One of each kind and date.
  const reports = new Map<string, SearchResult>();
  const add = (r: SearchResult) => { if (!reports.has(r.key)) reports.set(r.key, r); };
  for (const item of source.reports ?? []) add(reportResult(env, item.kind, item.dateFrom, item.dateTo, item, 0, days));
  if (isWorkingDay(today, days)) add(reportResult(env, 'daily', today, today, null));
  if (isWorkingDay(yesterday, days)) add(reportResult(env, 'daily', yesterday, yesterday, null));
  // The engine only answers a week that starts on the nursery's own week
  // start, so nothing is built until the profile says what that is.
  if (days) {
    add(reportResult(env, 'weekly', last, plus(last, end), null, 0, days));
    add(reportResult(env, 'weekly', plus(last, -7), plus(last, -7 + end), null, 0, days));
  }
  return [...out, ...reports.values()];
}

/** The results a typed date adds (score 3): that day's incidents (any day up
 *  to today), and for the Manager the daily report when it is a working day. A
 *  Teacher gets only today. */
function dateResults(env: SearchEnv, source: SearchSource | null, nq: string): SearchResult[] {
  const date = dateFromQuery(nq, env.today);
  if (!date) return [];
  const { t, language, admin, today } = env;
  if (!admin && date !== today) return [];
  const out = [dayResult(env, 'incidents', date, date,
    t('v2.search.dayOn', { date: dayMonth(date, language) }), 3)];
  if (admin && isWorkingDay(date, source?.profile?.workingDays)) {
    // The engine's own listed report for that day, when there is one, so its
    // Final pill, reference and e-mail status are kept; only raised to the top.
    const listed = (source?.reports ?? []).find((x) => x.kind === 'daily' && x.dateFrom === date) ?? null;
    out.push(reportResult(env, 'daily', date, date, listed, 3));
  }
  return out;
}

/** Every item this role can open, unscored. A Teacher's list never holds an
 *  admin-only item: they are not built. */
export function catalogue(env: SearchEnv, source: SearchSource | null): SearchResult[] {
  const src: SearchSource = source ?? { rooms: [], people: [], pickups: [], incidents: [], failed: [] };
  return [
    ...cameraResults(env, src),
    ...roomResults(env, src),
    ...peopleResults(env, src),
    ...incidentResults(env, src),
    ...dayAndReportResults(env, src),
    ...actionResults(env),
    ...settingResults(env, src),
    ...pageResults(env),
  ];
}

/* ---------- the view ---------- */

const rank = (a: SearchResult, b: SearchResult) =>
  b.score - a.score || KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind);

function group(id: ViewGroupId, items: SearchResult[], cap = items.length): ViewGroup {
  return { id, items: items.slice(0, cap), more: Math.max(0, items.length - cap) };
}

const finish = (groups: ViewGroup[], note: SearchNote, failed: SearchGroup[]): SearchView =>
  ({ groups, flat: groups.flatMap((g) => g.items), note, failed });

/** What the list shows for what was typed. `recent` are the keys the person
 *  chose before (newest first), kept per role by the caller. */
export function searchView(
  env: SearchEnv,
  source: SearchSource | null,
  typed: string,
  recent: readonly string[] = [],
): SearchView {
  const all = catalogue(env, source);
  const needle = typed.trim();
  const failed = source ? GROUP_ORDER.filter((g) => source.failed.includes(g)) : [];

  if (needle.length === 0) {
    const byKey = new Map(all.map((r) => [r.key, r]));
    const pick = (keys: readonly string[]) => keys.map((k) => byKey.get(k)).filter((r): r is SearchResult => !!r);
    const { admin, today } = env;
    const suggested = today
      ? pick(admin
        ? [`day:incidents:${today}:${today}`, `report:daily:${plus(today, -1)}`]
        : [`day:incidents:${today}:${today}`, `day:pickups:${today}`])
      : [];
    const groups = [
      group('recent', pick(recent), RECENT_CAP),
      group('suggested', suggested),
      group('actions', all.filter((r) => r.kind === 'action'), CAP.actions),
    ].filter((g) => g.items.length > 0);
    return finish(groups, groups.length === 0 ? 'blank' : null, []);
  }
  if (needle.length < MIN_LETTERS) return finish([], 'minimum', []);

  const nq = normalise(needle);
  const scored = new Map<string, SearchResult>();
  for (const r of all) {
    const score = scoreOf(nq, r.title, r.subtitle, r.keywords);
    if (score > 0) scored.set(r.key, { ...r, score });
  }
  // A typed date or weekday adds results at the top; they replace the same day.
  for (const r of dateResults(env, source, nq)) scored.set(r.key, r);

  const ranked = [...scored.values()].sort(rank);
  const best = ranked[0];
  const groups: ViewGroup[] = [];
  if (best) groups.push(group('best', [best]));
  for (const id of GROUP_ORDER) {
    const items = ranked.filter((r) => r.group === id && r !== best);
    if (items.length > 0) groups.push(group(id, items, CAP[id]));
  }
  return finish(groups, ranked.length === 0 ? (failed.length > 0 ? 'noneLoaded' : 'none') : null, failed);
}
