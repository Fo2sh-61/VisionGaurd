import '@/styles/editor.css';
import '@/styles/nursery/rooms.css';
import { useState } from 'react';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { Segmented } from '@/components/v2/Segmented';
import { LoadError } from '@/components/ui';
import { DayLegend, DayStrip } from '@/components/rooms/DayStrip';
import { RecordControl } from '@/components/cameras/RecordControl';
import { pictureKind } from '@/components/cameras/board';
import { useCameraBoard } from '@/app/useCameraBoard';
import { RoomScene } from '@/components/rooms/RoomScene';
import {
  acknowledgeAttention, getRoomHistory, getRoomTimeline, pauseRoom, resumeRoom, setRoomCount,
} from '@/services/api';
import { formatCount, formatDurationShort, formatEventTime, formatPercent, formatTime } from '@/services/format';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  agreementKey, clockSince, historyStats, logRows, minSec, rangeText, ratioText, roomTone, secondsSince, todayTotals, whyText,
} from '@/app/roomsView';
import { CHIP } from '@/app/zonesView';
import type { Camera, Room, RoomDay, RoomSegment } from '@/types';

const NO_DAYS: RoomDay[] = [];
const NO_SEGMENTS: RoomSegment[] = [];

type Tab = 'now' | 'history';

/** One room, at the side: what it is now, where the number comes from, and
 *  what a person can do about it. Nothing here names a child; the only names
 *  are the people who typed a number or paused the room. */
export function RoomPanel({ room, camera, isAdmin, down, hours, nowMs, onClose, wallDisabled, onWall, onEdit, onChanged, enlarged, onEnlarge }: {
  room: Room;
  camera: Camera | undefined;
  isAdmin: boolean;
  /** The engine is not answering: the last read is not shown as live. */
  down: boolean;
  hours: { from: string; to: string } | null;
  nowMs: number;
  onClose: () => void;
  /** No room camera is switched on: the wall would be empty. */
  wallDisabled: boolean;
  /** Open the room-camera wall full screen. */
  onWall: () => void;
  onEdit: () => void;
  /** Ask the page to read the rooms again. */
  onChanged: () => void;
  /** The picture is shown full size in the page. */
  enlarged: boolean;
  onEnlarge: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const board = useCameraBoard();
  const entry = board.entries.find((e) => e.id === room.cameraId);
  // No entry means the picture is unknown, so recording cannot start (rule 4).
  const noSignal = !entry || ['noSignal', 'off'].includes(pictureKind(entry));
  const [tab, setTab] = useState<Tab>('now');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [histDays, setHistDays] = useState<7 | 30>(7);
  const [setting, setSetting] = useState<string | null>(null);   // the number field, open when set
  const [pausing, setPausing] = useState<string | null>(null);   // the reason field, open when set

  async function run(action: () => Promise<unknown>, done: string, failure: string): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await action();
      toast.show(done, 'good');
      onChanged();
      return true;
    } catch (e) {
      const reason = e instanceof Error ? e.message : t('v2.rooms.engineRefused');
      setError(t('v2.rooms.notChanged', { what: failure, reason }));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveCount() {
    const n = Number(setting);
    if (setting === null || setting.trim() === '' || !Number.isInteger(n) || n < 0 || n > 200) {
      setError(t('v2.rooms.srcBad'));
      return;
    }
    if (await run(() => setRoomCount(room.id, n), t('v2.rooms.srcSaved'), room.name)) setSetting(null);
  }

  async function pause() {
    if (!pausing || pausing.trim() === '') {
      setError(t('v2.rooms.pauseNeedReason'));
      return;
    }
    if (await run(() => pauseRoom(room.id, pausing), t('v2.rooms.toastPaused'), room.name)) setPausing(null);
  }

  async function acknowledge() {
    if (!room.openAlertId) return;
    setBusy(true);
    setError(null);
    try {
      await acknowledgeAttention(room.openAlertId);
      toast.show(t('v2.rooms.acked'), 'good');
      onChanged();
    } catch (e) {
      setError(t('v2.rooms.ackFailed', { reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused') }));
    } finally {
      setBusy(false);
    }
  }

  const days = useAsync(
    () => (tab === 'history' ? getRoomHistory(room.id, histDays) : Promise.resolve(NO_DAYS)),
    [tab, room.id, histDays], NO_DAYS);

  const src = room.sources;
  const since = room.since ? formatTime(room.since, language) : null;
  const aloneFor = secondsSince(room.since, nowMs);
  const status = statusLine();
  const totals = todayTotals(room, nowMs);
  const staff = src.staffByFace;
  const ratio = ratioText(room, language);
  const childRange = rangeText(room.children, language);
  const tone = CHIP[roomTone(room.state)];

  function statusLine(): string {
    switch (room.state) {
      case 'withTeacher': {
        // The time is when this kind began, not when the whole stretch did.
        const at = room.teacherBySince ? formatTime(room.teacherBySince, language) : '—';
        if (room.teacherBy === 'model') return t('v2.rooms.withSinceAdult', { at });
        if (room.teacherBy === 'face') return t('v2.rooms.withSince', { at });
        return t('v2.rooms.withSinceNeutral');
      }
      case 'alone': return aloneFor === null ? t('v2.rooms.stateAloneBare') : t('v2.rooms.aloneFor', { d: minSec(aloneFor) });
      case 'cantConfirm':
        return aloneFor === null
          ? t('v2.rooms.cantSince', { at: since ?? '—' })
          : t('v2.rooms.cantSinceFor', { at: since ?? '—', t: clockSince(aloneFor) });
      case 'noOneSeen': return t('v2.rooms.noOneSince', { at: since ?? '—' });
      default: return t('v2.rooms.notWatchedWhy', { why: whyText(room, t) });
    }
  }

  const ago = (a: { utc: string }) => {
    const s = secondsSince(a, nowMs);
    return s === null ? '—' : t('v2.rooms.ago', { d: formatDurationShort(s, language) });
  };

  // The engine's reason is an English sentence. The two known ones are
  // translated; any other (a failure with detail) shows its words in English
  // and the plain "stopped working" line in Arabic, never English in Arabic.
  const adultCheckOffText = (why: string) => why === 'starting' ? t('v2.rooms.adultCheckOffStarting')
    : why === 'no child/adult model is set up' ? t('v2.rooms.adultCheckOffNoModel')
      : why.startsWith('needs the GPU') ? t('v2.rooms.adultCheckOffNoGpu')
        : why.startsWith('model file missing') ? t('v2.rooms.adultCheckOffNoFile')
          : language === 'ar' ? t('v2.rooms.adultCheckOffFailed')
            : t('v2.rooms.adultCheckOff', { why });
  const said = src.teacherSaid;
  const heightNote = src.byHeightNote === 'noRuler' ? t('v2.rooms.srcNoRuler')
    : src.byHeightNote === 'rulerRefused' ? t('v2.rooms.srcRulerRefused')
      : src.byHeightNote === 'fewWalking' ? t('v2.rooms.srcFewWalking')
        : t('v2.rooms.srcNotNow');
  const agreeTone = src.agreement === 'differ' ? CHIP.warn : CHIP.good;
  const custom = room.watched.mode === 'custom';
  const dayFrom = custom ? room.watched.from : hours?.from;
  const dayTo = custom ? room.watched.to : hours?.to;
  const hoursText = room.watched.mode === 'custom'
    ? t('v2.rooms.hoursCustom', { a: room.watched.from ?? '--:--', b: room.watched.to ?? '--:--' })
    : t('v2.rooms.hoursNursery');
  const channels = [
    room.notifyInApp ? t('v2.rooms.notifyInApp') : null,
    room.notifyEmail ? t('v2.rooms.notifyEmail') : null,
  ].filter(Boolean).join(', ');

  return (
    <DetailPanel
      gap={16}
      label={room.name}
      onClose={onClose}
      head={<div className="rm__dsub">{camera?.name ?? '—'}</div>}
    >
      <div className="rm__tabs">
        <Segmented<Tab>
          size="sm" tabs value={tab} onChange={setTab} label={room.name}
          options={[
            { value: 'now', label: t('v2.rooms.tabNow') },
            { value: 'history', label: t('v2.rooms.tabHistory') },
          ]}
        />
      </div>

      <LoadError error={error} what="v2.rooms.loadWhat" />

      {tab === 'now' && down && <div className="rm__why">{t('v2.rooms.down')}</div>}

      {tab === 'now' && !down && (
        <>
          <span className="rm__status" style={tone}>
            {room.state === 'alone' && <i className="rm__dot" />}
            {status}
          </span>
          {room.state === 'alone' && room.aloneUntested && (
            <div className="rm__note">{t('v2.rooms.untested')}</div>
          )}
          {room.belowTarget && <div className="rm__note">{t('v2.rooms.belowInfo')}</div>}
          {room.paused && room.pauseReason && (
            <div className="rm__paused">
              {room.pausedBy
                ? t('v2.rooms.pausedLine', {
                  who: room.pausedBy,
                  at: room.pausedAt ? formatEventTime(room.pausedAt, language) : '—',
                  reason: room.pauseReason,
                })
                : t('v2.rooms.pausedLineNoWho', { reason: room.pauseReason })}
            </div>
          )}

          <div className="rm__dpic">
            {camera
              ? <RoomScene camera={camera} room={room} variant="detail" />
              : <div className="rm__nopic">{t('v2.rooms.cameraGone')}</div>}
            {camera && (
              <button type="button" className="rm__enlarge" aria-pressed={enlarged} onClick={onEnlarge}>
                {t(enlarged ? 'v2.rooms.smaller' : 'v2.rooms.enlarge')}
              </button>
            )}
          </div>

          <div className="rm__actions">
            {camera && <RecordControl cameraId={room.cameraId} noSignal={noSignal} />}
            <button type="button" className="rm__edit" title={t('v2.rooms.wallT')}
              disabled={wallDisabled} onClick={onWall}>
              {t('v2.rooms.wall')}
            </button>
          </div>

          <div className="rm__figs">
            <div className="rm__fig">
              <span>{t('v2.rooms.figChildren')}</span>
              <b>{childRange ?? '—'}</b>
              {!childRange && <small>{t('v2.rooms.notMeasured')}</small>}
            </div>
            <div className="rm__fig">
              <span>{t('v2.rooms.figPlaces')}</span>
              <b>{formatCount(room.places, language)}</b>
            </div>
            <div className="rm__fig">
              <span>{t('v2.rooms.figTeachers')}</span>
              <b className={staff === 0 && room.state !== 'notWatched' ? 'rm__hot' : undefined}>
                {staff === null ? '—' : formatCount(staff, language)}
              </b>
            </div>
            <div className="rm__fig">
              <span>{t('v2.rooms.figRatio')}</span>
              <b className={room.belowTarget ? 'rm__warn' : undefined}>
                {ratio ?? '—'} · 1 : {formatCount(room.targetRatio, language)}
              </b>
            </div>
            <div className="rm__fig">
              <span>{t('v2.rooms.figWith')}</span>
              <b style={{ color: 'var(--ac)' }}>{hm(totals.withSeconds)}</b>
            </div>
            <div className="rm__fig">
              <span>{t('v2.rooms.figAlone')}</span>
              <b style={{ color: totals.aloneEpisodes > 0 ? 'var(--rd)' : undefined }}>
                {totals.aloneEpisodes > 0
                  ? t('v2.rooms.aloneVal', {
                    m: formatCount(Math.max(1, Math.round(totals.aloneSeconds / 60)), language),
                    n: formatCount(totals.aloneEpisodes, language),
                  })
                  : t('v2.rooms.aloneNever')}
              </b>
            </div>
          </div>

          <div>
            <div className="rm__head">{t('v2.rooms.srcHead')}</div>
            <div className="rm__figs">
              <div className={`rm__fig${said?.stale ? ' rm__fig--old' : ''}`}>
                <span>{t('v2.rooms.srcTeacher')}</span>
                <b>{said ? t('v2.rooms.srcTeacherVal', { n: formatCount(said.children, language) }) : '—'}</b>
                <small>
                  {said
                    ? `${t('v2.rooms.srcTeacherAge', { who: said.by, ago: ago(said.at) })}${said.stale ? ` · ${t('v2.rooms.srcOld')}` : ''}`
                    : t('v2.rooms.srcNobody')}
                </small>
                {setting === null ? (
                  <button type="button" className="rm__link" disabled={busy} onClick={() => setSetting(said ? String(said.children) : '')}>
                    {t('v2.rooms.srcSet')}
                  </button>
                ) : (
                  <div className="rm__set">
                    <label className="ed__field">
                      <span className="ed__label">{t('v2.rooms.srcSetLabel')}</span>
                      <input type="number" inputMode="numeric" className="ed__input" min={0} max={200} step={1} value={setting} autoFocus
                        onChange={(e) => setSetting(e.target.value)} />
                    </label>
                    <div className="rm__setrow">
                      <button type="button" className="rm__btn rm__btn--ac" disabled={busy} onClick={() => void saveCount()}>
                        {t('v2.rooms.srcSave')}
                      </button>
                      <button type="button" className="rm__btn" disabled={busy} onClick={() => setSetting(null)}>
                        {t('v2.rooms.srcCancel')}
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <div className="rm__fig">
                <span>{t('v2.rooms.srcView')}</span>
                <b>{rangeText(src.peopleInView, language) ?? '—'}</b>
                <small>{src.peopleInView ? t('v2.rooms.srcViewNote') : t('v2.rooms.srcNotNow')}</small>
              </div>
              <div className="rm__fig">
                <span>{t('v2.rooms.srcHeight')}</span>
                <b>{rangeText(src.byHeight, language) ?? '—'}</b>
                <small>{src.byHeight ? t('v2.rooms.srcViewNote') : heightNote}</small>
              </div>
              <div className="rm__fig">
                <span>{t('v2.rooms.srcFace')}</span>
                <b>{src.staffByFace === null ? '—' : t('v2.rooms.srcFaceVal', { n: formatCount(src.staffByFace, language) })}</b>
                <small>{src.staffByFace === null ? t('v2.rooms.srcNotNow') : t('v2.rooms.srcFaceNote')}</small>
              </div>
              <div className="rm__fig">
                <span>{t('v2.rooms.srcModel')}</span>
                <b>{src.adultsByModel === null ? '—' : t('v2.rooms.srcModelVal', { n: formatCount(src.adultsByModel, language) })}</b>
                <small>{src.adultsByModel === null ? t('v2.rooms.srcNotNow') : t('v2.rooms.srcModelNote')}</small>
              </div>
            </div>
            <span className="rm__agree" style={agreeTone}>{t(agreementKey(src.agreement))}</span>
            {room.adultCheckOff ? (
              <div className="rm__why" style={{ marginTop: 6, color: 'var(--am)' }}>
                {adultCheckOffText(room.adultCheckOff)}
              </div>
            ) : null}
            {src.adultsUnconfirmed ? (
              <div className="rm__why" style={{ marginTop: 6 }}>
                {t('v2.rooms.adultsUnconfirmed', { n: formatCount(src.adultsUnconfirmed, language) })}
              </div>
            ) : null}
          </div>

          <div>
            <div className="rm__head">
              {dayFrom && dayTo ? t('v2.rooms.todayHead', { a: dayFrom, b: dayTo }) : t('v2.rooms.todayHeadOpen')}
            </div>
            <DayStrip room={room} hours={hours} nowMs={nowMs} tall ticks />
            <DayLegend />
          </div>

          <EventLog room={room} nowMs={nowMs} />

          <div className="rm__kv">
            <div className="rm__kvrow"><span>{t('v2.rooms.ruleTeacher')}</span></div>
            <div className="rm__kvrow">
              <span>
                {room.alertAfterSeconds > 0
                  ? t('v2.rooms.ruleAlone', { n: formatCount(room.alertAfterSeconds, language) })
                  : t('v2.rooms.ruleAloneNow')}
              </span>
            </div>
            <div className="rm__kvrow"><span>{t('v2.rooms.ruleWatched', { hours: hoursText })}</span></div>
            <div className="rm__kvrow">
              <span>{t('v2.rooms.rulePlaces', { p: formatCount(room.places, language), t: formatCount(room.targetRatio, language) })}</span>
            </div>
            <div className="rm__kvrow">
              <span>{t('v2.rooms.ruleNotify', { list: channels || t('v2.rooms.notifyNone') })}</span>
            </div>
          </div>

          {room.openAlertId && (
            <button type="button" className="rm__ack" disabled={busy} onClick={() => void acknowledge()}>
              {t('v2.rooms.ack')}
            </button>
          )}

          {isAdmin ? (
            <>
              {pausing !== null && (
                <div className="rm__reason">
                  <label className="ed__field">
                    <span className="ed__label">{t('v2.rooms.pauseReason')}</span>
                    <input type="text" className="ed__input" maxLength={200} value={pausing} autoFocus
                      placeholder={t('v2.rooms.pauseReasonPh')} onChange={(e) => setPausing(e.target.value)} />
                  </label>
                  <div className="rm__setrow">
                    <button type="button" className="rm__btn rm__btn--ac" disabled={busy} onClick={() => void pause()}>
                      {t('v2.rooms.pauseConfirm')}
                    </button>
                    <button type="button" className="rm__btn" disabled={busy} onClick={() => setPausing(null)}>
                      {t('v2.rooms.srcCancel')}
                    </button>
                  </div>
                </div>
              )}
              <div className="rm__actions">
                <button type="button" className="rm__edit" disabled={busy} onClick={onEdit}>
                  {t('v2.rooms.edit')}
                </button>
                {room.paused ? (
                  <button type="button" className="rm__toggle" disabled={busy}
                    onClick={() => void run(() => resumeRoom(room.id), t('v2.rooms.toastResumed'), room.name)}>
                    {t('v2.rooms.resume')}
                  </button>
                ) : (
                  <button type="button" className="rm__toggle" disabled={busy || pausing !== null}
                    onClick={() => setPausing('')}>
                    {t('v2.rooms.pause')}
                  </button>
                )}
              </div>
            </>
          ) : (
            <div className="rm__readonly">{t('v2.rooms.readOnly')}</div>
          )}
        </>
      )}

      {tab === 'history' && (
        <HistoryTab days={days.data} error={days.error} loading={days.loading} onRetry={days.reload}
          period={histDays} onPeriod={setHistDays} />
      )}
    </DetailPanel>
  );

  /** "2 h 05 min" or "40 min" from seconds. */
  function hm(seconds: number): string {
    const m = Math.round(seconds / 60);
    return m >= 60
      ? t('v2.rooms.hm', { h: formatCount(Math.floor(m / 60), language), m: String(m % 60).padStart(2, '0') })
      : t('v2.rooms.minOnly', { m: formatCount(m, language) });
  }
}

/** What changed in this room, newest first, from the states the engine
 *  recorded. Today is the list the page already holds; 7 days reads each
 *  day's own timeline. There is no "Watch clip" link: nothing ties a
 *  recording to a moment yet, so none is shown (rule 4). */
function EventLog({ room, nowMs }: { room: Room; nowMs: number }) {
  const t = useT();
  const { language } = useLanguage();
  const [span, setSpan] = useState<'today' | 'week'>('today');
  const week = useAsync(async () => {
    if (span !== 'week') return NO_SEGMENTS;
    const days = await getRoomHistory(room.id, 7);
    const parts = await Promise.all(days.map((d) => getRoomTimeline(room.id, d.date)));
    return parts.flat();
  }, [span, room.id], NO_SEGMENTS);
  const rows = logRows(span === 'today' ? room.today : week.data);
  const dayOf = (at: { utc: string; tzOffsetMinutes: number }) => new Intl.DateTimeFormat(
    language === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB', { weekday: 'short', timeZone: 'UTC' },
  ).format(new Date(Date.parse(at.utc) + at.tzOffsetMinutes * 60_000));

  return (
    <div>
      <div className="rm__head">{t('v2.rooms.logHead')}</div>
      <div className="rm__chips">
        {(['today', 'week'] as const).map((v) => (
          <button key={v} type="button" aria-pressed={span === v}
            className={`rm__chip${span === v ? ' rm__chip--on' : ''}`} onClick={() => setSpan(v)}>
            {t(v === 'today' ? 'v2.rooms.logToday' : 'v2.rooms.log7')}
          </button>
        ))}
      </div>
      <LoadError error={span === 'week' ? week.error : null} onRetry={week.reload} what="v2.rooms.logLoad" />
      {rows.length === 0 && !(span === 'week' && week.loading) && !(span === 'week' && week.error) && (
        <div className="rm__why">{t('v2.rooms.logEmpty')}</div>
      )}
      <ul className="rm__log">
        {rows.map((r) => {
          const d = r.seconds === null ? secondsSince(r.at, nowMs) : r.seconds;
          const label = r.state === 'withTeacher' ? t('v2.rooms.logWith')
            : r.state === 'alone'
              ? (d === null ? t('v2.rooms.stateAloneBare')
                : t(r.seconds === null ? 'v2.rooms.logAloneNow' : 'v2.rooms.logAlone', { d: minSec(d) }))
              : r.state === 'cantConfirm' ? t('v2.rooms.logCant')
                : r.state === 'noOneSeen' ? t('v2.rooms.logNoOne') : t('v2.rooms.logNotWatched');
          return (
            <li key={r.key} style={{ color: CHIP[roomTone(r.state)].color }}>
              <span className="rm__logtime">
                {span === 'week' ? `${dayOf(r.at)} ` : ''}{formatTime(r.at, language)}
              </span>
              <i className="rm__logdot" />
              <b>{label}</b>
            </li>
          );
        })}
      </ul>
      <div className="rm__why">{t('v2.rooms.logNote')}</div>
    </div>
  );
}

/** The last days of one room: the share of time a teacher was with the
 *  children, and the minutes it was alone, day by day. A day that was not
 *  watched is hatched, never drawn as "nothing happened". */
function HistoryTab({ days, error, loading, onRetry, period, onPeriod }: {
  days: RoomDay[];
  error: string | null;
  loading: boolean;
  onRetry: () => void;
  period: 7 | 30;
  onPeriod: (p: 7 | 30) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const stats = historyStats(days);
  const peak = Math.max(60, ...days.map((d) => d.aloneSeconds));
  const dayName = (date: string) => new Intl.DateTimeFormat(language === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB',
    { weekday: 'short', day: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`));

  return (
    <>
      <Segmented<7 | 30>
        size="sm" value={period} onChange={onPeriod} label={t('v2.rooms.tabHistory')}
        options={[
          { value: 7, label: t('v2.rooms.histPer7') },
          { value: 30, label: t('v2.rooms.histPer30') },
        ]}
      />
      <LoadError error={error} onRetry={onRetry} what="v2.rooms.histLoad" />
      {!loading && !error && stats.pct === null && <div className="rm__statenote">{t('v2.rooms.histNone')}</div>}
      {stats.pct !== null && (
        <div className="rm__histcard">
          <div>
            <span className="rm__big" style={{ color: stats.pct < 0.98 ? 'var(--am)' : 'var(--ac)' }}>
              {formatPercent(stats.pct, language, 1)}
            </span>{' '}
            <span className="rm__take">{t('v2.rooms.histWith')}</span>
          </div>
          <div className="rm__take">
            {stats.aloneDays === 0
              ? t('v2.rooms.histEvery')
              : t('v2.rooms.histAlone', {
                m: formatCount(stats.aloneMinutes, language),
                n: formatCount(stats.aloneDays, language),
                d: formatCount(stats.watchedDays, language),
              })}
          </div>
          <div className="rm__bars" dir="ltr">
            {days.map((d) => {
              const unwatched = d.supervised === null && d.notWatchedSeconds > 0;
              return (
                <div key={d.date} className="rm__col"
                  title={unwatched ? `${dayName(d.date)}: ${t('v2.rooms.histNotWatched')}`
                    : t('v2.rooms.histDay', { day: dayName(d.date), m: formatCount(Math.round(d.aloneSeconds / 60), language) })}>
                  {unwatched
                    ? <div className="rm__colbar rm__colbar--none" />
                    : <div className="rm__colbar" style={{ height: `${(d.aloneSeconds / peak) * 100}%` }} />}
                  {days.length <= 7 && <span className="rm__collabel">{dayName(d.date)}</span>}
                </div>
              );
            })}
          </div>
          <div className="rm__why">{t('v2.rooms.histBars')}</div>
        </div>
      )}
    </>
  );
}
