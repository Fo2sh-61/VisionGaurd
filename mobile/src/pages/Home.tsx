import '@/styles/nursery/home.css';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage, useT, type Translate } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { refreshUsage, useAskChat } from '@/app/askChat';
import { askMeter } from '@/app/askWords';
import { pathFor } from '@/app/navigation';
import { useSite, useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { type AlertFeed, useAlertFeed } from '@/app/useAlertFeed';
import { useAsync } from '@/app/useAsync';
import { useAttention } from '@/app/useAttention';
import { useDoors } from '@/app/useDoors';
import { DayLegend, DayStrip } from '@/components/rooms/DayStrip';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { NoCamerasYet, useNoCameras } from '@/components/NoCamerasYet';
import {
  getBreaches, getPickups, getPickupSummary, getRooms, getRoomsSummary, getSchoolProfile, getZoneCards,
} from '@/services/api';
import { formatCount, formatPercent, formatTime, lateCutoffPassed } from '@/services/format';
import { getAttendanceToday } from '@/services/homeSummary';
import { CHIP, insideSince } from '@/app/zonesView';
import { chipText, daySpan, roomTone, todayTotals } from '@/app/roomsView';
import type { Language, MessageKey } from '@/i18n';
import type { Room, RoomsSummary } from '@/types';
import type { PickupRow, PickupSummary } from '@/services/wire';

/** Home on the phone: the console's nursery Home (`web/src/pages/Home.tsx`),
 *  same calls and words, in the phone design's order: the greeting, the Ask
 *  card (only when the owner has Ask on), the five measures, today across
 *  rooms, the cards, the live cameras, and what needs attention.
 *
 *  Honesty rules kept: a card whose call failed says "Unavailable right now",
 *  never a 0; "Nothing needs attention" only when the feed answered and is
 *  empty; a tile with no number says why. A Teacher's Home makes no call that
 *  only a Manager may make. */

/** Good morning until noon, afternoon until 6pm, evening after. */
function greetingKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.greetingMorning';
  if (hour < 18) return 'v2.home.greetingAfternoon';
  return 'v2.home.greetingEvening';
}

export function Home() {
  const t = useT();
  const account = useAccount();
  const { site, error: siteError } = useSite();
  // The wire role stays 'admin' / 'it'; the nursery calls them Manager and Teacher.
  const isManager = account.role === 'admin';
  const firstName = account.name.split(' ')[0];
  const hour = new Date().getHours();
  const alerts = useAlertFeed(false);
  // Ask is switched on and off only from the developer app.
  const { askOn } = useLicence();
  const nurseryName = site?.name?.trim() ?? '';
  // One read of the rooms for the tiles, today's strips and the Rooms card.
  const rooms = useAsync<Room[] | null>(() => getRooms(), [], null, 15_000);
  const summary = useAsync<RoomsSummary | null>(() => getRoomsSummary(), [], null, 15_000);
  const roomsView: RoomsData = { rooms: rooms.data, summary: summary.data, failed: !!(rooms.error || summary.error) };
  // One read of the pickup log for its tile and its card. The door count says
  // whether any door is watched: a 0 with no door would read as "nobody came".
  const noCameras = useNoCameras();
  const doorsNow = useDoors();
  const pickupSummary = useAsync<PickupSummary | null>(() => getPickupSummary(), [], null, 15_000);
  const todayDate = useToday();
  const pickupRows = useAsync<PickupRow[] | null>(
    () => (todayDate ? getPickups({ kind: 'pickup' }) : Promise.resolve(null)),
    [todayDate], null, 15_000);
  const pickupView: PickupData = {
    summary: pickupSummary.data,
    figures: pickupRows.data === null || pickupRows.error ? null : {
      authorised: pickupRows.data.filter((r) => r.result === 'authorised').length,
      notAuthorised: pickupRows.data.filter((r) => r.result === 'notAuthorised').length,
      waiting: pickupRows.data.filter((r) => r.result !== 'authorised' && !r.checkedAt).length,
    },
    doors: doorsNow.ready ? doorsNow.ids.size : null,
    noType: doorsNow.noType,
    failed: !!pickupSummary.error,
  };

  return (
    <div className="hm">
      {siteError && (
        <div className="hm__down" role="status">
          <i aria-hidden="true" />
          {t('v2.home.down')}
        </div>
      )}

      <div>
        <h1 className="hm__title">{t(greetingKey(hour), { name: firstName })}</h1>
        <div className="hm__lead">
          {nurseryName ? t('v2.home.leadNursery', { name: nurseryName }) : t('v2.home.leadNoName')}
        </div>
      </div>

      {askOn && <AskCard />}
      <LiveStrip title={t('v2.home.liveCameras')} />
      {noCameras && <NoCamerasYet />}
      <QualityStrip isManager={isManager} rooms={roomsView} pickup={pickupView} />
      <RoomsToday rooms={roomsView} />

      <div className="hm__cards">
        {isManager ? <StaffCard /> : <DangerCard />}
        <RoomsCard rooms={roomsView} />
        <PickupCard pickup={pickupView} />
      </div>

      <Attention alerts={alerts} />
    </div>
  );
}

/* --------------------------------------------------------------- Ask card */

/** A closed card that opens Ask full screen. It looks like a text box, so
 *  tapping it brings the keyboard up. Gold ring for an unlimited plan, plain
 *  for Free, and on Free the engine's allowance meter. */
function AskCard() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const chat = useAskChat();
  // The plan badge and the meter are the engine's: read them when Home opens.
  useEffect(() => { void refreshUsage(); }, []);
  const meter = askMeter(chat.usage);
  const fmt = (n: number) => formatCount(n, language);
  const leftLine = t('v2.home.askLeft', { n: fmt(meter.left), m: fmt(meter.allowance) });

  return (
    <button
      type="button"
      className={`paskcard vg-ask-ring${meter.plan === 'unlimited' ? ' paskcard--pro' : ''}`}
      onClick={() => navigate('/ask', { state: { focus: true } })}
    >
      <span className="paskcard__in">
        <span className="paskcard__head">
          <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 30, height: 30 }} />
          <span className="paskcard__title">{t('v2.home.askTitle')}</span>
          {meter.plan && (
            <span className={`askplan askplan--${meter.plan}`}>
              {t(meter.plan === 'limited' ? 'v2.home.askLimited' : 'v2.home.askPremium')}
            </span>
          )}
        </span>
        <span className="paskcard__box">
          <span className="paskcard__ph">{t('v2.home.askPh')}</span>
          <span className="paskcard__go" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
            </svg>
          </span>
        </span>
        {meter.limited && (
          <span className="pmeter">
            <span className="pmeter__line">
              <span>{t('v2.home.askAllowance')}</span>
              <span>{leftLine}</span>
            </span>
            <span className={meter.low ? 'pmeter__bar pmeter__bar--low' : 'pmeter__bar'} aria-hidden="true">
              <i style={{ width: `${Math.round(meter.share * 100)}%` }} />
            </span>
          </span>
        )}
      </span>
    </button>
  );
}

/* ------------------------------------------------------------------ data */

function CardHead({ name }: { name: string }) {
  const t = useT();
  return (
    <span className="hm__cardhead">
      <span>{name}</span>
      <span>{t('v2.home.open')}</span>
    </span>
  );
}

/** What the rooms said, read once for Home. `rooms` is null until the first
 *  answer; `failed` when the latest read did not come back. */
interface RoomsData {
  rooms: Room[] | null;
  summary: RoomsSummary | null;
  failed: boolean;
}

/** What the pickup log said, read once for Home. `doors` is how many cameras
 *  are set to watch a door, or null until the camera board has answered. */
interface PickupData {
  summary: PickupSummary | null;
  /** Pickup-door rows only, counted from the list; null until it has been read. */
  figures: { authorised: number; notAuthorised: number; waiting: number } | null;
  doors: number | null;
  /** Cameras set to pickup but with no door type, so doing no work; null when unknown. */
  noType: number | null;
  failed: boolean;
}

/** Pickups so far today. No door watched, or a log that cannot be read, shows
 *  "—" with the reason: never a 0 that would read as "nobody came". */
function pickupTile(data: PickupData, t: Translate, language: Language) {
  const { summary, figures, doors, failed } = data;
  if (doors === 0) {
    return { number: '—', sub: t(data.noType ? 'v2.home.pickupNoType' : 'v2.home.pickupNoDoor') };
  }
  if (summary === null) {
    return { number: '—', sub: failed ? t('home.card.unavailable') : t('v2.home.loading') };
  }
  const waiting = figures && figures.waiting > 0
    ? ` · ${t('v2.home.pickupWaiting', { n: formatCount(figures.waiting, language) })}` : '';
  return {
    number: formatCount(summary.pickups, language),
    sub: summary.pickups === 0
      ? t('v2.home.pickupNone')
      : figures
        ? `${t('v2.home.pickupAuthorised', { n: formatCount(figures.authorised, language) })}${waiting}`
        : '',
  };
}

/** Supervision this week: the engine's average over the days it watched.
 *  "—" with the reason when no day was watched; never a made-up 100 %. */
function supervisionTile(data: RoomsData, t: Translate, language: Language) {
  const { summary, failed } = data;
  if (summary === null) return { number: '—', sub: failed ? t('home.card.unavailable') : t('v2.home.loading') };
  if (summary.rooms === 0) return { number: '—', sub: t('v2.home.roomsNone') };
  if (summary.supervisionWeek === null) return { number: '—', sub: t('v2.home.qosSupNone') };
  return {
    number: formatPercent(summary.supervisionWeek, language, 1),
    sub: t('v2.home.qosSupSub'),
  };
}

/** Alone today: minutes, how many times and where. The "usual" line needs at
 *  least five earlier watched days; with fewer it is left out. */
function aloneTile(data: RoomsData, t: Translate, language: Language, today: string) {
  const { summary, rooms, failed } = data;
  if (summary === null || rooms === null) {
    return { number: '—', sub: failed ? t('home.card.unavailable') : t('v2.home.loading') };
  }
  if (summary.rooms === 0) return { number: '—', sub: t('v2.home.roomsNone') };
  if (!rooms.some((r) => r.today.some((s) => s.state !== 'notWatched'))) {
    return { number: '—', sub: t('v2.home.roomsTakeNone') };
  }
  const seconds = summary.aloneTodaySeconds;
  const number = seconds < 60 && seconds > 0
    ? t('v2.home.qosAloneSec', { s: formatCount(Math.round(seconds), language) })
    : t('v2.rooms.minOnly', { m: formatCount(Math.round(seconds / 60), language) });
  const n = summary.aloneTodayEpisodes;
  let sub = t('v2.home.qosAloneNever');
  if (n > 0) {
    const where = summary.aloneTodayRooms;
    sub = where.length === 1
      ? t(n === 1 ? 'v2.home.qosAloneOne' : 'v2.home.qosAloneN', { n: formatCount(n, language), room: where[0] })
      : t('v2.home.qosAloneMany', { n: formatCount(n, language), k: formatCount(where.length, language) });
  }
  const earlier = summary.supervisionDays.filter((d) => d.date !== today && d.supervised !== null);
  if (earlier.length >= 5) {
    const usual = Math.round(earlier.reduce((sum, d) => sum + d.aloneSeconds, 0) / earlier.length / 60);
    sub = `${sub} · ${t('v2.home.qosAloneUsual', { m: formatCount(usual, language) })}`;
  }
  return { number, sub };
}

/** The five measures: two tiles to a row. The design leaves the small grey
 *  line off a tile that has a number; a tile with no number keeps its line,
 *  because that line is the reason. A Teacher cannot read the staff register,
 *  so that tile makes no call for them. */
function QualityStrip({ isManager, rooms, pickup }: { isManager: boolean; rooms: RoomsData; pickup: PickupData }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const today = useToday();
  const { site } = useSite();
  const profile = useAsync(
    async () => (isManager ? getSchoolProfile() : null), [isManager], null);
  const staff = useAsync(
    async () => (isManager ? getAttendanceToday(today, 'Staff') : null),
    [today, isManager], null, 15_000);
  const data = staff.data;
  const cutoff = profile.data?.lateCutoff ?? '';
  const cutoffPassed = lateCutoffPassed(cutoff, site?.tzOffsetMinutes ?? 0);

  let staffNumber = '—';
  let staffSub = t('v2.home.loading');
  if (!isManager) {
    staffSub = t('v2.home.qosManagerOnly');
  } else if (data !== null && data.kind === 'unavailable') {
    staffSub = t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody');
  } else if (data !== null && !cutoffPassed) {
    // Before the late cut-off nobody can be late yet; 0% would read as a failure.
    staffSub = cutoffPassed === false
      ? t('v2.home.qosStaffBefore', { time: cutoff })
      : t(profile.error ? 'home.card.unavailable' : 'v2.home.loading');
  } else if (data !== null) {
    const onTime = data.present - data.late;
    staffNumber = `${formatCount(Math.round((onTime / data.expected) * 100), language)}%`;
    staffSub = t('v2.home.qosStaffSub', {
      onTime: formatCount(onTime, language), expected: formatCount(data.expected, language),
    });
  } else if (staff.error) {
    staffSub = t('home.card.unavailable');
  }

  const openRooms = () => navigate(pathFor('rooms'));
  const openPickup = () => navigate(pathFor('pickup'));
  const tiles: { key: string; label: string; number: string; sub: string; note?: string; open?: () => void }[] = [
    { key: 'sup', label: t('v2.home.qosSup'), ...supervisionTile(rooms, t, language), open: openRooms },
    {
      key: 'alone', label: t('v2.home.qosAlone'), ...aloneTile(rooms, t, language, today),
      note: rooms.rooms !== null && rooms.rooms.length > 0 ? t('v2.rooms.untested') : undefined,
      open: openRooms,
    },
    {
      key: 'staff', label: t('v2.home.qosStaff'), number: staffNumber, sub: staffSub,
      open: isManager ? () => navigate(pathFor('attendance')) : undefined,
    },
    { key: 'pick', label: t('v2.home.qosPickups'), ...pickupTile(pickup, t, language), open: openPickup },
    // No number: the adult-or-child engine has no model, so an unknown adult
    // is never counted. A 0 here would say "none came".
    { key: 'unk', label: t('v2.home.qosUnknown'), number: '—', sub: t('v2.home.qosUnknownOff'), open: openPickup },
  ];

  return (
    <div className="hm__qos">
      <div className="hm__qoshead">
        <b>{t('v2.home.qosTitle')}</b>
      </div>
      <div className="hm__qosgrid">
        {tiles.map((k) => {
          const bare = k.number === '—';
          const inner = (
            <>
              <span className="hm__qoslabel">{k.label}</span>
              <span className="hm__qosnum">{k.number}</span>
              {bare && <span className="hm__qossub">{k.sub}</span>}
              {k.note && <span className="hm__qossub">{k.note}</span>}
            </>
          );
          return k.open ? (
            <button type="button" key={k.key} className="hm__kpi hm__kpi--link" onClick={k.open}>{inner}</button>
          ) : (
            <div key={k.key} className="hm__kpi">{inner}</div>
          );
        })}
      </div>
    </div>
  );
}

/** The time now, redrawn every 10 seconds, so "alone for 0:45" and the tick
 *  on today's strip keep moving between two reads of the rooms. */
function useNowMs(everyMs = 10_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), everyMs);
    return () => clearInterval(id);
  }, [everyMs]);
  return now;
}

/** The sentence above the strips, built from today's segments: what happened
 *  and what is true now. Nothing here is a constant. */
function roomsTake(rooms: Room[], t: Translate, language: Language, nowMs: number): string {
  if (!rooms.some((r) => r.today.some((s) => s.state !== 'notWatched'))) return t('v2.home.roomsTakeNone');
  const list = (names: string[]) => names.join(language === 'ar' ? '، ' : ', ');
  const parts: string[] = [];
  const aloneIn = rooms.filter((r) => todayTotals(r, nowMs).aloneEpisodes > 0);
  const times = aloneIn.reduce((n, r) => n + todayTotals(r, nowMs).aloneEpisodes, 0);
  // "Every room had a teacher" only when every watched minute was with a
  // teacher; minutes where a teacher could not be confirmed do not count.
  const allWith = rooms.every((r) => r.today.every((s) => s.state === 'withTeacher'
    || s.state === 'notWatched' || s.state === 'noOneSeen'));
  parts.push(times === 0
    ? t(allWith ? 'v2.home.roomsTakeClear' : 'v2.home.roomsTakeNoAlone')
    : t(times === 1 ? 'v2.home.roomsTakeAloneOne' : 'v2.home.roomsTakeAloneN',
      { n: formatCount(times, language), rooms: list(aloneIn.map((r) => r.name)) }));
  for (const r of rooms) {
    if (r.state === 'alone') parts.push(t('v2.home.roomsTakeNowAlone', { room: r.name }));
    else if (r.state === 'cantConfirm') {
      parts.push(t('v2.home.roomsTakeNowCant', { room: r.name, at: r.since ? formatTime(r.since, language) : '—' }));
    }
  }
  return parts.join(' ');
}

/** Today across rooms: one strip per room, with a tick at "now". The room's
 *  name and state sit on a line, its strip full width under it. A room opens
 *  on a tap. When the rooms cannot be read, no old strip is drawn as today's. */
function RoomsToday({ rooms: data }: { rooms: RoomsData }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const nowMs = useNowMs(1_000);
  const school = useAsync(() => getSchoolProfile(), [], null);
  const hours = school.data?.hoursFrom ? { from: school.data.hoursFrom, to: school.data.hoursTo } : null;
  const { rooms, failed } = data;

  return (
    <div className="hm__rooms">
      <div className="hm__roomshead">
        <b>{t('v2.home.roomsTitle')}</b>
      </div>
      {rooms === null || failed ? (
        <div className="hm__empty hm__empty--warn">
          {failed ? t('home.card.unavailable') : t('v2.home.loading')}
        </div>
      ) : rooms.length === 0 ? (
        <div className="hm__empty hm__empty--warn">{t('v2.home.roomsNone')}</div>
      ) : (
        <>
          <div className="hm__take">{roomsTake(rooms, t, language, nowMs)}</div>
          {rooms.some((r) => r.state === 'alone' && r.aloneUntested) && (
            <div className="hm__sub">{t('v2.rooms.untested')}</div>
          )}
          {rooms.map((room) => {
            const span = daySpan(room, hours, nowMs);
            const f = span ? (nowMs - span.start) / (span.end - span.start) : null;
            const chip = room.state === 'noOneSeen' || room.state === 'notWatched'
              ? CHIP.neutral : CHIP[roomTone(room.state)];
            return (
              <button type="button" key={room.id} className="hm__roomrow"
                aria-label={t('v2.rooms.openRoom', { name: room.name })}
                onClick={() => navigate(`${pathFor('rooms')}?room=${encodeURIComponent(room.id)}`)}>
                <span className="hm__roomname">{room.name}</span>
                <span className="hm__roomchip" style={chip}>{chipText(room, t, nowMs)}</span>
                <span className="hm__daybar" dir="ltr">
                  <DayStrip room={room} hours={hours} nowMs={nowMs} />
                  {f !== null && f > 0 && f < 1 && <i className="hm__now" style={{ left: `${f * 100}%` }} />}
                </span>
              </button>
            );
          })}
          <DayLegend />
        </>
      )}
    </div>
  );
}

/** "{n} of {total} rooms OK", and one line for each room that needs a person. */
function RoomsCard({ rooms: data }: { rooms: RoomsData }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  // One second, so "No teacher seen · 1:24" counts up while it is on screen.
  const nowMs = useNowMs(1_000);
  const { rooms, summary, failed } = data;
  const needs = (rooms ?? []).filter((r) => r.state === 'alone' || r.state === 'cantConfirm');
  const notWatched = (rooms ?? []).filter((r) => r.state === 'notWatched').length;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('rooms'))}>
      <CardHead name={t('v2.home.roomsCard')} />
      {summary === null || rooms === null ? (
        <span className="hm__sub">{failed ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : summary.rooms === 0 ? (
        <span className="hm__sub">{t('v2.home.roomsCardNone')}</span>
      ) : (
        <>
          <span className="hm__big">
            <b className={needs.length > 0 ? 'hm__red' : undefined}>{formatCount(summary.okNow, language)}</b>
            <span>{t('v2.home.roomsOkOf', { total: formatCount(summary.rooms, language) })}</span>
          </span>
          <span className="hm__facts">
            {needs.map((r) => (
              <span key={r.id} className={r.state === 'alone' ? 'hm__red' : 'hm__amber'}>
                {r.name} · {r.state === 'alone' ? t('v2.rooms.stateAloneBare') : chipText(r, t, nowMs)}
              </span>
            ))}
            {needs.some((r) => r.state === 'alone' && r.aloneUntested) && (
              <span className="hm__grey">{t('v2.rooms.untested')}</span>
            )}
            {notWatched > 0 && (
              <span className="hm__grey">{t('v2.home.roomsCardNotWatched', { n: formatCount(notWatched, language) })}</span>
            )}
          </span>
        </>
      )}
    </button>
  );
}

/** The pickup log today: pickups so far, then what needs a person. Nothing
 *  here names a child or an adult. */
function PickupCard({ pickup }: { pickup: PickupData }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { summary, figures, doors, failed } = pickup;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('pickup'))}>
      <CardHead name={t('v2.home.pickupCard')} />
      {doors === 0 ? (
        <span className="hm__sub">{t(pickup.noType ? 'v2.home.pickupNoType' : 'v2.home.pickupNoDoor')}</span>
      ) : summary === null ? (
        <span className="hm__sub">{failed ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : (
        <>
          <span className="hm__big">
            <b className={figures && figures.notAuthorised > 0 ? 'hm__red' : undefined}>{formatCount(summary.pickups, language)}</b>
            <span>{t('v2.home.pickupCardSoFar')}</span>
          </span>
          <span className="hm__facts">
            {figures && figures.notAuthorised > 0 && (
              <span className="hm__red">{t('v2.home.pickupCardNotAuth', { n: formatCount(figures.notAuthorised, language) })}</span>
            )}
            {figures && figures.waiting > 0 && (
              <span className="hm__amber">{t('v2.home.pickupWaiting', { n: formatCount(figures.waiting, language) })}</span>
            )}
            {summary.childrenEnrolled > 0 && (
              <span className="hm__grey">
                {t('v2.home.pickupCardCollected', {
                  n: formatCount(summary.childrenCollected, language),
                  total: formatCount(summary.childrenEnrolled, language),
                })}
              </span>
            )}
            <span className="hm__grey">{t('v2.home.pickupCardUnknown')}</span>
          </span>
        </>
      )}
    </button>
  );
}

/** Manager only. Each card asks for itself and fails alone. */
function StaffCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const today = useToday();
  const day = useAsync(() => getAttendanceToday(today, 'Staff'), [today], null, 15_000);
  const data = day.data;
  const pct = (n: number, of: number) => `${(n / of) * 100}%`;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('attendance'))}>
      <CardHead name={t('v2.home.staffToday')} />
      {data === null ? (
        <span className="hm__sub">{day.error ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : data.kind === 'unavailable' ? (
        <span className="hm__sub">
          {t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody')}
        </span>
      ) : (
        <>
          <span className="hm__big">
            <b>{formatCount(data.present - data.late, language)}</b>
            <span>{t('v2.home.staffOnTime', { expected: formatCount(data.expected, language) })}</span>
          </span>
          <span className="hm__bar hm__bar--staff" dir="ltr" aria-hidden="true">
            <i style={{ width: pct(data.present - data.late, data.expected) }} />
            <i className="hm__bar--late" style={{ width: pct(data.late, data.expected) }} />
            <i className="hm__bar--absent" style={{ width: pct(data.absent, data.expected) }} />
            <i className="hm__bar--excused" style={{ width: pct(data.excused, data.expected) }} />
          </span>
          <span className="hm__facts">
            <span className="hm__amber">{t('v2.home.late', { count: formatCount(data.late, language) })}</span>
            <span className="hm__red">{t('v2.home.staffNotArrived', { count: formatCount(data.absent, language) })}</span>
            <span className="hm__grey">{t('v2.home.staffExcused', { count: formatCount(data.excused, language) })}</span>
          </span>
        </>
      )}
    </button>
  );
}

/** Teacher's card: people inside a danger area right now, from the zones' own
 *  status. A zone whose camera or detector is not answering is not counted as
 *  empty: the card says how many could not be checked. */
function DangerCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const zones = useAsync(() => getZoneCards(language), [language], null, 15_000);
  const data = zones.data;
  const watched = (data ?? []).filter((z) => !z.deleted && (z.status === 'personInZone' || z.status === 'clear'));
  const blind = (data ?? []).filter((z) => !z.deleted && (z.status === 'cameraOffline' || z.status === 'detectorStopped'));
  const inside = watched.filter((z) => z.status === 'personInZone');
  const breaches = useAsync(() => getBreaches('today', language), [language], null, 15_000);
  const since = inside.length > 0 ? insideSince(inside[0], breaches.data ?? []) : null;
  const people = inside.reduce((sum, z) => sum + (z.inZoneNow ?? 0), 0);

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('intrusion'))}>
      <CardHead name={t('v2.home.dangerTitle')} />
      {data === null ? (
        <span className="hm__sub">{zones.error ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : watched.length === 0 ? (
        <span className="hm__sub">{t('v2.home.dangerNone')}</span>
      ) : (
        <>
          <span className="hm__big">
            <b className={people > 0 ? 'hm__red' : undefined}>{formatCount(people, language)}</b>
            <span>{t('v2.home.dangerInside')}</span>
          </span>
          {inside.length > 0 && (
            <span className="hm__facts">
              <span className="hm__red">{since
                ? t('v2.home.dangerInSince', { area: inside[0].name, at: since })
                : t('v2.home.dangerIn', { area: inside[0].name })}</span>
            </span>
          )}
        </>
      )}
      {data !== null && blind.length > 0 && (
        <span className="hm__sub">{t('v2.home.dangerBlind', { count: formatCount(blind.length, language) })}</span>
      )}
    </button>
  );
}

/* ------------------------------------------------------ needs attention */

/** The feed, only when it can be vouched for. An empty list from a feed that
 *  is not running is not an all-clear, so in every other state this says what
 *  it cannot know (the same rule as the bell). */
function Attention({ alerts }: { alerts: AlertFeed }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  // One list: the feed that decides "ready" also supplies the items. An item
  // acknowledged here leaves at once, so the count and the all-clear follow
  // the list rather than the next poll.
  const { feed, line, homeItems: feedItems } = alerts;
  const { acknowledge } = useAttention();
  const noCameras = useNoCameras();
  const [gone, setGone] = useState<string[]>([]);
  const items = feedItems.filter((i) => !gone.includes(i.id));
  const ready = feed === 'ready';

  return (
    <section className="hm__attn" aria-labelledby="home-attention">
      <div className="hm__attnhead" id="home-attention">
        {t('v2.home.attention')}
        {ready && (
          <>
            {' '}
            <span>
              · {items.length === 1
                ? t('v2.home.attnCountOne')
                : t('v2.home.attnCount', { count: formatCount(items.length, language) })}
            </span>
          </>
        )}
      </div>
      {!ready ? (
        <div
          className={`hm__empty${feed === 'down' ? ' hm__empty--bad' : feed === 'checking' ? '' : ' hm__empty--warn'}`}
          role="status"
        >
          {line.title}
        </div>
      ) : items.length === 0 ? (
        noCameras
          ? <div className="hm__empty">{t('v2.setup.noCamTitle')}</div>
          : <div className="hm__empty">✓ {t('v2.home.attnNone')}</div>
      ) : (
        <div className="hm__alerts">
          {items.map((item) => (
            <div className="hm__alert" key={item.id}>
              {/* The item itself, not just its page: the link the bell opens. */}
              <button
                type="button"
                className="hm__open"
                onClick={() => navigate(item.link, { state: { autoRun: true } })}
              >
                <span className="hm__tagrow">
                  <span className={`ptag ptag--${item.tone}`}>{item.kind}</span>
                  {item.time && <span className="hm__time">{item.time}</span>}
                </span>
                <span className="hm__atitle">{item.title}</span>
                {item.said && <span className="hm__asub">{item.said}</span>}
              </button>
              <span className="hm__actions">
                {item.consoleOnly ? (
                  <span className="hm__asub">{item.action}</span>
                ) : (
                  <button type="button" onClick={() => navigate(item.link, { state: { autoRun: true } })}>
                    {item.action} <span className="mirror-rtl" aria-hidden="true">→</span>
                  </button>
                )}
                {/* Takes the item off Home under the signed-in name. It changes
                    nothing else: a knife still waits for its verdict. */}
                <button
                  type="button"
                  onClick={() => void acknowledge(item.id).then((done) => {
                    if (done) {
                      setGone((g) => [...g, item.id]);
                      toast.show(t('home.acknowledged'));
                    }
                  })}
                >
                  {t('attention.acknowledge')}
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
