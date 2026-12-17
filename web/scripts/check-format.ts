/** Checks for services/format.ts — the layer that turns engine data into words.
 *
 *  Run with `npm run check:format`.
 *
 *  This file has more logic than it looks like it does: timezone rendering,
 *  relative day labels, and the single place fractions become percentages. All
 *  three are quietly easy to get wrong and loudly wrong on screen when they are,
 *  so they get checked rather than assumed.
 *
 *  There is no test runner in this app yet. When one arrives, this becomes an
 *  ordinary spec file with no other changes. */

import {
  formatEventTime, formatTime, formatClock, formatDuration, formatSchedule,
  formatMetric, toDetectionBox, toCameraZone, severityToTone, boxColor, formatLongDate,
  identifiedByFace, formatCapacityRow, formatEngineBusy, capacityShare, populationLevel,
  attendanceLabel, attendanceTone, offlineReasonLabel, enrolmentReasonLine, groupAttendanceLine,
  lateCutoffPassed, attendanceBadgeCount, plateRead, UNREAD_PLATE_LABEL,
  parseOpenHash, websiteLinkView, looksLikeLinkCode,
} from '../src/services/format';
import { pictureRect, tileBoxRefreshMs, tileRefreshMs } from '../src/services/frame';
import { startRows } from '../src/components/rooms/rulerRows';
import { canAcknowledge, slowestFirst, statusText } from '../src/app/incidentsView';
import { reportComment } from '../src/app/reportView';
import { pctNumber } from '../src/app/insightsView';
import { chipText, clockSince } from '../src/app/roomsView';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { translate } from '../src/i18n';
import { en } from '../src/i18n/en';
import { ar as arApproved } from '../src/i18n/ar';
import { arDraft } from '../src/i18n/ar.draft';
import type { CapacityRowItem } from '../src/types';

let pass = 0, fail = 0;
const eq = (name: string, got: unknown, want: unknown) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (ok) { pass++; } else { fail++; console.log(`FAIL ${name}\n  got  ${JSON.stringify(got)}\n  want ${JSON.stringify(want)}`); }
};

/** `fill` (i18n/index.ts) wraps every substituted value in bidi isolates, so
 *  an Arabic sentence puts its numbers the right way round. They are invisible
 *  on screen and would only make these expectations unreadable, so they come
 *  off before comparing. On a string carrying none this does nothing. */
const plain = (s: string) => s.replace(/[\u2068\u2069]/g, '');

// Cairo is UTC+3. 06:12 local == 03:12 UTC.
const cairo = (utc: string) => ({ utc, tzOffsetMinutes: 180 });

eq('formatTime morning', formatTime(cairo('2026-07-29T04:42:00Z'), 'en'), '7:42am');
eq('formatTime afternoon', formatTime(cairo('2026-07-29T11:40:00Z'), 'en'), '2:40pm');
eq('formatTime midnight', formatTime(cairo('2026-07-29T21:00:00Z'), 'en'), '12:00am');
eq('formatTime noon', formatTime(cairo('2026-07-29T09:00:00Z'), 'en'), '12:00pm');
eq('formatClock', formatClock(cairo('2026-07-29T04:42:11Z')), '07:42:11');

// A viewer in another timezone must still see the SCHOOL's clock.
const original = process.env.TZ;
process.env.TZ = 'America/New_York';
eq('school time survives a foreign viewer', formatTime(cairo('2026-07-29T04:42:00Z'), 'en'), '7:42am');
process.env.TZ = original;

eq('duration seconds', plain(formatDuration(7, 'en')), '7 seconds');
eq('duration singular', plain(formatDuration(1, 'en')), '1 second');
eq('duration minutes', plain(formatDuration(180, 'en')), '3 minutes');
eq('duration hours', plain(formatDuration(25560, 'en')), '7h 06m');

eq('schedule outside weekdays',
   formatSchedule({ mode: 'outside', days: ['mon','tue','wed','thu','fri'], start: '08:00', end: '16:00' }),
   'Locked outside 8am–4pm, weekdays');
eq('schedule always', formatSchedule({ mode: 'always', days: [], start: null, end: null }), 'Locked at all times');
eq('schedule inside', formatSchedule({ mode: 'inside', days: ['mon'], start: '09:30', end: '11:00' }),
   'Locked during 9:30am–11am, Mondays');

eq('metric count', formatMetric({ key:'a', label:'Here', value:133, unit:'count', total:142, severity:'info' }, 'en'), { label:'Here', value:'133/142' });
eq('metric percent', formatMetric({ key:'a', label:'Rate', value:0.936, unit:'percent', severity:'info' }, 'en'), { label:'Rate', value:'94%' });
eq('metric missing', formatMetric({ key:'a', label:'GPU', value:null, unit:'percent', severity:'info' }, 'en'), { label:'GPU', value:'—' });

// Fractions -> percentages, exactly once.
eq('box scaling', toDetectionBox({ x:0.18, y:0.26, w:0.2, h:0.44, label:'Layla A.', confidence:0.96, kind:'match', match:'face', severity:'info' }),
   { x:18, y:26, w:20, h:44, color:'green', label:'Layla A. 96%',
     kind:'match', name:'Layla A.', score:0.96, matchKind:'face' });
eq('clothing match carries no face score',
   toDetectionBox({ x:0,y:0,w:1,h:1, label:'Sam', confidence:0.8, kind:'match', match:'appearance', severity:'info' }).score, undefined);
eq('unmatched face carries no score',
   toDetectionBox({ x:0,y:0,w:1,h:1, kind:'face', match:'none', severity:'warn' }).score, undefined);
eq('person box keeps its track id and kind',
   (({ kind, trackId }) => ({ kind, trackId }))(toDetectionBox({ x:0,y:0,w:1,h:1, kind:'person', match:'appearance', severity:'info', trackId:'7' })),
   { kind:'person', trackId:'7' });
// Plates: read or not is decided once, here, from the wire contract.
eq('read plate carries its text and the reader\'s confidence',
   (({ plateText, plateConfidence, color }) => ({ plateText, plateConfidence, color }))(
     toDetectionBox({ x:0,y:0,w:0.1,h:0.05, label:'ABC 123', confidence:0.97, kind:'plate', match:'none', severity:'info' })),
   { plateText:'ABC 123', plateConfidence:0.97, color:'green' });
eq('unread plate has no text and no number',
   (({ plateText, plateConfidence }) => ({ plateText, plateConfidence }))(
     toDetectionBox({ x:0,y:0,w:0.1,h:0.05, label:UNREAD_PLATE_LABEL, confidence:0.4, kind:'plate', match:'none', severity:'warn' })),
   { plateText:undefined, plateConfidence:undefined });
eq('a zero confidence is no number', toDetectionBox({ x:0,y:0,w:0.1,h:0.05, label:'ABC 123', confidence:0, kind:'plate', match:'none', severity:'warn' }).plateConfidence, undefined);
eq('a face named "Plate" is not a plate', toDetectionBox({ x:0,y:0,w:1,h:1, label:'Plate', confidence:0.9, kind:'match', match:'face', severity:'info' }).plateText, undefined);
eq('a person box is never read as a plate', plateRead({ x:0,y:0,w:1,h:1, label:'ABC 123', kind:'person', match:'none', severity:'info' }), false);
eq('blacklisted plate is red', boxColor({ x:0,y:0,w:0.1,h:0.05, label:'ABC 123', kind:'plate', match:'none', severity:'critical' }), 'red');
eq('threat box is red', boxColor({ x:0,y:0,w:1,h:1, kind:'weapon', match:'none', severity:'critical' }), 'red');
eq('appearance box is blue', boxColor({ x:0,y:0,w:1,h:1, kind:'person', match:'appearance', severity:'info' }), 'blue');

// A polygon collapses to its bounding box for today's renderer.
eq('polygon bounds', toCameraZone({ id:'z', label:'Restricted', enabled:true,
   polygon:[{x:0.1,y:0.2},{x:0.6,y:0.15},{x:0.62,y:0.8},{x:0.12,y:0.78}] }),
   { x:10, y:15, w:52, h:65, label:'Restricted' });

eq('severity mapping', [severityToTone('critical'), severityToTone('warn'), severityToTone('info')], ['bad','warn','good']);
eq('long date', formatLongDate('2026-07-29', 'en'), 'Wednesday, July 29, 2026');

// Relative day labels, anchored to the school's clock.
const now = new Date();
const utcNow = new Date(now.getTime() - 180*60000).toISOString();
eq('today label', formatEventTime(cairo(utcNow), 'en').startsWith('Today, '), true);
const y = new Date(now.getTime() - 86400000 - 180*60000).toISOString();
eq('yesterday label', formatEventTime(cairo(y), 'en').startsWith('Yesterday, '), true);
eq('old date has no year when same year', plain(formatEventTime(cairo('2026-01-26T16:20:00Z'), 'en')), 'Jan 26, 7:20pm');

/* ---------- track: what "identified by face" is read from ----------
 *
 *  `/tracking/live` sets `match` to APPEARANCE on every identity, always, by
 *  design (app.py) — a body is being followed because its clothing matched,
 *  and a readable face is an annotation on top of that, never the reason the
 *  box exists. The match kind therefore cannot answer "has a face named this
 *  person"; it answers "why are we following this body", which is a different
 *  question with a constant answer.
 *
 *  Only the name can answer it, because the engine sets a label only when a
 *  face was matched INSIDE that body in THAT frame. Reading the match kind is
 *  what made the Track page print "Not identified by face" directly beside the
 *  person's own name. */

eq('a name means a face named them', identifiedByFace('Layla A.'), true);
eq('no name means clothing only', identifiedByFace(null), false);
eq('undefined is not identified', identifiedByFace(undefined), false);
eq('an empty label is not a name', identifiedByFace(''), false);
eq('"Unknown" is a placeholder, not a name', identifiedByFace('Unknown'), false);
eq('"Unknown person" is not a name', identifiedByFace('Unknown person'), false);

// ...and the box beside the badge must agree with it. A tracked body carries
// match='appearance' whatever its face is doing, so reading the match kind left
// it blue while the badge said 'Identified by face' — the picture contradicting
// the words directly above it.
eq('named tracked body draws green',
   boxColor({ x:0,y:0,w:1,h:1, kind:'match', match:'appearance', severity:'info', label:'Layla A.' }), 'green');
eq('unnamed tracked body stays blue',
   boxColor({ x:0,y:0,w:1,h:1, kind:'person', match:'appearance', severity:'info' }), 'blue');
eq('an "Unknown" label is not a face match',
   boxColor({ x:0,y:0,w:1,h:1, kind:'face', match:'none', severity:'info', label:'Unknown' }), 'blue');
eq('a weapon is red whatever its label',
   boxColor({ x:0,y:0,w:1,h:1, kind:'weapon', match:'none', severity:'critical', label:'Layla A.' }), 'red');

// The regression itself. This identity is what the endpoint really sends: a
// named person whose match kind is nonetheless 'appearance'.
const namedBody = { name: 'Layla A.', match: 'appearance' as const };
eq('named body, appearance match, IS identified', identifiedByFace(namedBody.name), true);
eq('reading the match kind gets it wrong', namedBody.match === 'face', false);

/* ---------- where the picture is, inside the tile that holds it ----------
 *
 *  A tile is whatever size the page's grid gave it. The picture inside it is
 *  whatever shape the camera is. Every overlay the engine sends is a fraction
 *  of the PICTURE, so drawing one as a percentage of the TILE is only correct
 *  when the two happen to be the same shape.
 *
 *  On the people counting page they were not: a tile about as tall as it is
 *  wide, holding a 16:9 camera. Every box was drawn tens of percent away from
 *  the person it belonged to, and `object-fit: cover` cropped the sides off as
 *  well — so people who were in the count were not on the screen. */

eq('same shape uses the whole tile',
   pictureRect(400, 200, 2), { left: 0, top: 0, width: 400, height: 200 });
eq('wider than the tile gets bars above and below',
   pictureRect(400, 400, 2), { left: 0, top: 100, width: 400, height: 200 });
eq('narrower than the tile gets bars either side',
   pictureRect(400, 100, 2), { left: 100, top: 0, width: 200, height: 100 });

// Before the first frame there is no shape to know, and pretending otherwise
// would move every overlay for one paint. The whole tile is the honest answer.
eq('unknown shape is the whole tile',
   pictureRect(400, 400, null), { left: 0, top: 0, width: 400, height: 400 });
eq('a nonsense aspect is the whole tile',
   pictureRect(400, 400, 0), { left: 0, top: 0, width: 400, height: 400 });
eq('an unmeasured tile has nothing to divide',
   pictureRect(0, 0, 2), { left: 0, top: 0, width: 0, height: 0 });

// The regression itself, in the pixels the box is actually drawn at. A body
// 20% down a 16:9 picture inside a square tile is 140px down, not 80px — and
// 80px is where it used to be drawn.
const shot = pictureRect(400, 400, 2);
eq('a box lands on the picture, not on the tile',
   shot.top + (20 / 100) * shot.height, 140);
eq('reading it against the tile gets it wrong', (20 / 100) * 400, 80);

/* ---------- a camera on screen moves; one off screen asks for nothing ----------
 *
 *  The phone's Home camera, alone on its screen, sat at one picture a second:
 *  it was given no rate and fell back to the component's default. A tile's
 *  rate is now the screen's budget shared by the tiles on screen, so a lone
 *  tile runs at the full 15 and a phone screen of them stays smooth. */
const fps = (onScreen: number) => Math.round((1_000 / tileRefreshMs(onScreen)) * 10) / 10;
eq('a camera alone on its screen runs at 15 a second', fps(1), 15);
eq('before it is counted it is not held to 1 a second', fps(0), 15);
eq('a phone screen of tiles all run at 15', fps(8), 15);
eq('a desktop wall shares the budget', fps(12), 10);
eq('a screen of twenty-four gets 5 each', fps(24), 5);
eq('however many, every tile still moves', fps(500), 2);
eq('the overlay stays slower than the picture', tileBoxRefreshMs(1), 200);
eq('a wall of overlays backs off', tileBoxRefreshMs(13), 1_500);

/* ---------- one camera is not "1 cameras" ----------
 *
 *  Every row of the capacity card carries a camera count, and the catalogue had
 *  a single form for it. On a site running one camera that is not one awkward
 *  row — it is every row on the card. */
const capacityRow = (cameras: number): CapacityRowItem => ({
  name: 'people', pool: 'gpu', cameras, msPerFrame: 31, measured: true,
  onDemand: false, shared: false, busyMsPerSecond: 150, analysedPerSecond: 4.9,
});
eq('one camera reads singular', plain(formatCapacityRow(capacityRow(1), 'en')),
   '1 camera · 4.9 a second analysed · 31 ms a frame');
eq('two cameras still read plural', plain(formatCapacityRow(capacityRow(2), 'en')),
   '2 cameras · 4.9 a second analysed · 31 ms a frame');

/* ---------- the card's share is the driver's figure, never ours ----------
 *
 *  `busyMsPerSecond` is wall clock inside analyse(): preparing the frame, the
 *  inference, reading the result back, and whatever Python did around them.
 *  Dividing it by the card's 1,000 ms printed a percentage and labelled it
 *  "measured", and it ran ahead of the driver's own figure on the bar directly
 *  above it. The processor row keeps its percentage, because there the wall
 *  clock IS the thing `cores x 1000` budgets. */
eq('the graphics row states milliseconds only',
   plain(formatEngineBusy('gpu', 340, 1000, 'en')),
   'This engine: 340 ms of every second inside the detector, measured (worker time, not card time)');
eq('the graphics row claims no share of the card',
   /%/.test(formatEngineBusy('gpu', 340, 1000, 'en')), false);
eq('the processor row keeps its share of cores x 1000',
   plain(formatEngineBusy('cpu', 1600, 8000, 'en')),
   'This engine: 1,600 ms of every second (20%), measured');

// The regression itself, in the arithmetic that was on the page: a detector
// busy 340 ms of every second printed "34%" under a bar the driver had at 12%.
eq('the old arithmetic overstated the card', Math.round(340 / 10), 34);
eq('a share is only honest against the budget the number came out of',
   capacityShare(1600, 8000), 20);

// Population levels (spec 022 R6): no capacity means no level at all.
eq('no capacity set: no level', populationLevel(40, 0), null);
eq('capacity unknown: no level', populationLevel(40, undefined), null);
eq('nobody there is Empty', populationLevel(0, 100), 'empty');
eq('under 70% is Quiet', populationLevel(69, 100), 'quiet');
eq('70% is Busy', populationLevel(70, 100), 'busy');
eq('under 90% is Busy', populationLevel(89, 100), 'busy');
eq('90% is Near capacity', populationLevel(90, 100), 'near');
eq('exactly full is Near capacity', populationLevel(100, 100), 'near');
eq('one over is Over capacity', populationLevel(101, 100), 'over');

// Spec 023: excused is its own word and tone, unknown reads as "No record".
eq('excused label', attendanceLabel('excused', 'en'), 'Excused');
eq('excused is neutral, not an alarm', attendanceTone('excused'), 'neutral');
eq('unknown reads No record', attendanceLabel('unknown', 'en'), 'No record');
eq('offline reason down', offlineReasonLabel('down', 'en'), 'Not sending a picture');
eq('no offline reason', offlineReasonLabel(null, 'en'), null);
eq('photo reason several faces',
   plain(enrolmentReasonLine({ reason: 'several_faces', reasonValue: 2 }, 'en')),
   '2 faces in shot. One person at a time, please.');
eq('photo reason too small',
   plain(enrolmentReasonLine({ reason: 'too_small', reasonValue: 38 }, 'en')),
   'Face too small (38px). Move closer.');
eq('photo reason unknown code says so',
   enrolmentReasonLine({ reason: null }, 'en'), 'This photo cannot be used.');
eq('30-day figure with its days',
   plain(groupAttendanceLine(0.82, 11, 'en')), '82% over 11 days');
eq('30-day figure on one day', plain(groupAttendanceLine(0.5, 1, 'en')), '50% over 1 day');
eq('30-day null is no data, never 0%', groupAttendanceLine(null, 0, 'en'), 'Last 30 days: no data');
eq('30-day with no recorded days is no data', groupAttendanceLine(0, 0, 'en'), 'Last 30 days: no data');

// The attendance badge (spec 023 R10). Cairo is UTC+3; cut-off 08:30 local.
const at = (hh: number, mm: number) => Date.UTC(2026, 6, 29, hh - 3, mm);
eq('before the cut-off: not passed', lateCutoffPassed('08:30', 180, at(8, 29)), false);
eq('at the cut-off: passed', lateCutoffPassed('08:30', 180, at(8, 30)), true);
eq('cut-off unreadable: unknown', lateCutoffPassed('', 180, at(9, 0)), undefined);
const day = { late: 3, absent: 4, expected: 40, recorded: true };
eq('badge is late plus not arrived after the cut-off', attendanceBadgeCount(day, true), 7);
eq('no badge before the cut-off', attendanceBadgeCount(day, false), undefined);
eq('no badge when the cut-off is unknown', attendanceBadgeCount(day, undefined), undefined);
eq('no badge when nobody is expected', attendanceBadgeCount({ ...day, expected: 0 }, true), undefined);
eq('no badge when the day was not recorded', attendanceBadgeCount({ ...day, recorded: false }, true), undefined);
eq('a clean day after the cut-off is 0, not hidden',
   attendanceBadgeCount({ late: 0, absent: 0, expected: 40, recorded: true }, true), 0);

// Opening a site from the website (spec 033).
const FP = 'abcdefghijklmnopqrstuvwxyz234567';
const TICKET = 'AAAAAAAAAAAAAAAA.BBBBBBBBBBBBBBBB';
const wantPair = { relay: 'https://relay.example.org', fp: FP };
eq('open link: encoded site link', parseOpenHash(
  `#/open?link=${encodeURIComponent(`https://vision-guard.org/console/#site=relay.example.org&fp=${FP}`)}&ticket=${TICKET}`),
  { pairing: wantPair, ticket: TICKET });
eq('open link: unencoded site link', parseOpenHash(
  `#/open?link=https://vision-guard.org/console/#site=relay.example.org&fp=${FP}&ticket=${TICKET}`),
  { pairing: wantPair, ticket: TICKET });
eq('open link: bare fragment', parseOpenHash(
  `#/open?link=${encodeURIComponent(`site=relay.example.org&fp=${FP}`)}&ticket=${TICKET}`),
  { pairing: wantPair, ticket: TICKET });
eq('open link: no ticket is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(`site=relay.example.org&fp=${FP}`)}`), null);
eq('open link: a ticket without its signature is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(`site=relay.example.org&fp=${FP}`)}&ticket=AAAAAAAAAAAAAAAA`), null);
eq('open link: bad fingerprint is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent('site=relay.example.org&fp=short')}&ticket=${TICKET}`), null);
eq('open link: plain http relay is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(`site=http://relay.example.org&fp=${FP}`)}&ticket=${TICKET}`), null);
eq('open link: another page is nothing', parseOpenHash(`#site=relay.example.org&fp=${FP}`), null);

// Spec 035: the address carries the website's access token.
const TOKEN = 'AAAAAAAAAAAAAAAA.BBBBBBBBBBBBBBBB.CCCCCCCCCCCCCCCC';
const siteLink = `https://vision-guard.org/console/#site=relay.example.org&fp=${FP}`;
eq('open token: encoded site link', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&token=${TOKEN}`), { pairing: wantPair, token: TOKEN });
eq('open token: unencoded site link', parseOpenHash(
  `#/open?link=${siteLink}&token=${TOKEN}`), { pairing: wantPair, token: TOKEN });
eq('open token: a token wins over a ticket', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&ticket=${TICKET}&token=${TOKEN}`), { pairing: wantPair, token: TOKEN });
eq('open token: a spec-033 ticket link still works', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&ticket=${TICKET}`), { pairing: wantPair, ticket: TICKET });
eq('open token: neither token nor ticket is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}`), null);
eq('open token: garbage token is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&token=not a token!`), null);
eq('open token: a bad token is not rescued by a ticket', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&token=xx&ticket=${TICKET}`), null);
eq('open token: a two-part token is nothing', parseOpenHash(
  `#/open?link=${encodeURIComponent(siteLink)}&token=${TICKET}`), null);

const b64url = (o: unknown) => btoa(JSON.stringify(o)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const body = b64url({ v: 1, url: 'https://x.supabase.co', key: 'k', site: 's1', secret: 'z'.repeat(32) });
eq('link code: vgs1 shape accepted', looksLikeLinkCode(`vgs1.${body}`), true);
eq('link code: vgl1 shape accepted', looksLikeLinkCode(`vgl1.${body}`), true);
eq('link code: spaces around are ignored', looksLikeLinkCode(`  vgs1.${body}
`), true);
eq('link code: another prefix is refused', looksLikeLinkCode(`vgx1.${body}`), false);
eq('link code: no prefix is refused', looksLikeLinkCode(body), false);
eq('link code: not base64url is refused', looksLikeLinkCode('vgs1.not a code at all'), false);
eq('link code: base64url that is not JSON is refused', looksLikeLinkCode('vgs1.' + btoa('hello world, not json')), false);
eq('link code: JSON that is not an object is refused', looksLikeLinkCode('vgs1.' + b64url([1, 2, 3, 4, 5, 6])), false);
eq('link code: empty is refused', looksLikeLinkCode(''), false);

const t0 = { utc: '2026-11-29T10:00:00Z', tzOffsetMinutes: 120 };
const none = { directory: null, lastOkAt: null, since: null, reason: null };
eq('website link: not set', plain(websiteLinkView({ ...none, state: 'not_set' }, 'en').headline), 'Not linked to the website');
eq('website link: rejected keeps the engine reason',
  websiteLinkView({ ...none, state: 'rejected', reason: 'Link code no longer valid' }, 'en').reason, 'Link code no longer valid');
eq('website link: rejected is bad', websiteLinkView({ ...none, state: 'rejected' }, 'en').tone, 'bad');
eq('website link: cannot reach is a warning, with its time',
  [websiteLinkView({ ...none, state: 'cannot_reach', since: t0 }, 'en').tone,
    plain(websiteLinkView({ ...none, state: 'cannot_reach', since: t0 }, 'en').headline).startsWith('Cannot reach the website since')],
  ['warn', true]);
eq('website link: connected without a time never invents one',
  plain(websiteLinkView({ ...none, state: 'connected' }, 'en').headline), 'Connected to the website');
eq('website link: an empty reason is no reason', websiteLinkView({ ...none, state: 'not_set', reason: '  ' }, 'en').reason, null);

const engineRuler = { marks: [{ footY: 0.4, height: 0.2, cm: 90 }, { footY: 0.8, height: 0.5, cm: 170 }] } as never;
eq('ruler rows: engine order (far first) loads Near first',
  startRows(engineRuler).map((r) => [r.mark?.footY, r.cm]), [[0.8, '170'], [0.4, '90']]);
eq('ruler rows: none saved is two empty rows', startRows(null).map((r) => r.mark), [null, null]);

const stamp = { utc: '2026-12-16T10:00:00Z', offsetMinutes: 120 } as never;
const inc = (kind: string, status: string, seconds?: number) => ({
  kind, status, id: `${kind}${seconds}`,
  acknowledged: seconds === undefined ? null : { by: 'Dina Ali', at: stamp, seconds },
}) as never;
const stubT = ((k: string, a?: Record<string, unknown>) => `${k}${a ? JSON.stringify(a) : ''}`) as never;
eq('incidents: a running roll call offers no Acknowledge', canAcknowledge(inc('rollCall', 'open')), false);
eq('incidents: an open alone incident does', canAcknowledge(inc('alone', 'open')), true);
eq('incidents: an ended roll call reads "ended by", with no response time',
  statusText(stubT, 'en', inc('rollCall', 'resolved', 240)), 'v2.incidents.statusRollEnded{"who":"Dina"}');
eq('incidents: slowest first ignores how long a roll call ran',
  slowestFirst([inc('rollCall', 'resolved', 900), inc('alone', 'acknowledged', 30)]).map((i) => (i as { kind: string }).kind),
  ['alone', 'rollCall']);

eq('reports: pickups sub line without a late count leaves {late} out',
  reportComment(stubT, 'en', { key: 'm.pickups.sub', params: { wrong: 2 } } as never),
  'v2.report.c.m.pickups.noLate{"wrong":"2"}');
eq('reports: weekly pickups line without a late count uses the short sentence',
  (reportComment(stubT, 'en', { key: 'week.pickups', params: { home: 1, wrong: 2 } } as never) ?? '').split('{')[0],
  'v2.report.c.week.pickupsNoLate');

eq('reports: a missed 98% target never reads 98', pctNumber(0.9796, 0.98), 97.96);
eq('reports: a met figure keeps one decimal', pctNumber(0.9796, null), 98);
eq('reports: a clear miss keeps one decimal', pctNumber(0.912, 0.98), 91.2);
eq('reports: one attention item is singular',
  (reportComment(stubT, 'en', { key: 'day.attention', params: { n: 1 } } as never) ?? '').split('{')[0],
  'v2.report.c.day.attentionOne');

// Teacher in class (owner, 16 Dec 2026): the three wordings of a room chip.
const enT = ((k: string, a?: Record<string, string | number>) => plain(translate('en', k as never, a))) as never;
const ago = (sec: number) => ({ utc: new Date(Date.UTC(2026, 11, 17, 10, 0, 0) - sec * 1000).toISOString(), tzOffsetMinutes: 120 });
const nowMs = Date.UTC(2026, 11, 17, 10, 0, 0);
const room = (state: string, teacherBy: string | null, sinceSec: number | null) =>
  ({ state, teacherBy, since: sinceSec === null ? null : ago(sinceSec) }) as never;
eq('rooms: a teacher by face reads Teacher in class', chipText(room('withTeacher', 'face', 5), enT, nowMs), 'Teacher in class');
eq('rooms: a teacher by the adult check reads Adult with the children', chipText(room('withTeacher', 'model', 5), enT, nowMs), 'Adult with the children');
eq('rooms: no teacher seen counts up from when it began', plain(chipText(room('cantConfirm', null, 65), enT, nowMs)).replace(/[\u2066\u2069]/g, ''), 'No teacher seen \u00b7 1:05');
eq('rooms: no teacher seen without a start has no clock', chipText(room('cantConfirm', null, null), enT, nowMs), 'No teacher seen');
eq('rooms: the count-up is h:mm:ss from an hour on', clockSince(3725), '1:02:05');
eq('rooms: the count-up under an hour is m:ss', clockSince(59), '0:59');

// T-D4: every place the room state is worded says "No teacher seen", and the
// panel, the day strip, the log, reports, insights and settings say the same.
const arT = ((k: string, a?: Record<string, string | number>) => plain(translate('ar', k as never, a))) as never as (k: string, a?: Record<string, string | number>) => string;
const enS = enT as unknown as (k: string, a?: Record<string, string | number>) => string;
for (const k of ['v2.rooms.tileCant', 'v2.rooms.stateCant', 'v2.rooms.legCant', 'v2.rooms.logCant',
  'v2.insights.liveUnconfirmed', 'v2.incidents.kindUnconfirmed', 'v2.report.c.unconfirmed', 'v2.settings.ruleUnconf',
  'settings.alerts.kind.roomUnconfirmed']) {
  eq(`rooms: ${k} reads No teacher seen`, enS(k), 'No teacher seen');
  eq(`rooms: ${k} is worded in Arabic, not English`, /[\u0600-\u06ff]/.test(arT(k)), true);
}
eq('rooms: the panel line for no teacher counts up', enS('v2.rooms.stateCantFor', { t: '1:05' }), 'No teacher seen \u00b7 \u20681:05\u2069'.replace(/[\u2068\u2069]/g, ''));
eq('rooms: the day strip for a teacher by face', enS('v2.rooms.withSince', { at: '10:00' }).replace(/[\u2068\u2069]/g, ''), 'Teacher in class since 10:00');
eq('rooms: the day strip for an adult by the check', enS('v2.rooms.withSinceAdult', { at: '10:00' }).replace(/[\u2068\u2069]/g, ''), 'Adult with the children since 10:00');
eq('rooms: the day strip for no teacher', enS('v2.rooms.cantSince', { at: '10:00' }).replace(/[\u2068\u2069]/g, ''), 'No teacher seen since 10:00');
eq('reports: the room line says minutes of no teacher', enS('v2.report.c.attn.cantConfirm', { room: 'Sun', min: 1 }).replace(/[\u2068\u2069]/g, ''), 'No teacher seen in Sun for 1 min.');
eq('settings: the alert note says one minute', enS('note.attention.room.unconfirmed').includes('1 minute'), true);
const oldWords = [/Can.t confirm a teacher/i, /\u0644\u0627 \u064a\u0645\u0643\u0646 \u062a\u0623\u0643\u064a\u062f \u0648\u062c\u0648\u062f \u0645\u0639\u0644\u0645\u0629/];
for (const [name, dict] of [['web en', en], ['web ar draft', arDraft], ['web ar', arApproved]] as const) {
  const text = Object.values(dict as Record<string, string>).join('\n');
  eq(`rooms: ${name} has none of the old no-teacher wording`, oldWords.some((re) => re.test(text)), false);
}
// The phone app keeps its own copy of the wording: read its files as text.
for (const f of ['en.ts', 'ar.draft.ts', 'v2/rooms.ts', 'v2/settings.ts', 'v2/reports.ts', 'v2/insights.ts', 'v2/incidents.ts', 'v2/home.ts']) {
  const text = readFileSync(resolve(process.cwd(), '..', 'mobile', 'src', 'i18n', f), 'utf8');
  eq(`rooms: phone ${f} has none of the old no-teacher wording`, oldWords.some((re) => re.test(text)), false);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
