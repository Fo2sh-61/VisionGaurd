import { useEffect, useState, type ReactNode } from 'react';
import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { kindLabel, kindTone, placeLabel, secondsText } from '@/app/incidentsView';
import { iconFor } from '@/app/navigation';
import { needsCheck, relationLabel } from '@/app/pickupView';
import { valueText } from '@/app/reportView';
import { dayBars, daySpan, rangeText, ratioText, roomTotals, segmentOffset } from '@/app/roomsView';
import {
  dayFull, dayMonth, dayRange, weekdayName,
  type ActionId, type SearchResult, type SearchSource,
} from '@/app/searchView';
import {
  SECTIONS, WEEK, dayName, drawnCtx, pathWord, settingsFor, type SettingOption,
} from '@/app/settingsIndex';
import { usePreviewRead, type PreviewRead } from '@/app/usePreviewRead';
import { getDailyReport, getProfile, getWeeklyReport } from '@/services/api';
import {
  formatClock, formatCount, formatDayMonthYear, formatEventTime, formatPercent, formatTime,
} from '@/services/format';
import type { Incident, PickupRow, ReportBase } from '@/services/wire';
import type { Point } from '@/services/wire';
import type { Camera } from '@/types';
import {
  CAMERA_GLYPH, Glyph, KindGlyph, cameraUp, initials, pageIcon, stillUrl, stillsBlocked, zonedInstant,
} from './parts';

/** The panel to the right of the list: what the active result is, a few facts
 *  the console already holds, and what Enter and Ctrl+Enter will do (spec 038,
 *  search everything, S-D4, S-D5, S-D7, S-D9).
 *
 *  Honesty: a fact with nothing behind it is shown grey ("No record"), never
 *  hidden and never guessed. Camera pictures are stills, refreshed every few
 *  seconds, never the live frame, so no recognition box and no name can show. */

const STILL_MS = 5_000;

export interface PreviewCtx {
  t: Translate;
  language: Language;
  admin: boolean;
  today: string;
  /** The site's IANA time zone, for clock times the console only holds as UTC. */
  timezone: string;
  /** The theme, for the current value of Dark mode and its choices. */
  dark: boolean;
  source: SearchSource | null;
}

const KICKER: Record<SearchResult['kind'], MessageKey> = {
  camera: 'v2.search.kickerCamera', room: 'v2.search.kickerRoom', staff: 'v2.search.kickerStaff',
  child: 'v2.search.kickerChild', adult: 'v2.search.kickerAdult', incident: 'v2.search.kickerIncident',
  report: 'v2.search.kickerReport', day: 'v2.search.kickerDay', setting: 'v2.search.kickerSetting',
  action: 'v2.search.kickerAction', page: 'v2.search.kickerPage',
};

const ACTION_TEXT: Record<ActionId, { steps: MessageKey[]; dest: MessageKey; title: MessageKey }> = {
  'add-camera': { title: 'v2.search.actionAddCamera', dest: 'v2.search.destAddCamera',
    steps: ['v2.search.addCameraS1', 'v2.search.addCameraS2', 'v2.search.addCameraS3'] },
  'add-child': { title: 'v2.search.actionAddChild', dest: 'v2.search.destAddChild',
    steps: ['v2.search.addChildS1', 'v2.search.addChildS2', 'v2.search.addChildS3'] },
  'draw-room': { title: 'v2.search.actionDrawRoom', dest: 'v2.search.destDrawRoom',
    steps: ['v2.search.drawRoomS1', 'v2.search.drawRoomS2', 'v2.search.drawRoomS3'] },
  'roll-call': { title: 'v2.search.actionRollCall', dest: 'v2.search.destRollCall',
    steps: ['v2.search.rollCallS1', 'v2.search.rollCallS2', 'v2.search.rollCallS3'] },
};

/** The two button labels for a result. A second is named only when it exists. */
export function buttonLabels(
  r: SearchResult, admin: boolean, t: Translate,
): { first: string; second: string | null } {
  const has = r.second !== null;
  switch (r.kind) {
    case 'camera':
      return { first: t(cameraUp(r.camera) ? 'v2.search.btnOpenLive' : 'v2.search.btnOpenCamera'),
        second: has ? t('v2.search.btnOpenRoom') : null };
    case 'room': return { first: t('v2.search.btnOpenRoom'), second: has ? t('v2.search.btnOpenLive') : null };
    case 'staff': return { first: t('v2.search.btnOpenAttendance'), second: has ? t('v2.search.btnOpenPeople') : null };
    case 'child':
      return admin
        ? { first: t('v2.search.btnOpenPeople'), second: has ? t('v2.search.btnOpenPickup') : null }
        : { first: t('v2.search.btnOpenPickup'), second: null };
    case 'adult': return { first: t('v2.search.btnOpenPeople'), second: null };
    case 'incident': return { first: t('v2.search.btnOpenIncident'), second: has ? t('v2.search.btnPlayClip') : null };
    case 'report': return { first: t('v2.search.btnOpenReport'), second: null };
    case 'day': return { first: t('v2.search.btnOpenDay'), second: null };
    case 'setting': return { first: t('v2.search.btnOpenSettings'), second: null };
    case 'action': return { first: t(ACTION_TEXT[r.action].title), second: null };
    case 'page': return { first: t('v2.search.btnOpenPage'), second: null };
  }
}

export function SearchPreview({ result: r, ctx, onRun }: {
  result: SearchResult;
  ctx: PreviewCtx;
  onRun: (which: 'primary' | 'second') => void;
}) {
  const { t, admin } = ctx;
  const labels = buttonLabels(r, admin, t);
  return (
    <aside className="sr-p" aria-label={t(KICKER[r.kind])}>
      <div className="sr-p__body">
        <Body r={r} ctx={ctx} />
      </div>
      <div className="sr-p__btns">
        <button type="button" className="sr-p__btn sr-p__btn--main" onClick={() => onRun('primary')} tabIndex={-1}>
          <span>{labels.first}</span><kbd dir="ltr">Enter</kbd>
        </button>
        {labels.second && (
          <button type="button" className="sr-p__btn" onClick={() => onRun('second')} tabIndex={-1}>
            <span>{labels.second}</span><kbd dir="ltr">Ctrl Enter</kbd>
          </button>
        )}
      </div>
    </aside>
  );
}

/* ---------- pieces ---------- */

type Tone = 'good' | 'warn' | 'bad' | 'flat';

const Pill = ({ tone, children }: { tone: Tone; children: ReactNode }) =>
  <span className={`sr-p__pill sr-p__pill--${tone}`}>{children}</span>;

const Kicker = ({ k, ctx, pill }: { k: SearchResult['kind']; ctx: PreviewCtx; pill?: ReactNode }) => (
  <div className="sr-p__kicker"><span>{ctx.t(KICKER[k])}</span>{pill}</div>
);

function Fact({ label, children, quiet = false }: { label: string; children: ReactNode; quiet?: boolean }) {
  return (
    <div className="sr-p__fact">
      <span className="sr-p__fl">{label}</span>
      <span className={`sr-p__fv${quiet ? ' sr-p__fv--quiet' : ''}`} dir="auto">{children}</span>
    </div>
  );
}

const Stats = ({ items }: { items: { label: string; value: string }[] }) => (
  <div className="sr-p__stats">
    {items.map((s) => (
      <div key={s.label} className="sr-p__stat">
        <span className="sr-p__sv" dir="auto">{s.value}</span>
        <span className="sr-p__sl">{s.label}</span>
      </div>
    ))}
  </div>
);

function Ident({ visual, title, sub, chips }: {
  visual?: ReactNode; title: string; sub?: string; chips?: string[];
}) {
  return (
    <div className="sr-p__ident">
      {visual}
      <div className="sr-p__id-text">
        <div className="sr-p__title" dir="auto">{title}</div>
        {sub && <div className="sr-p__sub" dir="auto">{sub}</div>}
        {chips && chips.length > 0 && (
          <div className="sr-p__chips">{chips.map((c) => <span key={c} className="sr-p__chip">{c}</span>)}</div>
        )}
      </div>
    </div>
  );
}

/** A picture frame for a still. Offline, broken or absent: the glyph, no frame.
 *  The time at the top end is the camera's own last-picture time on the site's
 *  clock, never the moment this still was fetched: a dropped stream answers
 *  with its last good frame, which must not read as taken now. No time on
 *  record, no clock. */
function Still({ camera, tag, tz, big = true, polygon }: {
  camera: Camera; tag?: string; tz?: string; big?: boolean;
  /** A saved shape (fractions of the frame) drawn over the picture, dashed.
   *  A saved geometry, not a recognition result: no box, no name. */
  polygon?: Point[];
}) {
  const [tick, setTick] = useState(() => Date.now());
  const [broken, setBroken] = useState(false);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    setBroken(false);
    setSize(null);
    const timer = setInterval(() => setTick(Date.now()), STILL_MS);
    return () => clearInterval(timer);
  }, [camera.id]);
  const up = cameraUp(camera);
  const url = up ? stillUrl(camera, tick, big ? 640 : 240) : null;
  const shown = !!url && !broken;
  const clock = shown && big && tz && camera.lastPictureUtc
    ? formatClock(zonedInstant(camera.lastPictureUtc, tz)) : undefined;
  return (
    <div className={`sr-p__hero${big ? '' : ' sr-p__hero--sm'}`}>
      {shown
        ? (
          <img src={url} alt="" onError={() => setBroken(true)}
            onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
        )
        : <span className="sr-p__hero-glyph"><Glyph d={CAMERA_GLYPH} size={big ? 34 : 20} /></span>}
      {shown && size && polygon && polygon.length >= 3 && (
        // "slice" crops the same way the picture's object-fit: cover does.
        <svg className="sr-p__room" aria-hidden="true" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="xMidYMid slice">
          <polygon points={polygon.map((p) => `${p.x * size.w},${p.y * size.h}`).join(' ')}
            vectorEffect="non-scaling-stroke" />
        </svg>
      )}
      {tag && <span className="sr-p__tag"><i className={`sr__dot sr__dot--static${up ? '' : ' sr__dot--off'}`} />{tag}</span>}
      {clock && <span className="sr-p__clock" dir="ltr">{clock}</span>}
    </div>
  );
}

const incidentDate = (i: Incident) =>
  new Date(Date.parse(i.raisedAt.utc) + i.raisedAt.tzOffsetMinutes * 60_000).toISOString().slice(0, 10);

/** The words for a read that has not finished or did not work. */
const ReadNote = ({ read, ctx }: { read: PreviewRead<unknown>; ctx: PreviewCtx }) =>
  read.state === 'loading'
    ? <div className="sr-p__note sr-p__note--plain" role="status">{ctx.t('v2.search.loadingOne')}</div>
    : read.state === 'failed'
      ? <div className="sr-p__note sr-p__note--plain" role="status">{ctx.t('v2.search.readFailed')}</div>
      : null;

/* ---------- the body per kind ---------- */

function Body({ r, ctx }: { r: SearchResult; ctx: PreviewCtx }) {
  switch (r.kind) {
    case 'camera': return <CameraBody r={r} ctx={ctx} />;
    case 'room': return <RoomBody r={r} ctx={ctx} />;
    case 'staff': case 'child': case 'adult': return <PersonBody r={r} ctx={ctx} />;
    case 'incident': return <IncidentBody r={r} ctx={ctx} />;
    case 'report': return <ReportBody r={r} ctx={ctx} />;
    case 'day': return <DayBody r={r} ctx={ctx} />;
    case 'setting': return <SettingBody r={r} ctx={ctx} />;
    case 'action': return <ActionBody r={r} ctx={ctx} />;
    case 'page': return <PageBody r={r} ctx={ctx} />;
  }
}

function CameraBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'camera' }>; ctx: PreviewCtx }) {
  const { t, language, source, timezone } = ctx;
  const c = r.camera;
  const up = cameraUp(c);
  const area = c.area ?? '';
  const others = area
    ? (source?.cameras ?? []).filter((o) => o.id !== c.id && o.area === area).slice(0, 3) : [];
  const pill = (
    <Pill tone={c.switchedOff ? 'flat' : up ? 'good' : 'bad'}>
      {t(c.switchedOff ? 'v2.search.camSwitchedOff' : up ? 'v2.search.camOnline' : 'v2.search.camOffline')}
    </Pill>
  );
  // The last picture's time on the site's own clock, or nothing: no guessed zone.
  const last = c.lastPictureUtc ? zonedInstant(c.lastPictureUtc, timezone) : null;
  // The console holds a head count only for the room this camera watches.
  const inView = r.room?.sources.peopleInView ?? null;
  const people = inView ? rangeText(inView, language) : null;
  return (
    <>
      <Kicker k="camera" ctx={ctx} pill={pill} />
      <Still camera={c} tz={timezone} tag={up ? t('v2.search.camStill') : undefined} />
      {!up && <div className="sr-p__note">{t('v2.search.camNoPicture')}</div>}
      {up && stillsBlocked() && <div className="sr-p__note sr-p__note--plain">{t('v2.search.pairedNoPicture')}</div>}
      <Ident title={c.name} sub={r.subtitle} />
      <div className="sr-p__facts">
        {area && <Fact label={t('v2.search.factLocation')}>{area}</Fact>}
        {!up ? (
          <Fact label={t('v2.search.factLastPicture')} quiet={!last}>
            {last ? formatEventTime(last, language) : t('v2.search.noRecord')}
          </Fact>
        ) : (
          <Fact label={t('v2.search.factPeopleInView')} quiet={!people}>
            {people ?? t('v2.search.notCounted')}
          </Fact>
        )}
        {/* The roster holds no face-recognition flag, so none is claimed. */}
        <Fact label={t('v2.search.factFaceRecognition')} quiet>{t('v2.search.noValue')}</Fact>
      </div>
      {others.length > 0 && (
        <>
          <div className="sr-p__h">{t('v2.search.camOthers', { place: area })}</div>
          <div className="sr-p__strip">
            {others.map((o) => (
              <div key={o.id} className="sr-p__mini">
                <Still camera={o} big={false} />
                <span className="sr-p__mini-name" dir="auto">
                  <i className={`sr__dot sr__dot--static${cameraUp(o) ? '' : ' sr__dot--off'}`} />{o.name}
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  );
}

const BAR_CLASS: Record<string, string> = {
  withTeacher: 'ok', alone: 'bad', cantConfirm: 'warn', noOneSeen: 'quiet',
};

function RoomBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'room' }>; ctx: PreviewCtx }) {
  const { t, language, source, timezone } = ctx;
  const { room, camera } = r;
  const range = rangeText(room.children, language);
  const ratio = ratioText(room, language);
  const sup = room.supervisedToday;
  const staff = room.sources.staffByFace;
  const incidentsOk = !!source && !source.failed.includes('incidents');
  const last = (source?.incidents ?? [])
    .filter((i) => i.placeKind === 'room' && i.placeId === room.id)
    .sort((a, b) => Date.parse(b.raisedAt.utc) - Date.parse(a.raisedAt.utc))[0];
  const tone: Tone = room.state === 'withTeacher' ? 'good' : room.state === 'alone' ? 'bad'
    : room.state === 'cantConfirm' ? 'warn' : 'flat';

  // Today's strip, from the room's own segments: what it was, stretch by stretch.
  const nowMs = Date.now();
  const profile = source?.profile ?? null;
  const span = daySpan(room, profile ? { from: profile.hoursFrom, to: profile.hoursTo } : null, nowMs);
  const bars = dayBars(room, span, nowMs);
  const offset = segmentOffset(room);
  const clock = (ms: number) => formatTime({ utc: new Date(ms).toISOString(), tzOffsetMinutes: offset }, language);
  const later = bars.find((b) => b.kind === 'later');
  const startMs = span?.start ?? bars[0]?.fromMs;
  return (
    <>
      <Kicker k="room" ctx={ctx} pill={<Pill tone={tone}>{r.stateText}</Pill>} />
      {camera && (
        <Still camera={camera} tz={timezone} polygon={room.polygon}
          tag={cameraUp(camera) ? t('v2.search.camStill') : undefined} />
      )}
      {camera && cameraUp(camera) && stillsBlocked()
        && <div className="sr-p__note sr-p__note--plain">{t('v2.search.pairedNoPicture')}</div>}
      <Ident
        visual={<span className="sr-p__icon"><Glyph d={iconFor('rooms')} size={22} /></span>}
        title={room.name}
        sub={room.since
          ? t('v2.search.roomSince', { state: r.stateText, time: formatTime(room.since, language) })
          : r.stateText} />
      <Stats items={[
        { label: t('v2.search.statChildren'), value: range ?? '—' },
        { label: t('v2.search.statCapacity'), value: formatCount(room.places, language) },
        { label: t('v2.search.statRatio'), value: ratio ?? '—' },
      ]} />
      <div className="sr-p__bar">
        <div className="sr-p__bar-top">
          <span>{t('v2.search.statSupervised')}</span>
          <b>{sup === null ? t('v2.search.notMeasured') : formatPercent(sup, language, 0)}</b>
        </div>
        {bars.length > 0 ? (
          <>
            <div className="sr-p__track sr-p__track--seg" role="img"
              aria-label={sup === null ? t('v2.search.notMeasured') : formatPercent(sup, language, 0)}>
              {bars.map((b) => (
                <i key={`${b.kind}-${b.fromMs}`} className={`sr-p__seg sr-p__seg--${BAR_CLASS[b.kind] ?? 'blank'}`}
                  style={{ inlineSize: `${b.width * 100}%` }} />
              ))}
            </div>
            <div className="sr-p__times">
              <bdi dir="ltr">{startMs !== undefined ? clock(startMs) : ''}</bdi>
              <span className="sr-p__now" style={later ? { insetInlineStart: `${later.left * 100}%` } : undefined}>
                {t('v2.search.timeNow')}
              </span>
            </div>
            <div className="sr-p__legend">
              <span><i className="sr-p__seg--ok" />{t('v2.search.legendSupervised')}</span>
              <span><i className="sr-p__seg--bad" />{t('v2.search.legendAlone')}</span>
              <span><i className="sr-p__seg--warn" />{t('v2.search.legendUnconfirmed')}</span>
              <span><i className="sr-p__seg--quiet" />{t('v2.search.legendNoOne')}</span>
            </div>
          </>
        ) : sup !== null && (
          <>
            <div className="sr-p__track">
              <i style={{ inlineSize: `${Math.round(Math.min(1, Math.max(0, sup)) * 100)}%` }} />
            </div>
            <div className="sr-p__hint">{t('v2.search.notSplit')}</div>
          </>
        )}
      </div>
      <div className="sr-p__facts">
        <Fact label={t('v2.search.factStaff')} quiet={!staff}>
          {staff === null ? t('v2.search.notCounted')
            : staff === 0 ? t('v2.search.noneWord') : formatCount(staff, language)}
        </Fact>
        {/* Read for a Manager's last 7 days, a Teacher's today: "none" says which. */}
        <Fact label={t('v2.search.factLastIncident')} quiet={!last}>
          {last ? `${kindLabel(t, last.kind)} · ${formatEventTime(last.raisedAt, language)}`
            : !incidentsOk ? t('v2.search.notCounted')
              : t(ctx.admin ? 'v2.search.noneWeek' : 'v2.search.noneToday')}
        </Fact>
      </div>
    </>
  );
}

/** The pickup rows that are about one person today, oldest first. */
const rowsOf = (source: SearchSource | null, match: (p: PickupRow) => boolean): PickupRow[] =>
  (source?.pickups ?? []).filter((p) => match(p)).sort((a, b) => Date.parse(a.at.utc) - Date.parse(b.at.utc));

function PersonBody({ r, ctx }: {
  r: Extract<SearchResult, { kind: 'staff' | 'child' | 'adult' }>; ctx: PreviewCtx;
}) {
  const { t, language, admin, source } = ctx;
  const person = r.person;
  const chipKey: MessageKey = r.kind === 'staff' ? 'v2.search.kindStaff'
    : r.kind === 'child' ? 'v2.search.kindChild' : 'v2.search.kindAdult';
  // The kind, then the room they are filed in; never the same word twice.
  const kindChip = t(chipKey);
  const chips = [kindChip, ...(admin && r.subtitle && r.subtitle !== kindChip ? [r.subtitle] : [])];
  const avatar = <span className="sr-p__avatar" aria-hidden="true">{initials(r.title, language)}</span>;
  const pill = r.kind === 'staff' && person?.today
    ? <Pill tone={person.todayTone === 'good' ? 'good' : person.todayTone === 'warn' ? 'warn'
      : person.todayTone === 'bad' ? 'bad' : 'flat'}>{person.today}</Pill>
    : null;

  // An adult's "may collect" list and a child's authorised adults need the
  // person's profile: read only now that this row is the active one.
  const needsProfile = admin && !!person && (r.kind === 'adult' || r.kind === 'child');
  const profile = usePreviewRead(needsProfile && person ? `profile:${person.id}` : null,
    () => getProfile(person!.id));
  const read = profile.state === 'ready' ? profile.data : null;

  const pickupsRead = source?.pickupsRead === true;
  let rows: PickupRow[] = [];
  if (r.kind === 'child') {
    const id = person?.id ?? r.pickup?.childId ?? null;
    rows = rowsOf(source, (p) => !p.childRemoved && (id !== null ? p.childId === id : p.childName === r.name));
  } else if (r.kind === 'adult' && person) {
    rows = rowsOf(source, (p) => !p.adultRemoved && p.adultId === person.id);
  }

  const timeline = (what: (p: PickupRow) => string) => (
    <>
      <div className="sr-p__h">{t('v2.search.timelineToday')}</div>
      {pickupsRead ? (
        <ul className="sr-p__tl">
          {rows.map((p) => {
            // The Pickup page's own rule: not authorised and not yet checked.
            const unsure = needsCheck(p);
            return (
              <li key={p.id}>
                <i className={`sr-p__tl-dot${unsure ? ' sr-p__tl-dot--warn' : ''}`} />
                <span dir="auto">
                  {`${formatTime(p.at, language)} · ${what(p)}${unsure ? ` ${t('v2.search.tlAwaiting')}` : ''}`}
                </span>
              </li>
            );
          })}
          {(r.kind === 'child' ? !rows.some((p) => p.kind === 'pickup') : rows.length === 0) && (
            <li className="sr-p__tl--quiet">
              <i className="sr-p__tl-dot" />
              <span>{t(r.kind === 'child' && rows.length > 0 ? 'v2.search.tlNoPickup' : 'v2.search.tlNotSeen')}</span>
            </li>
          )}
        </ul>
      ) : <div className="sr-p__note sr-p__note--plain">{t('v2.search.notCounted')}</div>}
    </>
  );

  const childLine = (p: PickupRow) => {
    const adult = p.adultName;
    return p.kind === 'arrival'
      ? (adult ? t('v2.search.tlArrived', { adult }) : t('v2.search.tlArrivedBare'))
      : (adult ? t('v2.search.tlCollected', { adult }) : t('v2.search.tlCollectedBare'));
  };
  const adultLine = (p: PickupRow) => (p.kind === 'arrival'
    ? t('v2.search.tlDropped', { child: p.childName })
    : t('v2.search.tlCollectedChild', { child: p.childName }));

  return (
    <>
      <Kicker k={r.kind} ctx={ctx} pill={pill} />
      <Ident visual={avatar} title={r.title} chips={chips} />
      {r.kind === 'child' && (
        <>
          {timeline(childLine)}
          {!admin && (
            <div className="sr-p__facts">
              <Fact label={t('v2.search.factSource')}>{t('v2.search.sourcePickup')}</Fact>
            </div>
          )}
        </>
      )}
      {admin && r.kind === 'child' && person && (
        <>
          <div className="sr-p__h">{t('v2.search.authorisedAdults')}</div>
          <ReadNote read={profile} ctx={ctx} />
          {read && (read.collectedBy.length > 0 ? (
            <div className="sr-p__faces">
              {read.collectedBy.map((a) => (
                <span key={a.adultId} className="sr-p__face">
                  <span className="sr-p__face-av" aria-hidden="true">{initials(a.adultName, language)}</span>
                  <span className="sr-p__face-tx" dir="auto">
                    <b>{a.adultName}</b>
                    {relationLabel(t, a.relation) && <small>{relationLabel(t, a.relation)}</small>}
                  </span>
                </span>
              ))}
            </div>
          ) : (
            <div className="sr-p__facts">
              <Fact label={t('v2.search.authorisedAdults')} quiet>{t('v2.search.noneLinked')}</Fact>
            </div>
          ))}
        </>
      )}
      {r.kind === 'adult' && (
        <>
          <div className="sr-p__h">{t('v2.search.mayCollect')}</div>
          <ReadNote read={profile} ctx={ctx} />
          {read && (read.mayCollect.length > 0 ? (
            <ul className="sr-p__list">
              {read.mayCollect.map((c) => (
                <li key={c.childId}>
                  <span dir="auto">{c.childName}</span>
                  <span className={c.validUntil ? '' : 'sr-p__fv--quiet'}>
                    {c.validUntil
                      ? t('v2.search.until', { date: formatDayMonthYear(c.validUntil, language) })
                      : t('v2.search.noEndDate')}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="sr-p__facts">
              <Fact label={t('v2.search.mayCollect')} quiet>{t('v2.search.noneLinked')}</Fact>
            </div>
          ))}
          {timeline(adultLine)}
        </>
      )}
      {admin && person && (
        <div className="sr-p__facts">
          <Fact label={t('v2.search.factLastSeen')} quiet={!person.lastSeen}>
            {person.lastSeen || t('v2.search.noRecord')}
          </Fact>
          <Fact label={t('v2.search.factPhotos')} quiet={person.photos === 0}>
            {person.photos === 0 ? t('v2.search.noneOnFile')
              : t(person.photos === 1 ? 'v2.search.photoOne' : 'v2.search.photosN', { n: formatCount(person.photos, language) })}
          </Fact>
        </div>
      )}
    </>
  );
}

/** One line for what happened, from the incident's own place and length. */
function incidentLine(i: Incident, ctx: PreviewCtx): string {
  const { t, language } = ctx;
  const place = placeLabel(t, i);
  const lasted = i.endedAt ? (Date.parse(i.endedAt.utc) - Date.parse(i.raisedAt.utc)) / 1000 : null;
  switch (i.kind) {
    case 'danger': return t('v2.search.descDanger', { place });
    case 'alone':
      return lasted !== null && lasted >= 1
        ? t('v2.search.descAlone', { len: secondsText(t, language, lasted) })
        : t('v2.search.descAloneOn', { time: formatTime(i.raisedAt, language) });
    case 'unconfirmed': return t('v2.search.descUnconfirmed', { place });
    // The target the incident was raised against is not stored with it, and
    // today's ratio is not that target, so no figure is quoted.
    case 'ratio': return t('v2.search.descRatioBare');
    case 'camera': return t('v2.search.descCamera', { place });
    case 'notAuthorised': return t('v2.search.descNotAuth', { place });
    case 'notSure': return t('v2.search.descNotSure', { place });
    case 'unknownAdult': return t('v2.search.descUnknown', { place });
    case 'rollCall': return t('v2.search.descRollCall');
  }
}

function IncidentBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'incident' }>; ctx: PreviewCtx }) {
  const { t, language, admin } = ctx;
  const i = r.incident;
  const tone = kindTone(i.kind);
  const pill = (
    <Pill tone={i.status === 'open' ? 'bad' : i.status === 'resolved' ? 'good' : 'flat'}>
      {t(i.status === 'open' ? 'v2.search.statusOpen'
        : i.status === 'resolved' ? 'v2.search.statusResolved' : 'v2.search.statusAck')}
    </Pill>
  );
  const ack = i.acknowledged;
  return (
    <>
      <Kicker k="incident" ctx={ctx} pill={pill} />
      {/* The clip's own thumbnail. The console holds no box for where in the
          picture it happened, so none is drawn. */}
      <div className="sr-p__hero sr-p__hero--clip">
        {i.clip?.thumbnailUrl ? <img src={i.clip.thumbnailUrl} alt="" /> : null}
        {i.clip
          ? (
            <>
              <span className="sr-p__play" aria-hidden="true">▶</span>
              <span className="sr-p__tag">
                {t('v2.search.clipTag', { len: secondsText(t, language, i.clip.durationSeconds) })}
              </span>
              <span className="sr-p__clock" dir="ltr">{formatTime(i.clip.startsAt, language)}</span>
            </>
          )
          : <span className="sr-p__nohero">{t('v2.search.noClip')}</span>}
      </div>
      <Ident
        visual={(
          <span className={`sr-p__icon sr__tile--${tone === 'bad' ? 'bad' : tone === 'warn' ? 'warn' : 'flat'}`}>
            <KindGlyph kind={i.kind} size={22} />
          </span>
        )}
        title={`${kindLabel(t, i.kind)} · ${placeLabel(t, i)}`} />
      <div className="sr-p__desc" dir="auto">{incidentLine(i, ctx)}</div>
      <div className="sr-p__facts">
        <Fact label={t('v2.search.factStarted')}>{formatEventTime(i.raisedAt, language)}</Fact>
        <Fact label={t('v2.search.factEnded')} quiet={!i.endedAt}>
          {i.endedAt ? formatEventTime(i.endedAt, language) : t('v2.search.ongoing')}
        </Fact>
        <Fact label={t('v2.search.factAckBy')} quiet={!ack}>
          {ack ? t('v2.search.ackBy', { who: ack.by, time: secondsText(t, language, ack.seconds) })
            : t('v2.search.notAck')}
        </Fact>
        {admin && (
          <Fact label={t('v2.search.factNote')} quiet={!i.note}>
            {i.note ? i.note.text : t('v2.search.noneWord')}
          </Fact>
        )}
      </div>
    </>
  );
}

function ReportBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'report' }>; ctx: PreviewCtx }) {
  const { t, language, today, source } = ctx;
  const item = r.item;
  const pill = item
    ? <Pill tone={item.final ? 'good' : 'warn'}>{t(item.final ? 'v2.search.reportFinal' : 'v2.search.reportInProgress')}</Pill>
    : r.inProgress ? <Pill tone="warn">{t('v2.search.reportInProgress')}</Pill> : null;
  const period = r.from === r.to
    ? dayFull(r.from, language)
    : `${weekdayName(r.from, language)} ${dayMonth(r.from, language)} – ${weekdayName(r.to, language)} ${dayMonth(r.to, language)}`;
  const email = !item ? null
    : item.notice === 'sent' ? t('v2.search.emailSent')
      : item.notice === 'notDue' ? t('v2.search.emailNotDue') : t('v2.search.emailNotSent');

  // The figures need the report itself: read it only for one that is final
  // (listed as final, or a period already over), and only now that it is active.
  const finished = item ? item.final : !!today && r.to < today;
  // Reading a report is recorded in the audit log as a view, so it is read
  // only when the person asks, never because the row was passed over.
  const readKey = `report:${r.report}:${r.from}`;
  const [asked, setAsked] = useState<string | null>(null);
  useEffect(() => { setAsked(null); }, [readKey]);
  const loaded = usePreviewRead<ReportBase>(finished && asked === readKey ? readKey : null,
    () => (r.report === 'daily' ? getDailyReport(r.from) : getWeeklyReport(r.from)));
  const figure = (key: 'supervision' | 'alone' | 'pickups'): string => {
    if (loaded.state !== 'ready') return '—';
    const m = loaded.data.measures.find((x) => x.key === key);
    return m && m.state === 'live' && m.value.value !== null
      ? valueText(t, language, key, m.value.value) : '—';
  };
  // "Due at" is only true while the period is not over. A finished one with no
  // generated time on record says so quietly.
  const over = !!today && r.to < today;
  const due = !over ? (r.report === 'daily' ? source?.reportTimes?.daily : source?.reportTimes?.weekly) : undefined;
  const readyAt = item?.readyAt ?? null;
  return (
    <>
      <Kicker k="report" ctx={ctx} pill={pill} />
      <Ident
        visual={(
          <span className="sr__doc sr__doc--big" aria-hidden="true">
            <i className="sr__doc-bar" />
            {r.report === 'weekly'
              ? <span className="sr__doc-bars"><i /><i /><i /><i /><i /></span>
              : <><i className="sr__doc-line" /><i className="sr__doc-line" /><i className="sr__doc-line" /></>}
          </span>
        )}
        title={r.title} sub={item?.ref || r.subtitle} />
      <ReadNote read={loaded} ctx={ctx} />
      {finished && loaded.state === 'idle' && (
        <button type="button" className="sr-p__btn" tabIndex={-1} onClick={() => setAsked(readKey)}>
          {t('v2.search.showFigures')}
        </button>
      )}
      <Stats items={[
        { label: t('v2.search.statSupervision'), value: figure('supervision') },
        { label: t('v2.search.statTimeAlone'), value: figure('alone') },
        { label: t('v2.search.statPickups'), value: figure('pickups') },
      ]} />
      <div className="sr-p__facts">
        <Fact label={t('v2.search.factPeriod')}>{period}</Fact>
        <Fact label={t('v2.search.factGenerated')} quiet={!readyAt}>
          {readyAt ? formatEventTime(readyAt, language)
            : due ? t('v2.search.dueAt', { time: due })
              : over ? t('v2.search.noRecord') : t('v2.search.notReady')}
        </Fact>
        {email && <Fact label={t('v2.search.factEmail')} quiet={!item?.final}>{email}</Fact>}
        <Fact label={t('v2.search.factFormat')}>{t('v2.search.formatA4')}</Fact>
      </div>
    </>
  );
}

function DayBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'day' }>; ctx: PreviewCtx }) {
  const { t, language, admin, today, source } = ctx;
  const when = r.from === r.to ? dayFull(r.from, language) : dayRange(r.from, r.to, language);
  const month = dayMonth(r.from, language).split(' ').slice(1).join(' ');
  const num = r.from === r.to ? String(Number(r.from.slice(8)))
    : `${Number(r.from.slice(8))}–${Number(r.to.slice(8))}`;
  const date = (
    <span className="sr__date sr__date--big" aria-hidden="true">
      <span className="sr__date-m">{month}</span><span className="sr__date-n" dir="ltr">{num}</span>
    </span>
  );
  let body: ReactNode;
  let extra: ReactNode = null;
  if (r.what === 'incidents') {
    // What was read: a Manager's last 7 days, a Teacher's today. A range that
    // reaches before that is not counted here, never guessed.
    const first = !today ? '' : admin
      ? new Date(Date.parse(`${today}T00:00:00Z`) - 6 * 86_400_000).toISOString().slice(0, 10) : today;
    const covered = !!source && !source.failed.includes('incidents') && first !== '' && r.from >= first;
    const rows = covered && source
      ? source.incidents.filter((i) => { const d = incidentDate(i); return d >= r.from && d <= r.to; }) : [];
    const timed = rows.filter((i) => i.acknowledged && i.kind !== 'rollCall');
    const avg = timed.length
      ? timed.reduce((n, i) => n + (i.acknowledged?.seconds ?? 0), 0) / timed.length : null;
    const counts = new Map<Incident['kind'], number>();
    rows.forEach((i) => counts.set(i.kind, (counts.get(i.kind) ?? 0) + 1));
    body = covered ? (
      <>
        <Stats items={[
          { label: t('v2.search.statIncidents'), value: formatCount(rows.length, language) },
          { label: t('v2.search.statOpen'), value: formatCount(rows.filter((i) => i.status === 'open').length, language) },
          { label: t('v2.search.statAvgResponse'), value: avg === null ? '—' : secondsText(t, language, avg) },
        ]} />
        <div className="sr-p__chips sr-p__chips--row">
          {[...counts].map(([k, n]) => (
            <span key={k} className="sr-p__chip">{`${kindLabel(t, k)} · ${formatCount(n, language)}`}</span>
          ))}
        </div>
      </>
    ) : <div className="sr-p__note sr-p__note--plain">{t('v2.search.dayNotCounted')}</div>;
  } else {
    // Today's pickup log, as the console read it for this role.
    const known = source?.pickupsRead === true;
    const rows = known && source ? source.pickups : [];
    body = known ? (
      <Stats items={[
        { label: t('v2.search.statArrivals'), value: formatCount(rows.filter((p) => p.kind === 'arrival').length, language) },
        { label: t('v2.search.statPickups'), value: formatCount(rows.filter((p) => p.kind === 'pickup').length, language) },
        { label: t('v2.search.statAwaiting'), value: formatCount(rows.filter(needsCheck).length, language) },
      ]} />
    ) : <div className="sr-p__note sr-p__note--plain">{t('v2.search.dayNotCounted')}</div>;
    // "Children collected" is of the children on file, so only where both are read.
    const onFile = admin && source && !source.failed.includes('children')
      ? source.people.filter((p) => p.type === 'Child' || p.type === 'Student').length : null;
    const collected = known
      ? new Set(rows.filter((p) => p.kind === 'pickup' && !p.childRemoved).map((p) => p.childId ?? p.childName)).size
      : null;
    extra = (
      <Fact label={t('v2.search.factCollected')} quiet={collected === null || onFile === null}>
        {collected !== null && onFile !== null
          ? t('v2.search.nOfTotal', { n: formatCount(collected, language), total: formatCount(onFile, language) })
          : t('v2.search.notCounted')}
      </Fact>
    );
  }
  return (
    <>
      <Kicker k="day" ctx={ctx} />
      <Ident visual={date} title={r.title} sub={when} />
      {body}
      <div className="sr-p__facts">
        {extra}
        <Fact label={t('v2.search.factPage')}>
          {t(r.what === 'incidents' ? 'v2.search.pageIncidents' : 'v2.search.pagePickup')}
        </Fact>
      </div>
    </>
  );
}

function SettingBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'setting' }>; ctx: PreviewCtx }) {
  const { t, language, admin, dark, source } = ctx;
  const sectionLabel = t(SECTIONS.find((s) => s.key === r.section)?.label ?? 'v2.settings.title');
  const drawn = drawnCtx(source);
  const inSection = r.setting ? []
    : settingsFor(admin, drawn).filter((s) => s.section === r.section).map((s) => t(s.label));
  const path = t(pathWord(r.section), { section: sectionLabel });
  const def = r.setting;
  const profile = source?.profile ?? null;
  const options: SettingOption[] | null = def?.options ? def.options(profile, dark, language, t) : null;
  const ticked = new Set(profile?.workingDays ?? []);
  return (
    <>
      <Kicker k="setting" ctx={ctx} />
      <Ident
        visual={<span className="sr-p__icon"><Glyph d={iconFor('settings')} size={22} /></span>}
        title={r.title} sub={r.subtitle} />
      {def?.help && <div className="sr-p__desc" dir="auto">{t(def.help)}</div>}
      {def ? (
        <div className="sr-p__value">
          <span className="sr-p__fl">{t('v2.search.factCurrent')}</span>
          <span className={`sr-p__big${r.chip ? '' : ' sr-p__fv--quiet'}`} dir="auto">
            {r.chip ?? t('v2.search.noValue')}
          </span>
        </div>
      ) : inSection.length > 0 && (
        <>
          <div className="sr-p__h">{t('v2.search.settingInSection')}</div>
          <div className="sr-p__chips sr-p__chips--row">
            {inSection.map((s) => <span key={s} className="sr-p__chip">{s}</span>)}
          </div>
        </>
      )}
      {def?.days && profile && (
        <div className="sr-p__chips sr-p__chips--row">
          {WEEK.map((d) => (
            <span key={d} className={`sr-p__chip${ticked.has(d) ? ' sr-p__chip--on' : ''}`}>
              {ticked.has(d) ? '✓ ' : ''}{dayName(d, language)}
            </span>
          ))}
        </div>
      )}
      {options && options.length > 0 && (
        <>
          <div className="sr-p__h">{t('v2.search.settingOptions')}</div>
          <div className="sr-p__chips sr-p__chips--row">
            {options.map((o) => (
              <span key={o.label} className={`sr-p__chip${o.current ? ' sr-p__chip--on' : ''}`}>
                {o.current ? '✓ ' : ''}{o.label}
              </span>
            ))}
          </div>
        </>
      )}
      {def?.free && (
        <div className="sr-p__note sr-p__note--box">
          {t(def.free === 'time' ? 'v2.search.freeTime' : 'v2.search.freeText')}
        </div>
      )}
      <div className="sr-p__hint">
        {def ? t('v2.search.settingOpens', { path }) : t('v2.search.settingOpensSection')}
      </div>
    </>
  );
}

function ActionBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'action' }>; ctx: PreviewCtx }) {
  const { t, language, source } = ctx;
  const text = ACTION_TEXT[r.action];
  const red = r.action === 'roll-call';
  const cams = source?.cameras ?? [];
  let fact: { label: string; value: string; quiet?: boolean };
  if (r.action === 'add-camera') {
    fact = {
      label: t('v2.search.factCameras'),
      value: t('v2.search.camerasTotal', {
        n: formatCount(cams.length, language),
        off: formatCount(cams.filter((c) => c.offline && !c.switchedOff).length, language),
      }),
    };
  } else if (r.action === 'add-child') {
    const ok = !!source && !source.failed.includes('children');
    fact = {
      label: t('v2.search.factChildrenOnFile'), quiet: !ok,
      value: ok
        ? formatCount((source?.people ?? []).filter((p) => p.type === 'Child' || p.type === 'Student').length, language)
        : t('v2.search.notCounted'),
    };
  } else if (r.action === 'draw-room') {
    const ok = !!source && !source.failed.includes('rooms');
    fact = {
      label: t('v2.search.factRoomsSetUp'), quiet: !ok,
      value: ok ? formatCount(source?.rooms.length ?? 0, language) : t('v2.search.notCounted'),
    };
  } else {
    const last = (source?.incidents ?? []).filter((i) => i.kind === 'rollCall')
      .sort((a, b) => Date.parse(b.raisedAt.utc) - Date.parse(a.raisedAt.utc))[0];
    const when = last ? formatEventTime(last.raisedAt, language) : '';
    const len = last?.endedAt
      ? secondsText(t, language, (Date.parse(last.endedAt.utc) - Date.parse(last.raisedAt.utc)) / 1000) : '';
    fact = {
      label: t('v2.search.factLastRollCall'), quiet: !last,
      value: !last ? t(ctx.admin ? 'v2.search.rollNone7' : 'v2.search.noneToday')
        : len ? t('v2.search.rollEnded', { when, len }) : when,
    };
  }
  const glyph = red ? iconFor('pickup') : r.action === 'add-camera' ? CAMERA_GLYPH
    : r.action === 'add-child' ? iconFor('people') : iconFor('rooms');
  return (
    <>
      <Kicker k="action" ctx={ctx} />
      <Ident
        visual={<span className={`sr-p__icon sr__tile--${red ? 'red' : 'green'}`}><Glyph d={glyph} size={22} /></span>}
        title={r.title} sub={r.subtitle} />
      <div className="sr-p__h">{t('v2.search.steps')}</div>
      <ol className="sr-p__steps">{text.steps.map((s) => <li key={s}>{t(s)}</li>)}</ol>
      <div className="sr-p__facts">
        <Fact label={fact.label} quiet={fact.quiet}>{fact.value}</Fact>
        <Fact label={t('v2.search.opensIn')}>{t(text.dest)}</Fact>
      </div>
    </>
  );
}

/* ---------- a page ---------- */

type PageId = Extract<SearchResult, { kind: 'page' }>['page'];

/** What each page is for, as the design words it. `admin` lines are left out
 *  for a Teacher (never greyed): the ones a Teacher cannot do there. Drawing a
 *  danger area is one: the page is read-only for a Teacher. */
export const PAGE_AVAILABLE: Record<string, { key: MessageKey; admin?: boolean }[]> = {
  home: [{ key: 'v2.search.avHome1' }, { key: 'v2.search.avHome2' }],
  rooms: [{ key: 'v2.search.avRooms1' }, { key: 'v2.search.avRooms2' }, { key: 'v2.search.avRooms3', admin: true }],
  intrusion: [{ key: 'v2.search.avDanger1' }, { key: 'v2.search.avDanger2', admin: true }],
  incidents: [{ key: 'v2.search.avInc1' }, { key: 'v2.search.avInc2' }, { key: 'v2.search.avInc3', admin: true }],
  pickup: [{ key: 'v2.search.avPickup1' }, { key: 'v2.search.avPickup2' }],
  attendance: [{ key: 'v2.search.avAtt1' }, { key: 'v2.search.avAtt2' }],
  people: [{ key: 'v2.search.avPeople1' }, { key: 'v2.search.avPeople2' }, { key: 'v2.search.avPeople3' }],
  insights: [{ key: 'v2.search.avInsights1' }, { key: 'v2.search.avInsights2' }],
  cameras: [{ key: 'v2.search.avCams1' }, { key: 'v2.search.avCams2' }, { key: 'v2.search.avCams3', admin: true }],
  system: [{ key: 'v2.search.avSystem1' }, { key: 'v2.search.avSystem2' }],
  settings: [{ key: 'v2.search.avSettings1', admin: true }, { key: 'v2.search.avSettings2' }],
};

/** The order of the sidebar, so the thumbnail can light the current item. */
const THUMB_ORDER = ['home', 'rooms', 'intrusion', 'incidents', 'pickup', 'attendance', 'people', 'insights', 'cameras', 'system', 'settings'];
const THUMB_BODY: Record<string, 'grid' | 'list' | 'chart' | 'form'> = {
  home: 'grid', rooms: 'grid', intrusion: 'grid', incidents: 'list', pickup: 'list', attendance: 'list',
  people: 'list', insights: 'chart', cameras: 'grid', system: 'chart', settings: 'form',
};

/** A wireframe of the page: the sidebar with this page lit, and the kind of
 *  body it has. A drawing of the layout, not of its data. */
function PageThumb({ page }: { page: PageId }) {
  const at = THUMB_ORDER.indexOf(page);
  const body = THUMB_BODY[page] ?? 'list';
  return (
    <div className="sr-p__thumb" aria-hidden="true">
      <div className="sr-p__thumb-side">
        {THUMB_ORDER.map((p, n) => <i key={p} className={n === at ? 'on' : ''} />)}
      </div>
      <div className={`sr-p__thumb-body sr-p__thumb-body--${body}`}>
        <b />
        <div><i /><i /><i /><i /><i /></div>
      </div>
    </div>
  );
}

function PageBody({ r, ctx }: { r: Extract<SearchResult, { kind: 'page' }>; ctx: PreviewCtx }) {
  const { t, language, admin, today, source } = ctx;
  const cams = source?.cameras ?? [];
  const n = (v: number) => formatCount(v, language);
  const ok = (group: 'rooms' | 'incidents') => !!source && !source.failed.includes(group);
  // The incidents were read for a Manager's last 7 days, a Teacher's today:
  // the open count says which window it counts.
  const openLabel = t(admin ? 'v2.search.statOpenWeek' : 'v2.search.statOpenToday');
  const incidents = source?.incidents ?? [];
  const open = n(incidents.filter((i) => i.status === 'open').length);
  const rooms = source?.rooms ?? [];
  const totals = roomTotals(rooms);
  const pickups = source?.pickups ?? [];
  const pickupsRead = source?.pickupsRead === true;
  let stats: { label: string; value: string }[] = [];
  if (r.page === 'home') {
    if (ok('incidents')) stats.push({ label: openLabel, value: open });
    if (ok('rooms')) {
      stats.push({ label: t('v2.search.statRoomsOk'),
        value: t('v2.search.nOfTotal', { n: n(totals.ok), total: n(rooms.length) }) });
    }
  } else if (r.page === 'rooms' && ok('rooms')) {
    stats = [
      { label: t('v2.search.statRooms'), value: n(rooms.length) },
      { label: t('v2.search.statOk'), value: n(totals.ok) },
      { label: t('v2.search.statAlerts'), value: n(totals.alone + totals.cant) },
    ];
  } else if (r.page === 'incidents' && ok('incidents')) {
    const newest = [...incidents].sort((a, b) => Date.parse(b.raisedAt.utc) - Date.parse(a.raisedAt.utc))[0];
    stats = [
      { label: openLabel, value: open },
      { label: t('v2.search.statToday'), value: n(incidents.filter((i) => incidentDate(i) === today).length) },
      { label: t('v2.search.statLatest'), value: newest ? formatTime(newest.raisedAt, language) : '—' },
    ];
  } else if (r.page === 'pickup' && pickupsRead) {
    stats = [
      { label: t('v2.search.statArrivals'), value: n(pickups.filter((p) => p.kind === 'arrival').length) },
      { label: t('v2.search.statPickups'), value: n(pickups.filter((p) => p.kind === 'pickup').length) },
      { label: t('v2.search.statAwaiting'), value: n(pickups.filter(needsCheck).length) },
    ];
  } else if (r.page === 'cameras' && cams.length > 0) {
    stats = [
      { label: t('v2.search.statOnline'), value: n(cams.filter(cameraUp).length) },
      { label: t('v2.search.statTotal'), value: n(cams.length) },
      { label: t('v2.search.statOffline'), value: n(cams.filter((c) => c.offline && !c.switchedOff).length) },
    ];
  } else if (r.page === 'system' && cams.length > 0) {
    stats = [{
      label: t('v2.search.statCamerasOnline'),
      value: t('v2.search.nOfTotal', { n: n(cams.filter(cameraUp).length), total: n(cams.length) }),
    }];
  }
  const available = (PAGE_AVAILABLE[r.page] ?? []).filter((a) => admin || !a.admin);
  return (
    <>
      <Kicker k="page" ctx={ctx} />
      <PageThumb page={r.page} />
      <Ident
        visual={<span className="sr-p__icon"><Glyph d={pageIcon(r.page)} size={22} /></span>}
        title={r.title} />
      {stats.length > 0 && <Stats items={stats} />}
      {available.length > 0 && (
        <>
          <div className="sr-p__h">{t('v2.search.availableHere')}</div>
          <ul className="sr-p__avail">
            {available.map((a) => <li key={a.key}>{t(a.key)}</li>)}
          </ul>
        </>
      )}
      {!admin && r.page === 'incidents' && <div className="sr-p__hint">{t('v2.search.teacherIncidents')}</div>}
    </>
  );
}
