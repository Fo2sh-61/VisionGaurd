import '@/styles/stations.css';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AreaEditor, MAX_MINUTES_OR_SECONDS, StationFields, type AreaBase,
} from '@/components/AreaEditor';
import { withoutZone } from '@/components/AreaPicture';
import { CameraFrame } from '@/components/CameraFrame';
import type { SmoothBox } from '@/components/smoothBoxes';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  acknowledgeStation, createStation, deleteStation, getAlertSettings, getCameras,
  getFaceReach, getPeople, getSchoolProfile, getStation, getStations, updateStation,
} from '@/services/api';
import type { PictureRect } from '@/services/frame';
import type { Camera, StationCard, StationDraft, Tone } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { usePageTitle } from '@/app/PageChrome';
import { useToast } from '@/app/ToastContext';
import {
  EVENT_COLOUR, SEGMENT_COLOUR, SHAPE, STATIONS_REFRESH_MS, STATION_DETAIL_REFRESH_MS, assignedLine,
  chipText, clock12, eventLabel, hoursLine, isOpenState, stateClockText, stationFigures,
  stationSummary, timelineSegments,
} from '@/app/stationsView';
import { formatCount, formatHms, formatPercent, stationStateTone } from '@/services/format';
import { liveBadge } from '@/services/liveWords';

/*  Work stations on a phone (spec 030, slice 4): the console's page
 *  (`web/src/pages/Stations.tsx`) in one column. What is true and how it is
 *  worded (clocks, states, chips, hours) is `app/stationsView.ts`, shared.
 *
 *  A station opens full screen through `?station=` (so the Home alert and the
 *  bell land on it), its large picture through `&big=1`, and the drawing
 *  editor through `?edit=new|<id>`. Each is pushed, so the shell's Back
 *  closes it.
 *
 *  **No picture shows a name** except the large one, which draws the stations
 *  feature's own bodies (rules 1, 3): cards and the detail pass
 *  `detections={false}`. */

const NO_STATIONS: StationCard[] = [];
const NO_CAMERAS: Camera[] = [];

export function Stations() {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const capability = useCapability('stations');
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const paused = useLicence().status('stations') === 'paused';
  const pausedReason = paused ? t('v2.licence.stationsPausedReason') : undefined;
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();

  const selectedId = params.get('station');
  const editing = params.get('edit');          // null | 'new' | a station id
  const wantsBig = params.get('big') === '1';

  const { data: stations, error, loading, reload } = useAsync(
    () => getStations(language), [language], NO_STATIONS, STATIONS_REFRESH_MS);
  const { data: removed, reload: reloadRemoved } = useAsync(
    () => getStations(language, true).then((all) => all.filter((s) => s.deleted)),
    [language], NO_STATIONS);
  const { data: cameras } = useAsync(() => getCameras(language), [language], NO_CAMERAS, 15_000);
  const { data: alertRows } = useAsync(
    () => getAlertSettings().then((s) => s.rules), [],
    null as null | { kind: string; inApp: boolean | null; email: boolean }[]);
  const { data: school } = useAsync(() => getSchoolProfile(), [], null);
  // The directory is admin-only; an IT account never asks for it.
  const { data: people } = useAsync(
    () => (isAdmin ? getPeople(language) : Promise.resolve([])), [language, isAdmin], []);

  const [day, setDay] = useState('');
  const { data: detail, reload: reloadDetail } = useAsync(
    () => (selectedId ? getStation(selectedId, language, day || undefined) : Promise.resolve(null)),
    [selectedId, language, day], null as StationCard | null, STATION_DETAIL_REFRESH_MS);

  // Live clocks: each answer carries the engine's own figures; the page adds
  // the seconds since that answer arrived, capped (see stationFigures). The
  // tick only runs while the list or a station is showing.
  const [, setTick] = useState(0);
  useEffect(() => {
    if (editing !== null) return undefined;
    const id = setInterval(() => setTick((n) => n + 1), 1_000);
    return () => clearInterval(id);
  }, [editing]);
  const listAt = useRef(performance.now());
  const detailAt = useRef(performance.now());
  useEffect(() => { listAt.current = performance.now(); }, [stations]);
  useEffect(() => { detailAt.current = performance.now(); }, [detail]);
  function clocks(s: StationCard) {
    const at = detail && s === detail ? detailAt.current : listAt.current;
    return stationFigures(s, (performance.now() - at) / 1_000);
  }

  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [assignee, setAssignee] = useState<string>('');
  const [limit, setLimit] = useState(10);
  const [reachCamera, setReachCamera] = useState('');

  const editingStation = editing && editing !== 'new'
    ? stations.find((s) => s.id === editing) : undefined;
  // `seededFor`: the `edit` value whose fields the editor was opened with.
  // `held`: the station as it was when the editor opened, so a refresh that no
  // longer lists it (deleted from here or elsewhere) does not pull the editor
  // out from under its own history entry.
  const [seededFor, setSeededFor] = useState<string | null>(null);
  const held = useRef<StationCard | undefined>(undefined);
  if (editingStation) held.current = editingStation;
  const station = editing && editing !== 'new'
    ? editingStation ?? (seededFor === editing && held.current?.id === editing ? held.current : undefined)
    : undefined;
  const canOpen = isAdmin && !paused;           // a hint; the server decides
  const cameraOf = (id: string) => cameras.find((c) => c.id === id);
  const rule = alertRows?.find((r) => r.kind === 'station');
  const workingHours = school?.hoursFrom
    ? { from: school.hoursFrom, to: school.hoursTo } : null;

  const { data: reach } = useAsync(
    () => (assignee && reachCamera ? getFaceReach(reachCamera) : Promise.resolve(null)),
    [assignee, reachCamera], null);

  const { open, staffed, away, absent, unknown, averageRate } = stationSummary(stations);
  const chip = (s: StationCard, withReason: boolean) => chipText(s, withReason, t, language);

  const selected = (detail && detail.id === selectedId ? detail : null)
    ?? stations.find((s) => s.id === selectedId)
    ?? removed.find((s) => s.id === selectedId)
    ?? null;
  const detailCamera = selected ? cameraOf(selected.cameraId) : undefined;
  const big = wantsBig && !!selected && !!detailCamera;

  usePageTitle(selected && editing === null ? selected.name : undefined);

  // The editor's own fields start from the station being edited, once per
  // opening (also when the page is reloaded with `?edit=` in the address). The
  // editor is not drawn until this has run, so it never starts empty.
  useEffect(() => {
    if (editing === null) { setSeededFor(null); return; }
    if (seededFor === editing) return;
    if (editing !== 'new' && (!editingStation || !canOpen)) return;
    if (editing === 'new' && (!canOpen || !cameras.length)) return;
    setSeededFor(editing);
    setFormError(null);
    setAssignee(editingStation?.assigneeId ?? '');
    setLimit(editingStation?.limitMinutes ?? 10);
    setReachCamera(editingStation?.cameraId ?? cameras[0]?.id ?? '');
  }, [editing, editingStation, cameras, canOpen, seededFor]);

  // An `edit=` the page cannot honour (a station that is not there, an account
  // that may not draw, a paused licence) is dropped from the address instead
  // of opening an empty editor. Replace, so no history entry is added.
  const unopenable = editing !== null && seededFor !== editing && (
    !canOpen || (editing !== 'new' && !loading && !editingStation));
  useEffect(() => {
    if (!unopenable) return;
    const next = new URLSearchParams(params);
    next.delete('edit');
    setParams(next, { replace: true });
  }, [unopenable, params, setParams]);

  // A newly opened station, or the editor, starts at the top.
  useEffect(() => {
    document.querySelector('.app__content')?.scrollTo(0, 0);
  }, [selectedId, editing]);

  /** Push a parameter, so the shell's Back undoes it. */
  const push = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set(name, value);
    setParams(next, { state: { pushedBy: name } });
  };
  /** Close what `push` opened: step back when we pushed it, else drop it. */
  const close = (name: string) => {
    if ((location.state as { pushedBy?: string } | null)?.pushedBy === name) {
      navigate(-1);
      return;
    }
    const next = new URLSearchParams(params);
    next.delete(name);
    setParams(next, { replace: true });
  };

  // Whether `edit` is still in the address: Back pops it (and unmounts the
  // editor) without calling onCancel, so a save that resolves afterwards must
  // not step back a second time.
  const editingNow = useRef(editing);
  editingNow.current = editing;

  async function run(action: () => Promise<void>, done: string, failure: string) {
    setBusy(true);
    setFormError(null);
    try {
      await action();
      toast.show(done, 'good');
      reload();
      reloadRemoved();
      reloadDetail();
      return true;
    } catch (e) {
      const reason = e instanceof Error ? e.message : t('zones.engineRefused');
      setFormError(t('zones.notChanged', { what: failure, reason }));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(base: AreaBase) {
    const draft: StationDraft = {
      ...base, assigneeId: assignee || undefined, limitMinutes: limit,
    };
    const ok = await run(
      () => (station ? updateStation(station.id, draft) : createStation(draft)),
      t(station ? 'stations.saved' : 'stations.created', { name: draft.name }),
      draft.name,
    );
    if (ok && editingNow.current !== null) close('edit');
  }

  async function removeStation(station: StationCard) {
    const ok = await run(() => deleteStation(station.id),
      t('stations.deletedToast', { name: station.name }), station.name);
    if (ok && editingNow.current !== null) {
      const next = new URLSearchParams(params);
      next.delete('edit');
      next.delete('station');
      next.delete('big');
      setParams(next, { replace: true });
    }
  }

  const openStation = (id: string) => { setDay(''); push('station', id); };

  const editorReady = editing !== null && (editing === 'new'
    ? seededFor === 'new' || canOpen
    : !!station && seededFor === editing);
  if (editing !== null && !editorReady && editing !== 'new' && canOpen && (loading || editingStation)) {
    // The station list has not arrived (or the fields are about to be seeded
    // from it): wait, rather than open an empty editor.
    return (
      <div className="stn-page">
        <Empty>{t('stations.loading')}</Empty>
      </div>
    );
  }
  if (editorReady) {
    const initial = station
      ? {
        name: station.name, cameraId: station.cameraId,
        polygon: station.polygon, watched: station.watched,
        notifyInApp: station.notifyInApp, notifyEmail: station.notifyEmail,
      }
      : { notifyInApp: rule?.inApp ?? true, notifyEmail: rule?.email ?? false };
    return (
      <AreaEditor
        key={station?.id ?? 'new'}
        kind="station"
        cameras={cameras}
        initial={initial}
        editing={!!station}
        hasHoursSettings={!!school?.hoursFrom}
        workingHours={workingHours}
        busy={busy}
        error={formError}
        extraReady={limit >= 1 && limit <= MAX_MINUTES_OR_SECONDS}
        onSave={(base) => void save(base)}
        onCancel={() => { setFormError(null); close('edit'); }}
        onCameraChange={setReachCamera}
        onDelete={station ? () => void removeStation(station) : undefined}
      >
        <StationFields
          people={people}
          assignee={assignee}
          onAssignee={setAssignee}
          limit={limit}
          onLimit={setLimit}
          reach={assignee ? reach : null}
          reachUnknown={t('stations.editor.reachUnknown')}
        />
      </AreaEditor>
    );
  }

  if (selected) {
    const c = clocks(selected);
    const timelineStart = selected.timeline.find((b) => b.state !== 'notWatched')?.from
      ?? selected.timeline[0]?.from;
    const tone = stationStateTone(selected.state);
    const openLarge = t('v2.stations.openLarge', { name: selected.name });
    return (
      <div className="stn-page stn-detail">
        <DataNotice capability={capability} />
        <LoadError error={formError} what="load.change" />

        <div className="stn-d__head">
          <div className="stn-d__cam">{detailCamera?.name ?? selected.cameraName}</div>
          <div className={`stn-d__status stn-tone--${tone}`}>
            <i aria-hidden="true" />
            <span>{chip(selected, true)}</span>
            {c.current !== null && <b className="stn-d__clock">{formatHms(c.current)}</b>}
          </div>
          {isOpenState(selected.state) && selected.presentNotRecognised && (
            <div className="stn-d__note">{t('stations.presentNotRecognised')}</div>
          )}
        </div>

        <div className="stn-d__pic">
          <StationPicture camera={detailCamera} station={selected} cameraName={null}
            chip={null} tone="neutral" live round missing={t('v2.stations.noCamera')} />
          {detailCamera && (
            <button type="button" className="stn-d__enlarge" aria-label={openLarge} title={openLarge}
              onClick={() => push('big', '1')}>
              <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none"
                stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5" />
              </svg>
            </button>
          )}
        </div>

        <div className="stn-d__tiles">
          <div className="stn-d__tile">
            <span>{t('v2.stations.workT')}</span>
            <b style={{ color: 'var(--ac)' }}>
              {c.work === null ? '—' : formatHms(c.work)}
            </b>
          </div>
          <div className="stn-d__tile">
            <span>{t('v2.stations.absT')}</span>
            <b style={{ color: 'var(--rd)' }}>
              {c.away === null ? '—' : formatHms(c.away)}
            </b>
          </div>
        </div>

        <div className="stn-d__block">
          <div className="stn-d__rate">
            <span>{t('v2.stations.rateT')}</span>
            <b>{selected.rate === null ? t('stations.notWatched') : formatPercent(selected.rate, language)}</b>
          </div>
          {selected.rate !== null && (
            <div className="stn-d__bar">
              <div style={{ width: `${Math.round(selected.rate * 100)}%` }} />
            </div>
          )}
        </div>

        <div className="stn-d__block">
          <div className="stn-d__h">
            <span>
              {day
                ? t('v2.stations.tlDay', { day })
                : timelineStart
                  ? t('v2.stations.tlToday', { time: clock12(timelineStart, language) })
                  : t('v2.stations.tlTodayPlain')}
            </span>
            <input className="stn-d__day" type="date" value={day}
              aria-label={t('v2.stations.day')}
              onChange={(e) => setDay(e.target.value)} />
          </div>
          <Timeline bars={selected.timeline} label={t('stations.timeline')} tall />
          <div className="stn-d__legend">
            <span><i style={{ background: SEGMENT_COLOUR.on }} />{t('v2.stations.working')}</span>
            <span><i style={{ background: SEGMENT_COLOUR.away }} />{t('v2.stations.awayL')}</span>
            <span><i style={{ background: SEGMENT_COLOUR.absent }} />{t('v2.stations.absentL')}</span>
            {selected.timeline.some((b) => b.state === 'notWatched') && (
              <span><i />{t('v2.stations.notWatchedL')}</span>
            )}
          </div>
        </div>

        <div className="stn-d__block">
          <div className="stn-d__h"><span>{t('v2.stations.eventLog')}</span></div>
          <div className="stn-d__log">
            {selected.events.length === 0 && (
              <div className="stn-d__empty">{t('v2.stations.noEvents')}</div>
            )}
            {[...selected.events].reverse().map((e) => (
              <div key={e.id} className="stn-d__ev" style={{ color: EVENT_COLOUR[e.kind] }}>
                <time dir="ltr">{clock12(e.time, language)}</time>
                <i aria-hidden="true" />
                <b>{eventLabel(e.kind, t, e.limitMinutes, e.byWho)}</b>
              </div>
            ))}
          </div>
        </div>

        <div className="stn-d__rules">
          <div>{assignedLine(selected, t)}</div>
          <div>{t('v2.stations.emptyLimit', { n: selected.limitMinutes })}</div>
          <div>{hoursLine(selected, t, language, workingHours)}</div>
        </div>

        {(selected.alertEventId || (isAdmin && !selected.deleted)) && (
          <div className="stn-d__actions">
            {selected.alertEventId && (
              <button type="button" className="stn-d__ack" disabled={busy}
                onClick={() => void run(
                  () => acknowledgeStation(selected.id),
                  t('v2.stations.ackDone'), selected.name)}>
                {t('v2.stations.ackAlert')}
              </button>
            )}
            {isAdmin && !selected.deleted && (
              <button type="button" className="stn-d__edit" disabled={busy || paused} title={pausedReason}
                onClick={() => push('edit', selected.id)}>
                {t('v2.stations.editStation')}
              </button>
            )}
          </div>
        )}
        {isAdmin && paused && !selected.deleted && (
          <div className="stn-d__note">{pausedReason}</div>
        )}

        {big && detailCamera && (
          <div className="stn-big" role="dialog" aria-modal="true" aria-label={selected.name}>
            <StationPicture camera={detailCamera} station={selected} cameraName={null}
              chip={chip(selected, true)} tone={tone}
              banner={stateClockText(selected, c.current, t)} live large
              missing={t('v2.stations.noCamera')} />
            <div className="stn-big__bar">
              <div className="stn-big__title" dir="auto">
                <b>{selected.name}</b>
                <span>{detailCamera.name}</span>
              </div>
              <button type="button" className="stn-big__close" onClick={() => close('big')}>
                {t('v2.shell.close')}
              </button>
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="stn-page">
      <DataNotice capability={capability} />

      <div className="stn-head">
        <div className="plead">{t('v2.stations.lead')}</div>
        {isAdmin
          ? (
            <button type="button" className="stn-draw" disabled={paused} title={pausedReason}
              onClick={() => push('edit', 'new')}>
              {t('v2.stations.draw')}
            </button>
          )
          : <div className="stn-readonly">{t('v2.stations.readOnly')}</div>}
        {isAdmin && paused && <div className="stn-readonly">{pausedReason}</div>}
      </div>

      <StatTiles columns={4}>
        <StatTile label={t('v2.stations.staffedNow')} value={formatCount(staffed, language)}
          tone="good" note={t('v2.stations.nOpen', { m: formatCount(open.length, language) })} />
        <StatTile label={t('v2.stations.awayNow')} value={formatCount(away, language)}
          tone="warn" note={t('v2.stations.underLimit')} />
        <StatTile label={t('v2.stations.absentNow')} value={formatCount(absent, language)}
          tone="bad" note={t('v2.stations.overLimit')} />
        <StatTile label={t('v2.stations.avgRate')}
          value={averageRate === null ? '—' : formatPercent(averageRate, language)}
          note={averageRate === null ? t('v2.stations.noRate') : t('v2.stations.avgOpen')} />
      </StatTiles>

      {unknown.length > 0 && (
        <div className="stn-notice" role="status">
          {unknown.map((s) => (
            <div key={s.id}>
              {t('stations.unknownNamed', {
                name: s.name,
                reason: s.unknownReason ? t(`stations.unknown.${s.unknownReason}`) : '',
              })}
            </div>
          ))}
        </div>
      )}

      <LoadError error={error} onRetry={reload} what="load.stationList" />
      <LoadError error={formError} what="load.change" />
      {loading && <Empty>{t('stations.loading')}</Empty>}
      {!loading && !error && stations.length === 0 && (
        <Empty>{t(isAdmin ? 'stations.none' : 'stations.noneAsk')}</Empty>
      )}

      <div className="stn-grid" role="list" aria-label={t('v2.stations.listLabel')}>
        {stations.map((s) => {
          const camera = cameraOf(s.cameraId);
          const cardClocks = clocks(s);
          return (
            <button key={s.id} type="button" role="listitem" className="stn-card"
              onClick={() => openStation(s.id)}>
              <StationPicture
                camera={camera}
                station={s}
                cameraName={camera?.name ?? s.cameraName}
                chip={chip(s, false)}
                tone={stationStateTone(s.state)}
                missing={t('v2.stations.noCamera')}
              />
              <div className="stn-card__body">
                <div className="stn-card__name">{s.name}</div>
                <div className="stn-card__sub">{assignedLine(s, t)}</div>
                <div className="stn-card__figs">
                  {s.workSeconds === null || s.absentSeconds === null ? (
                    <span>{t('v2.stations.notMeasured')}</span>
                  ) : (
                    <>
                      <span>{t('v2.stations.workT')}{' '}
                        <b className="stn-fig-work">{formatHms(cardClocks.work ?? 0)}</b></span>
                      <span>{t('v2.stations.absT')}{' '}
                        <b className="stn-fig-abs">{formatHms(cardClocks.away ?? 0)}</b></span>
                    </>
                  )}
                  <span className="stn-card__rate">
                    {s.rate === null ? t('stations.notWatched') : formatPercent(s.rate, language)}
                  </span>
                </div>
                <Timeline bars={s.timeline} label={t('stations.timeline')} />
              </div>
            </button>
          );
        })}
      </div>

      {removed.length > 0 && (
        <div className="stn-removed">
          <div className="stn-removed__title">{t('v2.stations.removed')}</div>
          <div className="stn-removed__list">
            {removed.map((s) => (
              <button key={s.id} type="button" className="stn-removed__chip"
                onClick={() => openStation(s.id)}>
                {s.name}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="stn-feet">{t('v2.stations.feetNote')}</div>
    </div>
  );
}

/** A station's camera picture with its drawn area over it, in the state's
 *  colour, in fractions of the picture (the rectangle `CameraFrame` reports).
 *  A card names the camera and shows the state chip; the detail shows LIVE
 *  while the camera is up. Only the large view draws the stations feature's
 *  own bodies, with the assignee's name on the body whose face it read (an
 *  administrator's view; IT gets them unnamed from the engine). */
function StationPicture({ camera, station, cameraName, chip, tone, banner, live, round, large, missing }: {
  camera: Camera | undefined;
  station: StationCard;
  cameraName: string | null;
  chip: string | null;
  tone: Tone;
  live?: boolean;
  round?: boolean;
  large?: boolean;
  banner?: string | null;
  missing: string;
}) {
  const t = useT();
  const [rect, setRect] = useState<PictureRect | null>(null);
  const look = SHAPE[station.state];
  const points = station.polygon.map((p) => `${p.x},${p.y}`).join(' ');
  return (
    <div className={`stn-pic${round ? ' stn-pic--round' : ''}${large ? ' stn-pic--large' : ''}`} dir="ltr">
      {camera ? (
        <CameraFrame camera={withoutZone(camera)} size={large ? 'lg' : 'sm'} fill live={live}
          badge={null} onPicture={setRect} quiet={!large}
          {...(large
            ? {
              detections: true, feature: 'stations' as const, glow: true, nameCards: true,
              // A ring at the feet of each body inside this station, drawn
              // white (never green: green means a recognised face).
              overlay: ({ drawn }: { drawn: SmoothBox[] }) => drawn
                .filter((b) => b.zoneIds?.includes(station.id))
                .map((b) => (
                  <span key={b.key} className="stn-pic__foot"
                    style={{ left: `${b.x + b.w / 2}%`, top: `${b.y + b.h}%` }} />
                )),
            }
            : { detections: false })} />
      ) : (
        <div className="stn-pic__none">{missing}</div>
      )}
      {camera && rect && station.polygon.length >= 3 && (
        // Keyed by state, so every change replays the flash.
        <svg
          key={station.state}
          className={`stn-pic__shape stn-pic__shape--${station.state}`}
          viewBox="0 0 1 1"
          preserveAspectRatio="none"
          aria-hidden="true"
          style={{
            left: rect.left, top: rect.top, width: rect.width, height: rect.height,
            ['--stn-glow' as string]: look.stroke,
          }}
        >
          <polygon points={points} fill={look.fill} stroke={look.stroke} strokeWidth={large ? 3 : 2}
            strokeDasharray="7 5" vectorEffect="non-scaling-stroke" />
        </svg>
      )}
      {banner && (
        <span key={station.state} className={`stn-pic__banner stn-tone--${tone}`}>{banner}</span>
      )}
      {cameraName && <span className="stn-pic__cam" dir="auto">{cameraName}</span>}
      {chip && <span className={`stn-pic__chip stn-tone--${tone}`}>{chip}</span>}
      {live && camera && !camera.offline && (
        <span className="stn-pic__live">{liveBadge(t, 'v2.stations.liveBadge')}</span>
      )}
    </div>
  );
}

/** The timeline, left to right in every language: it is a clock, and a clock
 *  does not mirror. */
function Timeline({ bars, label, tall }: { bars: StationCard['timeline']; label: string; tall?: boolean }) {
  if (bars.length === 0) return null;
  const segments = timelineSegments(bars);
  return (
    <div dir="ltr" role="img" aria-label={label} className={`stn-tl${tall ? ' stn-tl--tall' : ''}`}>
      {segments.map((g) => (
        <span
          key={g.key}
          className={g.state ? `stn-tl--${g.state}` : undefined}
          style={{ width: `${g.width * 100}%` }}
        />
      ))}
    </div>
  );
}
