/** Checks for the Ctrl K search (spec 038, search everything, S-D11).
 *
 *  Run with `npm run check:search`.
 *
 *  Pure functions only: the lists are built by hand, so nothing here talks to
 *  an engine. Covers what must never go wrong:
 *    - a Teacher is never given an admin-only item (not even by typing its name)
 *    - every setting anchor in the source has an index entry, and the reverse
 *    - dates and day names, English and Arabic
 *    - ranking, the 2-letter minimum, Arabic matching, caps, the failed-list note
 *
 *  Same shape as check-format.ts: there is no test runner in this app yet. */

import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { resolve } from 'node:path';
import { translate } from '../src/i18n';
import { PAGE_AVAILABLE, SearchPreview, buttonLabels, type PreviewCtx } from '../src/components/search/SearchPreview';
import { ar, en } from '../src/i18n/v2/search';
import type { Language } from '../src/i18n';
import {
  CAP, MIN_LETTERS, catalogue, workWeekStart, dateFromQuery, dayFull, dayMonth, normalise, scoreOf, searchView, weekdayName,
  type SearchEnv, type SearchResult, type SearchSource,
} from '../src/app/searchView';
import { recentKey } from '../src/app/useSearch';
import {
  SECTIONS, SETTINGS, drawnCtx, isDrawn, sectionsFor, settingsFor,
} from '../src/app/settingsIndex';

let pass = 0, fail = 0;
const eq = (name: string, got: unknown, want: unknown) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (ok) { pass++; } else { fail++; console.log(`FAIL ${name}\n  got  ${JSON.stringify(got)}\n  want ${JSON.stringify(want)}`); }
};

/* ---------- fixtures ---------- */

// 17 Dec 2026 is a Thursday: a working day, mid-week.
const TODAY = '2026-12-17';
const env = (language: Language, admin: boolean, today = TODAY): SearchEnv => ({
  // translate() wraps every filled-in value in bidi isolates; strip them to compare words.
  t: ((k: string, a?: Record<string, string | number>) =>
    translate(language, k as never, a).replace(/[\u2066-\u2069]/g, '')) as never,
  language, admin, today, dark: true,
});

const at = (utc: string) => ({ utc, tzOffsetMinutes: 120 });
const camera = (id: string, name: string, extra: object = {}) =>
  ({ id, name, status: '', ...extra }) as never;
const room = (id: string, name: string, cameraId: string, extra: object = {}) =>
  ({ id, name, cameraId, places: 12, state: 'withTeacher', teacherBy: 'face', children: { lo: 9, hi: 10 }, ...extra }) as never;
const person = (id: string, name: string, type: string, sub = '') =>
  ({ id, name, type, sub, group: '', photoOnFile: true, photos: 5 }) as never;
const incident = (id: string, kind: string, placeName: string, extra: object = {}) =>
  ({
    id, kind, status: 'open', raisedAt: at('2026-12-17T08:42:00Z'), endedAt: null, placeKind: 'area',
    placeId: null, placeName, acknowledged: null, note: null, clip: null, clipReason: null,
    pickupId: null, rollcallId: null, ...extra,
  }) as never;
const pickup = (id: string, childId: string, childName: string) =>
  ({ id, kind: 'arrival', at: at('2026-12-17T07:40:00Z'), cameraId: 'c1', childId, childName, childRemoved: false }) as never;
const report = (kind: string, dateFrom: string, dateTo: string, final: boolean) =>
  ({ kind, dateFrom, dateTo, ref: 'x', final, readyAt: null, notice: null, noticeAt: null }) as never;

const profile = {
  name: 'Little Stars', hoursFrom: '07:30', hoursTo: '16:00', termFrom: '2026-09-01', termTo: '2027-06-30',
  workingDays: [6, 0, 1, 2, 3], lateCutoff: '08:15', quietOn: true, quietFrom: '21:00', quietTo: '07:00',
  repeatMinutes: 10, dailyReportTime: '16:30', weeklyReportTime: '07:30', clipRetentionDays: 30,
  timezone: 'Africa/Cairo',
} as never;

const full = (extra: Partial<SearchSource> = {}): SearchSource => ({
  rooms: [room('r1', 'Toddlers A', 'c1'), room('r2', 'Babies room', 'c2')],
  people: [
    person('s1', 'Rasha Mahmoud', 'Staff', 'Toddlers A'),
    person('k1', 'Yusuf Adel', 'Child', 'Toddlers A'),
    person('a1', 'Hana Ali', 'Adult', 'Mother'),
  ],
  pickups: [pickup('p1', 'k1', 'Yusuf Adel'), pickup('p2', 'k2', 'Layla Hassan')],
  incidents: [incident('i1', 'danger', 'Kitchen'), incident('i2', 'alone', 'Toddlers B')],
  failed: [],
  cameras: [camera('c1', 'Toddlers A camera', { area: 'Toddlers A' }), camera('c2', 'Pickup door', { area: 'Door', offline: true })],
  reports: [report('weekly', '2026-12-06', '2026-12-10', true)],
  profile,
  // What the Settings page needs loaded before it draws the alert rules and
  // the website code.
  alertKinds: ['roomAlone', 'roomUnconfirmed', 'roomRatio', 'intrusion', 'pickupNotAllowed', 'pickupNotSure', 'camera', 'attendance', 'report'],
  websiteLoaded: true,
  pickupsRead: true,
  ...extra,
});

const keysOf = (r: SearchResult[]) => r.map((x) => x.key);
const view = (language: Language, admin: boolean, typed: string, source: SearchSource | null = full(), recent: string[] = []) =>
  searchView(env(language, admin), source, typed, recent);
const found = (language: Language, admin: boolean, typed: string, source: SearchSource | null = full()) =>
  keysOf(view(language, admin, typed, source).flat);

/* ---------- a Teacher never gets an admin item ---------- */

{
  const teacher = catalogue(env('en', false), full());
  const manager = catalogue(env('en', true), full());
  const kinds = new Set(teacher.map((r) => r.kind));
  for (const k of ['staff', 'adult', 'report'] as const) eq(`Teacher catalogue has no ${k}`, kinds.has(k), false);
  eq('Manager catalogue has staff, adults and reports',
    ['staff', 'adult', 'report'].every((k) => manager.some((r) => r.kind === k)), true);

  const settingKeys = teacher.filter((r) => r.kind === 'setting').map((r) => r.key).sort();
  eq('Teacher settings: Appearance, Dark mode and Language only',
    settingKeys, ['setting:dark-mode', 'setting:language', 'setting:section-appearance']);
  eq('Teacher actions: roll call only', teacher.filter((r) => r.kind === 'action').map((r) => r.key), ['action:roll-call']);
  eq('Teacher pages: the Manager-only ones are absent',
    ['attendance', 'people', 'insights', 'system', 'settings'].some((p) => teacher.some((r) => r.key === `page:${p}`)), false);
  eq('Teacher pages include Danger areas and Cameras',
    ['intrusion', 'cameras', 'home'].every((p) => teacher.some((r) => r.key === `page:${p}`)), true);
  eq('Teacher days: today only',
    teacher.filter((r) => r.kind === 'day').map((r) => r.key), [`day:incidents:${TODAY}:${TODAY}`, `day:pickups:${TODAY}`]);
  eq('Teacher child comes from the pickup log, with no People link',
    teacher.filter((r) => r.kind === 'child').map((r) => r.primary.path), ['/pickup?pickup=p1', '/pickup?pickup=p2']);
  eq('Teacher gets no second choice on a child', teacher.filter((r) => r.kind === 'child').every((r) => r.second === null), true);

  // Type the name of every admin-only item: a Teacher must never see it.
  const adminOnly = manager.filter((m) => !teacher.some((t) => t.key === m.key));
  const leaks: string[] = [];
  for (const language of ['en', 'ar'] as const) {
    const m = catalogue(env(language, true), full());
    for (const item of m.filter((x) => adminOnly.some((a) => a.key === x.key))) {
      const got = found(language, false, item.title);
      if (got.some((k) => adminOnly.some((a) => a.key === k))) leaks.push(`${language}:${item.title}`);
    }
  }
  eq('typing an admin-only title never shows it to a Teacher', leaks, []);
  eq('empty box: Teacher sees only the roll-call action',
    view('en', false, '').groups.find((g) => g.id === 'actions')?.items.map((r) => r.key), ['action:roll-call']);
  eq('empty box: Manager sees four actions',
    view('en', true, '').groups.find((g) => g.id === 'actions')?.items.length, 4);
  eq('a Teacher cannot reach a Manager setting by typing "time zone"',
    found('en', false, 'time zone').some((k) => k.startsWith('setting:time-zone')), false);
  eq('settingsFor(false) is the Appearance rows', settingsFor(false).map((s) => s.key), ['dark-mode', 'language']);
}

/* ---------- every anchor has an entry, and every entry an anchor ---------- */

{
  const files = ['pages/Settings.tsx', 'pages/Account.tsx', 'components/AlertSettings.tsx', 'components/AiAnalysis.tsx', 'components/WebsiteLinkCard.tsx',
    'pages/SystemHealth.tsx', 'components/RemoteAccessCard.tsx', 'components/ParentsSettings.tsx'];
  const sources = files.map((f) => readFileSync(resolve(process.cwd(), 'src', f), 'utf8'));
  const text = sources.join('\n');
  const known = new Set<string>([...SETTINGS.map((s) => s.key), ...SECTIONS.map((s) => s.key)]);

  // Only an anchor that really reaches an `id={settingId(...)}` counts as drawn.
  // A key that merely sits in a table is counted when the line that puts that
  // table on the page is there: take that line out and the key is not drawn.
  const drawn = new Set<string>();
  for (const m of text.matchAll(/settingId\(\s*['"]([^'"]+)['"]\s*\)/g)) drawn.add(m[1]);
  // <Section anchor="x"> reaches the page through settingId(anchor).
  if (/settingId\(anchor\b/.test(text)) {
    for (const m of text.matchAll(/\banchor=\s*['"]([^'"]+)['"]/g)) drawn.add(m[1]);
  }
  // Settings.tsx: ROW_ID values reach the page through settingId(ROW_ID[row.key]).
  const rowId = /const ROW_ID = \{([^}]*)\}/.exec(text);
  if (rowId && /settingId\(\s*ROW_ID\[/.test(text)) {
    for (const m of rowId[1].matchAll(/:\s*['"]([^'"]+)['"]/g)) drawn.add(m[1]);
  }
  // AlertSettings.tsx: ROW_PLAN anchors reach it through settingId(plan.anchor).
  const plan = [...text.matchAll(/\{\s*id:\s*'([A-Za-z]+)',\s*anchor:\s*'([a-z0-9-]+)'(?:,\s*kind:\s*'([A-Za-z]+)')?/g)];
  if (/settingId\(\s*plan\.anchor\s*\)/.test(text)) for (const m of plan) drawn.add(m[2]);
  // Settings.tsx: the report rows' third-from-last tuple member, via settingId(anchor).
  if (/\.map\(\(\[id, label, sub, time, field, anchor\]\)/.test(text) && /settingId\(anchor\)/.test(text)) {
    for (const m of text.matchAll(/\[\s*'(?:daily|weekly)',[^\]]*?,\s*'([a-z][a-z0-9-]+)'\s*\]/g)) drawn.add(m[1]);
  }

  eq('anchors the pages draw that the index does not list', [...drawn].filter((k) => !known.has(k)), []);
  eq('index entries no page draws an anchor for', [...known].filter((k) => !drawn.has(k)), []);
  eq('no duplicate keys in the index', new Set(known).size, SETTINGS.length + SECTIONS.length);
  eq('every row sits in a known section',
    SETTINGS.every((s) => SECTIONS.some((x) => x.key === s.section)), true);
  eq('the alert rules were found in the page source', plan.length >= 10, true);

  // Honest about what is drawn: the rows that Settings only draws with data
  // are not searchable until that data is here.
  const none = drawnCtx(null);
  eq('nothing loaded: only these rows are drawn',
    SETTINGS.filter((s) => isDrawn(s, none)).map((s) => s.key).sort(), ['alert-unknown', 'dark-mode', 'language']);
  eq('nothing loaded: only these sections are drawn',
    SECTIONS.filter((s) => isDrawn(s, none)).map((s) => s.key).sort(),
    ['section-ai', 'section-alerts', 'section-appearance', 'section-cameras', 'section-parents', 'section-profile',
      'section-recipients', 'section-remote', 'section-reports', 'section-website']);
  eq('the profile read: its rows and the two cards that need it appear',
    SETTINGS.filter((s) => isDrawn(s, drawnCtx({ profile }))).map((s) => s.key).sort(),
    ['alert-unknown', 'clip-retention', 'daily-report-time', 'dark-mode', 'hours', 'language', 'late-cutoff',
      'nursery-name', 'quiet-hours', 'repeat-alert', 'report-email', 'term', 'time-zone', 'weekly-report-time', 'working-days']);
  eq('the profile read: the delivery and recording cards appear',
    sectionsFor(true, drawnCtx({ profile })).map((s) => s.key).includes('section-delivery')
      && sectionsFor(true, drawnCtx({ profile })).map((s) => s.key).includes('section-recording'), true);
  eq('the website code needs the website link read',
    [isDrawn(SETTINGS.find((s) => s.key === 'website-code')!, none),
      isDrawn(SETTINGS.find((s) => s.key === 'website-code')!, drawnCtx({ websiteLoaded: true }))], [false, true]);
  // Each alert rule is drawn only when the engine sent that kind.
  const badRules: string[] = [];
  for (const m of plan) {
    const def = SETTINGS.find((s) => s.key === m[2]);
    if (!def) continue;
    const kind = m[3];
    const without = isDrawn(def, drawnCtx({ alertKinds: [] }));
    const withIt = isDrawn(def, drawnCtx({ alertKinds: kind ? [kind] : [] }));
    if (kind ? (without || !withIt) : (!without || !withIt)) badRules.push(m[2]);
  }
  eq('alert rules: drawn exactly when the engine sent their kind', badRules, []);
  eq('a settings search finds no alert rule the engine did not send',
    found('en', true, 'alone children', full({ alertKinds: [] })).includes('setting:alert-alone'), false);
  eq('and finds it when it did', found('en', true, 'alone children').includes('setting:alert-alone'), true);
  eq('no profile, no profile rows in a search',
    found('en', true, 'hours', full({ profile: null })).includes('setting:hours'), false);
  eq('no website read, no website code in a search',
    found('en', true, 'website code', full({ websiteLoaded: false })).includes('setting:website-code'), false);
}

/* ---------- pages the developer console hid, and the roll-call button ---------- */

{
  const hidden = (list: string[]) =>
    catalogue({ ...env('en', true), hidden: list }, full()).filter((r) => r.kind === 'page').map((r) => r.key);
  eq('a hidden page is not in the catalogue', ['zones', 'cameras', 'health'].map((h) => hidden([h]).length),
    [hidden([]).length - 1, hidden([]).length - 1, hidden([]).length - 1]);
  eq('hiding Danger areas drops that page only', hidden(['zones']).includes('page:intrusion'), false);
  eq('hiding Cameras drops that page', hidden(['cameras']).includes('page:cameras'), false);
  eq('hiding System health drops that page', hidden(['health']).includes('page:system'), false);
  eq('typing the name of a hidden page finds no page',
    searchView({ ...env('en', true), hidden: ['cameras'] }, full(), 'cameras').flat.some((r) => r.key === 'page:cameras'), false);
  const roll = (known?: boolean) =>
    catalogue({ ...env('en', false), rollCallKnown: known }, full()).some((r) => r.key === 'action:roll-call');
  eq('roll call is offered when its state is known (or not said)', [roll(true), roll(undefined)], [true, true]);
  eq('roll call is not offered while its state is unreadable', roll(false), false);
}

/* ---------- dates and day names ---------- */

{
  const dayKeys = (language: Language, admin: boolean, typed: string) =>
    found(language, admin, typed).filter((k) => /^(day|report):/.test(k));

  eq('"17 dec" gives the day and the daily report first', dayKeys('en', true, '17 dec').slice(0, 2),
    ['report:daily:2026-12-17', 'day:incidents:2026-12-17:2026-12-17']);
  eq('"17 december" and "dec 17" are the same', dateFromQuery(normalise('17 december'), TODAY), '2026-12-17');
  eq('"dec 17"', dateFromQuery(normalise('dec 17'), TODAY), '2026-12-17');
  eq('"17 ديسمبر"', dateFromQuery(normalise('17 ديسمبر'), TODAY), '2026-12-17');
  eq('Arabic digits: "١٦ ديسمبر"', dateFromQuery(normalise('١٦ ديسمبر'), TODAY), '2026-12-16');
  eq('Arabic query gives the same results', dayKeys('ar', true, '17 ديسمبر').slice(0, 2),
    ['report:daily:2026-12-17', 'day:incidents:2026-12-17:2026-12-17']);
  eq('"16 dec" (Wednesday)', dateFromQuery('16 dec', TODAY), '2026-12-16');
  eq('a Friday is a day too', dateFromQuery('11 dec', TODAY), '2026-12-11');
  eq('a Saturday is a day too', dateFromQuery('12 dec', TODAY), '2026-12-12');
  eq('a typed Friday gives the day, and no daily report', dayKeys('en', true, '11 dec'), ['day:incidents:2026-12-11:2026-12-11']);
  eq('a typed Saturday gives the day (Arabic), and no daily report', dayKeys('ar', true, '12 ديسمبر'), ['day:incidents:2026-12-12:2026-12-12']);
  eq('a Teacher gets no earlier day, Friday or not', dayKeys('en', false, '11 dec'), []);
  eq('a future date is nothing', dateFromQuery('18 dec', TODAY), null);
  eq('"31 nov" does not exist', dateFromQuery('31 nov', TODAY), null);
  eq('a later day of this month is still ahead', dateFromQuery('20 dec', '2026-12-17'), null);
  eq('a month still to come means last year', dateFromQuery('17 dec', '2027-01-05'), '2026-12-17');
  eq('an earlier day of this month is this year', dateFromQuery('3 jan', '2027-01-05'), '2027-01-03');
  eq('weekday name (English)', dateFromQuery('wednesday', TODAY), '2026-12-16');
  eq('weekday short', dateFromQuery('wed', TODAY), '2026-12-16');
  eq('weekday name today', dateFromQuery('thursday', TODAY), TODAY);
  eq('weekday name (Arabic, with the article)', dateFromQuery(normalise('الأربعاء'), TODAY), '2026-12-16');
  eq('weekday name (Arabic)', dateFromQuery(normalise('الخميس'), TODAY), TODAY);
  eq('Sunday is the latest Sunday', dateFromQuery('sunday', TODAY), '2026-12-13');
  eq('Friday is the latest Friday', dateFromQuery('friday', TODAY), '2026-12-11');
  eq('the day names the screen shows', [dayFull(TODAY, 'en'), dayFull(TODAY, 'ar'), dayMonth('2026-12-03', 'en'), weekdayName('2026-12-12', 'ar')],
    ['Thursday 17 Dec', 'الخميس 17 ديسمبر', '3 Dec', 'السبت']);
  eq('no site date gives nothing', dateFromQuery('17 dec', ''), null);
  eq('Teacher: "16 dec" gives nothing', dayKeys('en', false, '16 dec'), []);
  eq('Teacher: "17 dec" gives today\'s incidents first and no report', dayKeys('en', false, '17 dec')[0],
    'day:incidents:2026-12-17:2026-12-17');

  const t17 = view('en', true, '17 dec').flat;
  eq('title of the day (en)', t17.find((r) => r.kind === 'day')?.title, 'Incidents on 17 Dec');
  eq('subtitle of the day (en)', t17.find((r) => r.kind === 'day')?.subtitle, 'Incidents · Thursday 17 Dec');
  eq('title of the report (en)', t17.find((r) => r.kind === 'report')?.title, 'Daily report · Today, 17 Dec');
  eq('the daily report opens its date', t17.find((r) => r.kind === 'report')?.primary.path, '/report/daily?date=2026-12-17');
  const a17 = view('ar', true, '17 ديسمبر').flat;
  eq('title of the day (ar)', a17.find((r) => r.kind === 'day')?.title, 'حوادث 17 ديسمبر');
  eq('title of the report (ar)', a17.find((r) => r.kind === 'report')?.title, 'التقرير اليومي · اليوم، 17 ديسمبر');
  eq('the parsed day is ranked first', t17[0]?.score, 3);

  // today, yesterday, weekly report: found by their titles.
  eq('"yesterday" finds yesterday\'s incidents', dayKeys('en', true, 'yesterday')[0], 'day:incidents:2026-12-16:2026-12-16');
  eq('"today" finds today\'s incidents and pickups (Teacher)', dayKeys('en', false, 'today'),
    [`day:incidents:${TODAY}:${TODAY}`, `day:pickups:${TODAY}`]);
  eq('"أمس" finds yesterday (Arabic)', dayKeys('ar', true, 'أمس').includes('day:incidents:2026-12-16:2026-12-16'), true);
  eq('"اليوم" finds today (Arabic)', dayKeys('ar', true, 'اليوم').includes(`day:incidents:${TODAY}:${TODAY}`), true);
  const weekly = view('en', true, 'weekly report').flat.filter((r) => r.kind === 'report');
  eq('"weekly report" lists last week first', weekly[0]?.key, 'report:weekly:2026-12-06');
  eq('weekly report title', weekly[0]?.title, 'Weekly report · 6–10 Dec');
  eq('weekly report subtitle', weekly[0]?.subtitle, 'Last week · Sunday to Thursday');
  eq('weekly report opens its Sunday', weekly[0]?.primary.path, '/report/weekly?from=2026-12-06');
  eq('the previous week crosses a month', weekly.find((r) => r.key === 'report:weekly:2026-11-29')?.title, 'Weekly report · 29 Nov–3 Dec');
  eq('weekly report in Arabic', view('ar', true, 'التقرير الأسبوعي').flat.find((r) => r.kind === 'report')?.title, 'التقرير الأسبوعي · 6–10 ديسمبر');
  eq('a Teacher gets no report by typing "report"', found('en', false, 'report').some((k) => k.startsWith('report:')), false);
  eq('the engine\'s list shows a report that is not final as in progress',
    view('en', true, 'weekly report', full({ reports: [report('weekly', '2026-12-13', '2026-12-17', false)] }))
      .flat.find((r) => r.key === 'report:weekly:2026-12-13')?.subtitle, 'In progress');
  eq('days are not built without the site date',
    catalogue(env('en', true, ''), full()).some((r) => r.kind === 'day' || r.kind === 'report'), false);
}

/* ---------- ranking, minimum, matching ---------- */

{
  eq('MIN_LETTERS is 2', MIN_LETTERS, 2);
  const one = view('en', true, 'c');
  eq('one letter: a note and no rows', [one.note, one.flat.length], ['minimum', 0]);
  eq('two letters search', view('en', true, 'ca').flat.length > 0, true);
  eq('spaces do not count as letters', view('en', true, ' c ').note, 'minimum');

  eq('first word 3', scoreOf('pick', 'Pickup log', '', ''), 3);
  eq('any word 2', scoreOf('log', 'Pickup log', '', ''), 2);
  eq('contains 1', scoreOf('kup', 'Pickup log', '', ''), 1);
  eq('subtitle or keywords 0.5', scoreOf('page', 'Pickup log', 'Page', ''), 0.5);
  eq('keywords 0.5', scoreOf('emergency', 'Start roll call', '', 'emergency headcount'), 0.5);
  eq('no match 0', scoreOf('zzz', 'Pickup log', 'Page', 'x'), 0);
  eq('case is ignored', scoreOf(normalise('PICK'), 'pickup log', '', ''), 3);
  eq('a phrase starts a title', scoreOf('pickup l', 'Pickup log', '', ''), 3);

  const v = view('en', true, 'pickup');
  eq('Best match is first and single', [v.groups[0].id, v.groups[0].items.length], ['best', 1]);
  eq('Best match is the Pickup page', v.groups[0].items[0].key, 'page:pickup');
  eq('the best item is not repeated in its own group',
    v.flat.filter((r) => r.key === v.groups[0].items[0].key).length, 1);
  // Equal scores go by kind: a page before a camera before a room.
  const tie = searchView(env('en', true), {
    ...full(), rooms: [room('r9', 'Zed room', 'c9')], cameras: [camera('c9', 'Zed camera')],
  }, 'zed');
  eq('ties: camera before room', tie.flat.map((r) => r.kind), ['camera', 'room']);
  eq('Best match in a tie is the earlier kind', tie.groups[0].items[0].kind, 'camera');
  // Higher score beats earlier kind.
  const mix = searchView(env('en', true), {
    ...full(), rooms: [room('r9', 'Music room', 'c9')], cameras: [camera('c9', 'The music corner')],
  }, 'music');
  eq('score beats kind order', mix.groups[0].items[0].kind, 'room');

  // Arabic.
  const arabic = (typed: string) => view('ar', true, typed).flat.map((r) => r.key);
  eq('"كام" finds the cameras', arabic('كام').includes('camera:c1') && arabic('كام').includes('camera:c2'), true);
  eq('"كام" finds the Cameras page', arabic('كام').includes('page:cameras'), true);
  eq('"الغرف" finds the Rooms page (article)', arabic('الغرف').includes('page:rooms'), true);
  eq('"غرف" finds the Rooms page', arabic('غرف').includes('page:rooms'), true);
  eq('diacritics are ignored', arabic('غُرَف').includes('page:rooms'), true);
  eq('tatweel is ignored', arabic('غـرف').includes('page:rooms'), true);
  eq('alef forms: "احد" finds a "أحد" title', scoreOf(normalise('احد'), 'أحد', '', ''), 3);
  eq('normalise strips the article per word', normalise('الكاميرات الغرف'), 'كاميرات غرف');
  eq('normalise leaves a short "ال" word alone', normalise('الم'), 'الم');
  eq('normalise: curly apostrophe', normalise('Today’s'), "today's");
  eq('"حوادث" finds incidents in Arabic', arabic('حوادث').includes('page:incidents'), true);
  eq('Arabic names match', view('ar', true, 'rasha').flat.map((r) => r.key), ['staff:s1']);
  eq('"طارئ" finds the roll call', arabic('طارئ').includes('action:roll-call'), true);

  // Values and paths.
  const dark = view('en', true, 'dark').flat.find((r) => r.key === 'setting:dark-mode');
  eq('Dark mode shows the live state', dark?.chip, 'On');
  eq('a setting opens with ?focus=', dark?.primary.path, '/account?focus=dark-mode');
  eq('Dark mode subtitle', dark?.subtitle, 'My account › Appearance & language');
  eq('Language chip', view('ar', true, 'لغة').flat.find((r) => r.key === 'setting:language')?.chip, 'العربية');
  eq('a section has no chip', view('en', true, 'appearance').flat.find((r) => r.key === 'setting:section-appearance')?.chip, null);
  eq('"alert after" opens Danger areas, not a Settings row',
    found('en', true, 'alert after').includes('page:intrusion'), true);
  eq('a row the engine does not send is not found',
    found('en', true, 'arrival window').includes('setting:arrival-window'), false);
  eq('the same row is found when it is sent',
    found('en', true, 'arrival window', full({ profile: { ...(profile as object), arrivalWindow: { from: '07:30', to: '09:00' } } as never }))
      .includes('setting:arrival-window'), true);
  eq('actions open where the design says',
    Object.fromEntries(catalogue(env('en', true), full()).filter((r) => r.kind === 'action').map((r) => [r.key, r.primary])),
    { 'action:add-camera': { path: '/system?focus=section-cameras' }, 'action:add-child': { path: '/people/enrol' },
      'action:draw-room': { path: '/rooms?new=1' }, 'action:roll-call': { path: '/', intent: 'rollcall' } });
  eq('a camera in a room says so', catalogue(env('en', true), full()).find((r) => r.key === 'camera:c1')?.subtitle, 'Room · Toddlers A');
  eq('an offline camera says so', catalogue(env('en', true), full()).find((r) => r.key === 'camera:c2')?.subtitle, 'Room · Babies room · offline');
  eq('camera, online and in a room: second is the room',
    catalogue(env('en', true), full()).find((r) => r.key === 'camera:c1')?.second, { path: '/rooms?room=r1' });
  eq('camera offline: no second', catalogue(env('en', true), full()).find((r) => r.key === 'camera:c2')?.second, null);
  eq('room subtitle: state and range', catalogue(env('en', true), full()).find((r) => r.key === 'room:r1')?.subtitle,
    'Teacher in class · 9–10 children');
  eq('room with no count says only the state',
    catalogue(env('en', true), full({ rooms: [room('r3', 'Quiet', 'c1', { children: null })] })).find((r) => r.key === 'room:r3')?.subtitle,
    'Teacher in class');
  eq('incident with a clip has a play choice',
    catalogue(env('en', true), full({ incidents: [incident('i9', 'danger', 'Kitchen', { clip: { id: 'k' } })] }))
      .find((r) => r.key === 'incident:i9')?.second, { path: '/incidents?incident=i9', intent: 'play' });
  eq('Manager child with a pickup row today has a second choice',
    catalogue(env('en', true), full()).find((r) => r.key === 'child:k1')?.second, { path: '/pickup?pickup=p1' });
}

/* ---------- caps, groups and the empty box ---------- */

{
  const many = (n: number, make: (i: number) => never) => Array.from({ length: n }, (_, i) => make(i));
  const big = full({
    cameras: many(9, (i) => camera(`c${i}`, `Gate cam ${i}`)),
    rooms: many(5, (i) => room(`r${i}`, `Gate room ${i}`, `c${i}`)),
    people: [
      ...many(5, (i) => person(`s${i}`, `Gate staff ${i}`, 'Staff')),
      ...many(5, (i) => person(`k${i}`, `Gate child ${i}`, 'Child')),
      ...many(5, (i) => person(`a${i}`, `Gate adult ${i}`, 'Adult')),
    ],
    incidents: many(6, (i) => incident(`i${i}`, 'danger', `Gate ${i}`)),
  });
  const v = view('en', true, 'gate', big);
  const get = (id: string) => v.groups.find((g) => g.id === id);
  eq('Best match holds one', get('best')?.items.length, 1);
  eq('cameras capped at 3, the best one removed first', [get('cameras')?.items.length, get('cameras')?.more], [3, 5]);
  eq('rooms capped at 2', [get('rooms')?.items.length, get('rooms')?.more], [2, 3]);
  eq('staff capped at 3', [get('staff')?.items.length, get('staff')?.more], [3, 2]);
  eq('children capped at 3', [get('children')?.items.length, get('children')?.more], [3, 2]);
  eq('adults capped at 3', [get('adults')?.items.length, get('adults')?.more], [3, 2]);
  eq('incidents capped at 3', [get('incidents')?.items.length, get('incidents')?.more], [3, 3]);
  eq('caps are the design\'s', CAP, { cameras: 3, rooms: 2, staff: 3, children: 3, adults: 3, incidents: 3, reports: 4, actions: 4, settings: 6, pages: 4 });
  eq('groups come in the design\'s order',
    v.groups.map((g) => g.id), ['best', 'cameras', 'rooms', 'staff', 'children', 'adults', 'incidents']);

  const s = view('en', true, 'set');
  const settings = s.groups.find((g) => g.id === 'settings');
  eq('settings capped at 6, with a count of the rest',
    [settings?.items.length, (settings?.more ?? 0) > 0], [6, true]);
  eq('the order puts reports and days before actions, settings, pages',
    s.groups.map((g) => g.id).filter((id) => ['reports', 'actions', 'settings', 'pages'].includes(id)),
    ['reports', 'actions', 'settings', 'pages'].filter((id) => s.groups.some((g) => g.id === id)));

  // Empty box.
  const e = view('en', true, '', full(), ['camera:c2', 'setting:time-zone', 'nope:gone', 'room:r1', 'child:k1']);
  eq('empty box: Recent keeps the order, drops what is gone, caps at 3',
    e.groups.find((g) => g.id === 'recent')?.items.map((r) => r.key), ['camera:c2', 'setting:time-zone', 'room:r1']);
  eq('empty box: Manager suggested',
    e.groups.find((g) => g.id === 'suggested')?.items.map((r) => r.key),
    [`day:incidents:${TODAY}:${TODAY}`, 'report:daily:2026-12-16']);
  eq('empty box: Teacher suggested',
    view('en', false, '').groups.find((g) => g.id === 'suggested')?.items.map((r) => r.key),
    [`day:incidents:${TODAY}:${TODAY}`, `day:pickups:${TODAY}`]);
  eq('empty box: no Recent means no group', view('en', true, '').groups.some((g) => g.id === 'recent'), false);
  eq('empty box: group order', e.groups.map((g) => g.id), ['recent', 'suggested', 'actions']);
  eq('empty box with a Teacher: a Manager item kept in Recent is not shown',
    view('en', false, '', full(), ['staff:s1', 'room:r1']).groups.find((g) => g.id === 'recent')?.items.map((r) => r.key), ['room:r1']);
}

/* ---------- a list that failed ---------- */

{
  const failedStaff = full({ failed: ['staff'], people: [] });
  const none = view('en', true, 'sami', failedStaff);
  eq('failed list, nothing found: the "lists that loaded" note', none.note, 'noneLoaded');
  eq('failed list is named', none.failed, ['staff']);
  eq('and has no rows', none.flat.length, 0);
  const some = view('en', true, 'toddlers', failedStaff);
  eq('failed list, other results: no note, still named', [some.note, some.failed], [null, ['staff']]);
  eq('failed list, other results still show', some.flat.length > 0, true);
  eq('nothing failed, nothing found: plain note', view('en', true, 'sami').note, 'none');
  eq('under 2 letters the failed list is not named yet', view('en', true, 's', failedStaff).failed, []);
  eq('failed groups come in design order', view('en', true, 'sami', full({ failed: ['incidents', 'cameras', 'staff'] })).failed,
    ['cameras', 'staff', 'incidents']);
  const t = env('en', true).t;
  eq('the failed line, English', t('v2.search.failed', { group: t('v2.search.groupStaff') }), 'Could not search Staff.');
  const ta = env('ar', true).t;
  eq('the failed line, Arabic', ta('v2.search.failed', { group: ta('v2.search.groupStaff') }), 'تعذّر البحث في العاملون.');
  eq('while nothing has loaded yet the pages and settings still answer',
    view('en', true, 'dark', null).flat.some((r) => r.key === 'setting:dark-mode'), true);
}

/* ---------- the preview layer: roles, words, drift ---------- */

{
  const esc = (x: string) => x.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#x27;');
  const ctxFor = (language: Language, admin: boolean, source: SearchSource): PreviewCtx =>
    ({ t: env(language, admin).t, language, admin, today: TODAY, timezone: 'Africa/Cairo', dark: true, source });
  const draw = (r: SearchResult, language: Language, admin: boolean, source: SearchSource) =>
    renderToStaticMarkup(createElement(SearchPreview, { result: r, ctx: ctxFor(language, admin, source), onRun: () => undefined }));

  const src = full({
    people: [
      { ...(person('s1', 'Rasha Mahmoud', 'Staff') as object), group: 'Toddlers A', lastSeen: 'Door · 07:42', photos: 3 } as never,
      { ...(person('a1', 'Hana Ali', 'Adult') as object), lastSeen: 'Door · 07:50', photos: 2 } as never,
    ],
    incidents: [incident('i1', 'danger', 'Kitchen', { note: { text: 'Checked, door was open' } })],
  });
  const all = catalogue(env('en', true), src);
  const t = env('en', true).t;

  // Admin-only facts: drawn for a Manager, never in a Teacher's preview of the same item.
  for (const [key, label] of [
    ['staff:s1', 'v2.search.factLastSeen'], ['staff:s1', 'v2.search.factPhotos'],
    ['adult:a1', 'v2.search.factLastSeen'], ['incident:i1', 'v2.search.factNote'],
  ] as const) {
    const r = all.find((x) => x.key === key)!;
    eq(`${key}: Manager preview has "${label}"`, draw(r, 'en', true, src).includes(esc(t(label))), true);
    eq(`${key}: Teacher preview has no "${label}"`, draw(r, 'en', false, src).includes(esc(t(label))), false);
  }

  // The "Available here" list: an admin-only line is not drawn (not greyed) for a Teacher.
  const leaksPages: string[] = [];
  for (const r of all.filter((x) => x.kind === 'page')) {
    const teacherHtml = draw(r, 'en', false, src);
    const managerHtml = draw(r, 'en', true, src);
    for (const a of (r.kind === 'page' ? PAGE_AVAILABLE[r.page] ?? [] : []).filter((x) => x.admin)) {
      if (teacherHtml.includes(esc(t(a.key)))) leaksPages.push(`teacher:${r.key}:${a.key}`);
      if (!managerHtml.includes(esc(t(a.key)))) leaksPages.push(`manager-missing:${r.key}:${a.key}`);
    }
  }
  eq('Teacher pages never list an admin-only "Available here" line', leaksPages, []);
  eq('PAGE_AVAILABLE has admin lines to test', Object.values(PAGE_AVAILABLE).some((l) => l.some((a) => a.admin)), true);

  // The buttons: a Teacher never gets a Manager destination.
  const teacherLabels = new Set<string>();
  for (const r of catalogue(env('en', false), full())) {
    const l = buttonLabels(r, false, t);
    teacherLabels.add(l.first);
    if (l.second) teacherLabels.add(l.second);
  }
  for (const k of ['v2.search.btnOpenPeople', 'v2.search.btnOpenAttendance'] as const) {
    eq(`Teacher buttons never include ${k}`, teacherLabels.has(t(k)), false);
  }
  const child = all.find((x) => x.kind === 'child') ?? catalogue(env('en', true), full()).find((x) => x.kind === 'child')!;
  eq('Manager child button: People first', buttonLabels(child, true, t).first, t('v2.search.btnOpenPeople'));
  eq('Teacher child button: Pickup log only', buttonLabels(child, false, t), { first: t('v2.search.btnOpenPickup'), second: null });
}

/* ---------- words: one table in both apps, both languages complete ---------- */

{
  eq('web and mobile search.ts are byte-identical',
    readFileSync(resolve(process.cwd(), 'src/i18n/v2/search.ts')).equals(
      readFileSync(resolve(process.cwd(), '../mobile/src/i18n/v2/search.ts'))), true);
  const enKeys = Object.keys(en).sort();
  const arKeys = Object.keys(ar).sort();
  eq('every English key has an Arabic one', enKeys.filter((k) => !arKeys.includes(k)), []);
  eq('every Arabic key is an English key', arKeys.filter((k) => !enKeys.includes(k)), []);
  // Every v2.search key the code asks for exists.
  const used = new Set<string>();
  const walk = ['src/app/searchView.ts', 'src/app/settingsIndex.ts', 'src/app/useSearch.tsx',
    'src/components/search/SearchPreview.tsx', 'src/components/search/SearchOverlay.tsx',
    'src/components/search/SearchRow.tsx', 'src/components/search/SearchButton.tsx', 'src/components/search/parts.tsx'];
  for (const f of walk) {
    for (const m of readFileSync(resolve(process.cwd(), f), 'utf8').matchAll(/'(v2\.search\.[A-Za-z0-9]+)'/g)) used.add(m[1]);
  }
  eq('every v2.search key the code uses exists', [...used].filter((k) => !(k in en)), []);
}

/* ---------- reports, people, working days ---------- */

{
  // A typed date keeps the engine's listed report (Final pill, reference, e-mail status).
  const listed = { kind: 'daily', dateFrom: '2026-12-16', dateTo: '2026-12-16', ref: 'D-1216', final: true,
    readyAt: at('2026-12-16T14:30:00Z'), notice: 'sent', noticeAt: null } as never;
  const withList = full({ reports: [listed] });
  const typed = view('en', true, '16 dec', withList).flat.find((r) => r.key === 'report:daily:2026-12-16');
  eq('typed date reuses the listed report', typed && typed.kind === 'report' ? typed.item !== null : null, true);
  eq('typed date puts it first (score 3)', typed?.score, 3);
  const bare = view('en', true, '15 dec', withList).flat.find((r) => r.key === 'report:daily:2026-12-15');
  eq('typed date with no listed report builds a bare one', bare && bare.kind === 'report' ? bare.item : 'missing', null);

  // People rows do not repeat the type word.
  const people = catalogue(env('en', true), full()).filter((r) => ['staff', 'child', 'adult'].includes(r.kind));
  eq('no person subtitle is a type word', people.filter((r) => ['Staff', 'Child', 'Adult', 'Student'].includes(r.subtitle)).length, 0);
  eq('an adult has no invented "authorised for" subtitle', people.find((r) => r.kind === 'adult')?.subtitle, '');

  // Working days come from the profile.
  const satWeek = { ...(profile as object), workingDays: [5, 6, 0, 1, 2] } as never;   // Sat, Sun, Mon, Tue, Wed
  const noThu = full({ profile: satWeek });
  // 17 Dec is a Thursday (py 3), so it is not worked; 16 Dec (Wed) is.
  eq('a day the nursery does not work gets no typed daily report',
    keysOf(view('en', true, '17 dec', noThu).flat).includes('report:daily:2026-12-17'), false);
  eq('a worked Saturday gets one',
    keysOf(view('en', true, '12 dec', noThu).flat).includes('report:daily:2026-12-12'), true);
  eq('yesterday\'s incidents are offered even when yesterday is not worked',
    keysOf(catalogue(env('en', true, '2026-12-18'), full())).includes('day:incidents:2026-12-17:2026-12-17'), true);
  eq('before the profile loads Sunday to Thursday is used',
    keysOf(view('en', true, '17 dec', full({ profile: null })).flat).includes('report:daily:2026-12-17'), true);

  // Weeks follow the profile's working days, as the engine's work_week_start does.
  const monFri = full({ profile: { ...(profile as object), workingDays: [0, 1, 2, 3, 4] } as never, reports: [] });
  const monKeys = keysOf(catalogue(env('en', true), monFri));
  eq('a Monday to Friday nursery offers weekly reports from Monday',
    monKeys.filter((k) => k.startsWith('report:weekly:')), ['report:weekly:2026-12-07', 'report:weekly:2026-11-30']);
  eq('its week runs to Friday', catalogue(env('en', true), monFri).find((r) => r.key === 'report:weekly:2026-12-07')?.title,
    'Weekly report · 7–11 Dec');
  eq('its subtitle names its own days', catalogue(env('en', true), monFri).find((r) => r.key === 'report:weekly:2026-12-07')?.subtitle,
    'Last week · Monday to Friday');
  eq('"This week" starts on its Monday, "Last week" is the whole week before',
    monKeys.filter((k) => k.startsWith('day:incidents:') && k !== `day:incidents:${TODAY}:${TODAY}` && !k.includes('2026-12-16')),
    ['day:incidents:2026-12-14:2026-12-17', 'day:incidents:2026-12-07:2026-12-11']);
  eq('a listed week is not repeated under another start', monKeys.filter((k) => k.includes('weekly:2026-12-06')).length, 0);
  eq('before the profile is read no weekly report is built',
    keysOf(catalogue(env('en', true), full({ profile: null, reports: [] }))).filter((k) => k.startsWith('report:weekly:')), []);
  eq('the week start rule', [[0, 1, 2, 3, 4], [6, 0, 1, 2, 3], [5, 6, 0, 1, 2], [0, 1, 2, 3, 4, 5, 6], []].map((d) => workWeekStart(d)),
    [0, 6, 5, 0, 0]);
  eq('the unread profile has no week start', workWeekStart(null), null);

  // The developer console's hidden Cameras page hides camera pictures too.
  const noCams = catalogue({ ...env('en', true), hidden: ['cameras'] }, full());
  eq('hidden Cameras: no camera result', noCams.filter((r) => r.kind === 'camera').length, 0);
  eq('hidden Cameras: a room has no camera and no second action',
    noCams.filter((r) => r.kind === 'room').map((r) => [r.kind === 'room' ? r.camera : 'x', r.second]), [[null, null], [null, null]]);
  eq('visible Cameras: the camera results are there', catalogue(env('en', true), full()).filter((r) => r.kind === 'camera').length, 2);

  // Recent choices belong to one account.
  eq('recent choices are kept per account', [recentKey('a1'), recentKey('a2')], ['vg.search.recent.a1', 'vg.search.recent.a2']);
}

console.log(`check:search ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
