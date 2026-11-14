import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AreaEditor, MAX_MINUTES_OR_SECONDS, StationFields, type AreaBase,
} from '@/components/AreaEditor';
import { withoutZone } from '@/components/AreaPicture';
import { CameraFrame } from '@/components/CameraFrame';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { PageHead } from '@/components/v2/PageHead';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  acknowledgeStation, createStation, deleteStation, getAlertSettings, getCameras,
  getFaceReach, getPeople, getSchoolProfile, getStation, getStations, updateStation,
} from '@/services/api';
import type { PictureRect } from '@/services/frame';
import type {
  Camera, StationCard, StationDraft, StationState, TimelineBar, Tone,
} from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { LINKED_STYLE, useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  formatCount, formatHms, formatPercent, formatWatched, stationStateLabel, stationStateTone,
} from '@/services/format';

const REFRESH_MS = 5_000;
const NO_STATIONS: StationCard[] = [];
const NO_CAMERAS: Camera[] = [];

/** The shape's colour per state, from the design (STC). A state colour, never
 *  who is standing there. */
const SHAPE: Record<StationState, { fill: string; stroke: string }> = {
  on: { fill: 'rgba(62,199,118,.22)', stroke: '#3ec776' },
  away: { fill: 'rgba(223,162,63,.26)', stroke: '#dfa23f' },
  absent: { fill: 'rgba(229,86,74,.28)', stroke: '#e5564a' },
  notStarted: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
  closed: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
  unknown: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
};

const SEGMENT_COLOUR = {
  on: 'var(--ac)',
  away: 'var(--am)',
  absent: 'var(--rd)',
} as const;

const EVENT_COLOUR: Record<string, string> = {
  atStation: 'var(--ac)',
  leftStation: 'var(--am)',
  absenceAlert: 'var(--rd)',
  acknowledged: 'var(--tx2)',
};

/** "07:00" as "7:00 AM" (Arabic: "7:00 ص"), the way the design words hours. */
function clock12(hhmm: string, language: string): string {
  const [h, m] = hhmm.split(':');
  const n = Number(h);
  if (!/^\d{1,2}$/.test(h ?? '') || !/^\d{2}/.test(m ?? '')) return hhmm;
  if (!Number.isFinite(n) || m === undefined) return hhmm;
  const pm = n >= 12;
  const suffix = language === 'ar' ? (pm ? 'م' : 'ص') : (pm ? 'PM' : 'AM');
  return `${n % 12 || 12}:${m.slice(0, 2)} ${suffix}`;
}

/** Work stations: places that must stay staffed.
 *
 *  **No picture on this page shows a name or an identity.** Every picture is
 *  drawn with `detections={false}`, and a station's colour is its state, never
 *  who is standing there. The assigned person is shown as an assignment
 *  ("Assigned to ..."), not as something the camera recognised on the picture. */
export function Stations() {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const capability = useCapability('stations');
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const [params] = useSearchParams();
  const linked = useLinkedItem('station');

  const { data: stations, error, loading, reload } = useAsync(
    () => getStations(language), [language], NO_STATIONS, REFRESH_MS);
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

  const [selectedId, setSelectedId] = useState<string | null>(params.get('station'));
  const [day, setDay] = useState('');
  const { data: detail, reload: reloadDetail } = useAsync(
    () => (selectedId ? getStation(selectedId, language, day || undefined) : Promise.resolve(null)),
    [selectedId, language, day], null as StationCard | null, REFRESH_MS);

  const [editing, setEditing] = useState<string | 'new' | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [assignee, setAssignee] = useState<string>('');
  const [limit, setLimit] = useState(10);
  const [reachCamera, setReachCamera] = useState('');

  const editingStation = editing && editing !== 'new'
    ? stations.find((s) => s.id === editing) : undefined;
  const cameraOf = (id: string) => cameras.find((c) => c.id === id);
  const rule = alertRows?.find((r) => r.kind === 'station');
  const workingHours = school?.hoursFrom
    ? { from: school.hoursFrom, to: school.hoursTo } : null;

  const { data: reach } = useAsync(
    () => (assignee && reachCamera ? getFaceReach(reachCamera) : Promise.resolve(null)),
    [assignee, reachCamera], null);

  const open = stations.filter((s) => s.state === 'on' || s.state === 'away' || s.state === 'absent');
  const staffed = open.filter((s) => s.state === 'on').length;
  const away = open.filter((s) => s.state === 'away').length;
  const absent = open.filter((s) => s.state === 'absent').length;
  const unknown = stations.filter((s) => s.state === 'unknown');
  // The average of the open stations that have a rate. A station nobody has
  // watched yet adds nothing: "not watched" is not 0%.
  const rated = open.filter((s) => s.rate !== null);
  const averageRate = rated.length > 0
    ? rated.reduce((n, s) => n + (s.rate ?? 0), 0) / rated.length : null;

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
      () => (editingStation ? updateStation(editingStation.id, draft) : createStation(draft)),
      t(editingStation ? 'stations.saved' : 'stations.created', { name: draft.name }),
      draft.name,
    );
    if (ok) setEditing(null);
  }

  async function removeStation(station: StationCard) {
    const ok = await run(() => deleteStation(station.id),
      t('stations.deletedToast', { name: station.name }), station.name);
    if (ok) {
      setEditing(null);
      setSelectedId(null);
    }
  }

  function startEditing(station: StationCard | null) {
    setFormError(null);
    setAssignee(station?.assigneeId ?? '');
    setLimit(station?.limitMinutes ?? 10);
    setReachCamera(station?.cameraId ?? cameras[0]?.id ?? '');
    setEditing(station ? station.id : 'new');
  }

  function assignedLine(s: StationCard): string {
    if (!s.assigneeId) return t('stations.anyoneCounts');
    if (s.assigneeMissing) return t('stations.assigneeMissing');
    if (s.faceCheck === 'facesTooSmall') return t('stations.facesTooSmall');
    // IT gets the id and no name (spec 022): "a person", not who.
    return s.assigneeName
      ? t('stations.assignedTo', { name: s.assigneeName })
      : t('stations.assignedToPerson');
  }

  function stateName(s: StationCard): string {
    switch (s.state) {
      case 'on': return t('v2.stations.stOn');
      case 'away': return t('v2.stations.stAway');
      case 'absent': return t('v2.stations.stAbsent');
      case 'notStarted': return t('v2.stations.stClosed');
      default: return stationStateLabel(s.state, language);
    }
  }

  /** The chip: "Away · since 09:41", "Not started · opens 09:00". A card keeps
   *  to the state when the extra is a sentence (the reason is in the notice
   *  above the grid). */
  function chipText(s: StationCard, withReason: boolean): string {
    const state = stateName(s);
    if ((s.state === 'away' || s.state === 'absent') && s.since) {
      return t('v2.stations.chipSince', { state, time: clock12(s.since, language) });
    }
    if (s.state === 'notStarted' && s.opensAt) {
      return t('v2.stations.chipOpens', { state, time: clock12(s.opensAt, language) });
    }
    if (withReason && s.state === 'unknown' && s.unknownReason) {
      return t('v2.stations.chipReason', { state, reason: t(`stations.unknown.${s.unknownReason}`) });
    }
    return state;
  }

  function hoursLine(s: StationCard): string {
    const w = s.watched;
    if (w.mode === 'always') return t('v2.stations.allDay');
    if (w.mode === 'custom' && w.from && w.to) {
      return t('v2.stations.timedCustom', {
        a: clock12(w.from, language), b: clock12(w.to, language),
      });
    }
    if (w.mode === 'working') {
      return workingHours
        ? t('v2.stations.duringHours', {
          a: clock12(workingHours.from, language), b: clock12(workingHours.to, language),
        })
        : t('v2.stations.duringHoursUnset');
    }
    if (w.mode === 'outsideWorking') return t('v2.stations.timedOutside');
    return formatWatched(w, language);
  }

  function eventLabel(kind: string, minutes?: number, who?: string): string {
    switch (kind) {
      case 'atStation': return t('v2.stations.evAt');
      case 'leftStation': return t('v2.stations.evLeft');
      case 'absenceAlert': return t('v2.stations.evAlert', { n: minutes ?? 0 });
      default: return t('v2.stations.evAck', { who: who ?? '' });
    }
  }

  if (editing !== null) {
    const initial = editingStation
      ? {
        name: editingStation.name, cameraId: editingStation.cameraId,
        polygon: editingStation.polygon, watched: editingStation.watched,
        notifyInApp: editingStation.notifyInApp, notifyEmail: editingStation.notifyEmail,
      }
      : { notifyInApp: rule?.inApp ?? true, notifyEmail: rule?.email ?? false };
    return (
      <AreaEditor
        kind="station"
        cameras={cameras}
        initial={initial}
        editing={!!editingStation}
        hasHoursSettings={!!school?.hoursFrom}
        workingHours={workingHours}
        busy={busy}
        error={formError}
        extraReady={limit >= 1 && limit <= MAX_MINUTES_OR_SECONDS}
        onSave={(base) => void save(base)}
        onCancel={() => { setEditing(null); setFormError(null); }}
        onCameraChange={setReachCamera}
        onDelete={editingStation ? () => void removeStation(editingStation) : undefined}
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

  const selected = (detail && detail.id === selectedId ? detail : null)
    ?? stations.find((s) => s.id === selectedId)
    ?? removed.find((s) => s.id === selectedId)
    ?? null;
  const detailCamera = selected ? cameraOf(selected.cameraId) : undefined;
  const timelineStart = selected?.timeline.find((b) => b.state !== 'notWatched')?.from
    ?? selected?.timeline[0]?.from;

  return (
    <div className="st-page">
      <DataNotice capability={capability} />
      <PageHead
        title={t('v2.stations.title')}
        lead={t('v2.stations.lead')}
        actions={isAdmin
          ? (
            <button type="button" className="st-draw" onClick={() => startEditing(null)}>
              {t('v2.stations.draw')}
            </button>
          )
          : <span className="st-readonly">{t('v2.stations.readOnly')}</span>}
      />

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
        <div className="st-notice" role="status">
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

      <div className="st-grid" role="list" aria-label={t('v2.stations.listLabel')}>
        {stations.map((s) => {
          const camera = cameraOf(s.cameraId);
          const tone: Tone = stationStateTone(s.state);
          const isLinked = s.id === linked.id;
          return (
            <button
              key={s.id}
              type="button"
              role="listitem"
              className={`st-card${selectedId === s.id ? ' st-card--on' : ''}`}
              ref={isLinked ? linked.ref as never : undefined}
              aria-pressed={selectedId === s.id}
              onClick={() => { setSelectedId(s.id); setDay(''); }}
              style={isLinked ? LINKED_STYLE : undefined}
            >
              <StationPicture
                camera={camera}
                station={s}
                cameraName={camera?.name ?? s.cameraName}
                chip={chipText(s, false)}
                tone={tone}
                missing={t('v2.stations.noCamera')}
              />
              <div className="st-card__body">
                <div className="st-card__name">{s.name}</div>
                <div className="st-card__sub">{assignedLine(s)}</div>
                <div className="st-card__figs">
                  {s.workSeconds === null || s.absentSeconds === null ? (
                    <span>{t('v2.stations.notMeasured')}</span>
                  ) : (
                    <>
                      <span>{t('v2.stations.workT')}{' '}
                        <b className="st-fig-work">{formatHms(s.workSeconds)}</b></span>
                      <span>{t('v2.stations.absT')}{' '}
                        <b className="st-fig-abs">{formatHms(s.absentSeconds)}</b></span>
                    </>
                  )}
                  <span className="st-card__rate">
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
        <div className="st-removed">
          <div className="st-removed__title">{t('v2.stations.removed')}</div>
          <div className="st-removed__list">
            {removed.map((s) => (
              <button key={s.id} type="button" className="chip-btn chip-btn--off"
                onClick={() => { setSelectedId(s.id); setDay(''); }}>
                {s.name}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="st-feet">{t('v2.stations.feetNote')}</div>

      {selected && (
        <DetailPanel
          gap={16}
          label={selected.name}
          onClose={() => { setSelectedId(null); setDay(''); }}
          head={(
            <>
              <div className="st-d__name">{selected.name}</div>
              <div className="st-d__cam">{detailCamera?.name ?? selected.cameraName}</div>
            </>
          )}
        >
          <div className={`st-d__status st-tone--${stationStateTone(selected.state)}`}>
            <i aria-hidden="true" />
            {chipText(selected, true)}
          </div>
          {(selected.state === 'on' || selected.state === 'away' || selected.state === 'absent')
            && selected.presentNotRecognised && (
            <div className="st-d__note">{t('stations.presentNotRecognised')}</div>
          )}

          <StationPicture
            camera={detailCamera}
            station={selected}
            cameraName={null}
            chip={null}
            tone="neutral"
            live
            round
            missing={t('v2.stations.noCamera')}
          />

          <div className="st-d__tiles">
            <div className="st-d__tile">
              <span>{t('v2.stations.workT')}</span>
              <b style={{ color: 'var(--ac)' }}>
                {selected.workSeconds === null ? '—' : formatHms(selected.workSeconds)}
              </b>
            </div>
            <div className="st-d__tile">
              <span>{t('v2.stations.absT')}</span>
              <b style={{ color: 'var(--rd)' }}>
                {selected.absentSeconds === null ? '—' : formatHms(selected.absentSeconds)}
              </b>
            </div>
          </div>

          <div>
            <div className="st-d__rate">
              <span>{t('v2.stations.rateT')}</span>
              <b>{selected.rate === null ? t('stations.notWatched') : formatPercent(selected.rate, language)}</b>
            </div>
            <div className="st-d__bar">
              <div style={{ width: `${Math.round((selected.rate ?? 0) * 100)}%` }} />
            </div>
          </div>

          <div>
            <div className="st-d__h">
              <span>
                {day
                  ? t('v2.stations.tlDay', { day })
                  : timelineStart
                    ? t('v2.stations.tlToday', { time: clock12(timelineStart, language) })
                    : t('v2.stations.tlTodayPlain')}
              </span>
              <input className="st-d__day" type="date" value={day}
                aria-label={t('v2.stations.day')}
                onChange={(e) => setDay(e.target.value)} />
            </div>
            <Timeline bars={selected.timeline} label={t('stations.timeline')} tall />
            <div className="st-d__legend">
              <span><i style={{ background: SEGMENT_COLOUR.on }} />{t('v2.stations.working')}</span>
              <span><i style={{ background: SEGMENT_COLOUR.away }} />{t('v2.stations.awayL')}</span>
              <span><i style={{ background: SEGMENT_COLOUR.absent }} />{t('v2.stations.absentL')}</span>
              {selected.timeline.some((b) => b.state === 'notWatched') && (
                <span><i />{t('v2.stations.notWatchedL')}</span>
              )}
            </div>
          </div>

          <div>
            <div className="st-d__h"><span>{t('v2.stations.eventLog')}</span></div>
            <div className="st-d__log">
              {selected.events.length === 0 && (
                <div className="st-d__empty">{t('v2.stations.noEvents')}</div>
              )}
              {[...selected.events].reverse().map((e) => (
                <div key={e.id} className="st-d__ev" style={{ color: EVENT_COLOUR[e.kind] }}>
                  <time dir="ltr">{clock12(e.time, language)}</time>
                  <i aria-hidden="true" />
                  <b>{eventLabel(e.kind, e.limitMinutes, e.byWho)}</b>
                </div>
              ))}
            </div>
          </div>

          <div className="st-d__rules">
            <div>{assignedLine(selected)}</div>
            <div>{t('v2.stations.emptyLimit', { n: selected.limitMinutes })}</div>
            <div>{hoursLine(selected)}</div>
          </div>

          {(selected.alertEventId || (isAdmin && !selected.deleted)) && (
            <div className="st-d__actions">
              {selected.alertEventId && (
                <button type="button" className="st-d__ack" disabled={busy}
                  onClick={() => void run(
                    () => acknowledgeStation(selected.id),
                    t('v2.stations.ackDone'), selected.name)}>
                  {t('v2.stations.ackAlert')}
                </button>
              )}
              {isAdmin && !selected.deleted && (
                <button type="button" className="st-d__edit" disabled={busy}
                  onClick={() => startEditing(selected)}>
                  {t('v2.stations.editStation')}
                </button>
              )}
            </div>
          )}
        </DetailPanel>
      )}
    </div>
  );
}

/** A station's camera picture with its drawn area over it, in the state's
 *  colour. The picture's own rectangle (what `CameraFrame` reports) carries the
 *  shape, in fractions of the frame. A card names the camera and shows the
 *  state chip; the detail shows a LIVE label instead, and only while the
 *  camera is up. No recognition boxes: this page is about a place (rules 1, 3). */
function StationPicture({ camera, station, cameraName, chip, tone, live, round, missing }: {
  camera: Camera | undefined;
  station: StationCard;
  cameraName: string | null;
  chip: string | null;
  tone: Tone;
  live?: boolean;
  round?: boolean;
  missing: string;
}) {
  const t = useT();
  const [rect, setRect] = useState<PictureRect | null>(null);
  const look = SHAPE[station.state];
  const points = station.polygon.map((p) => `${p.x},${p.y}`).join(' ');
  return (
    <div className={`st-pic${round ? ' st-pic--round' : ''}`} dir="ltr">
      {camera ? (
        <CameraFrame camera={withoutZone(camera)} size="sm" fill live={live}
          detections={false} badge={null} onPicture={setRect} />
      ) : (
        <div className="st-pic__none">{missing}</div>
      )}
      {camera && rect && station.polygon.length >= 3 && (
        <svg
          className="st-pic__shape"
          viewBox="0 0 1 1"
          preserveAspectRatio="none"
          aria-hidden="true"
          style={{ left: rect.left, top: rect.top, width: rect.width, height: rect.height }}
        >
          <polygon points={points} fill={look.fill} stroke={look.stroke} strokeWidth={2}
            strokeDasharray="7 5" vectorEffect="non-scaling-stroke" />
        </svg>
      )}
      {cameraName && <span className="st-pic__cam" dir="auto">{cameraName}</span>}
      {chip && <span className={`st-pic__chip st-tone--${tone}`}>{chip}</span>}
      {live && camera && !camera.offline && (
        <span className="st-pic__live">{t('v2.stations.liveBadge')}</span>
      )}
    </div>
  );
}

/** Today's timeline, left to right in every language: it is a clock, and a
 *  clock does not mirror. */
function Timeline({ bars, label, tall }: { bars: TimelineBar[]; label: string; tall?: boolean }) {
 if (bars.length === 0) return null;
  // A flex row of widths, as in the design: a gap between engine bars is an
  // unlabelled spacer, so it shows the track colour, never a state.
  const segments: { key: string; state: TimelineBar['state'] | null; width: number; title?: string }[] = [];
  let cursor = 0;
  [...bars].sort((a, b) => a.start - b.start).forEach((b, i) => {
    if (b.start > cursor) segments.push({ key: `gap${i}`, state: null, width: b.start - cursor });
    segments.push({ key: `${b.from}-${i}`, state: b.state, width: b.width, title: `${b.from} - ${b.to}` });
    cursor = Math.max(cursor, b.start + b.width);
  });
  return (
    <div dir="ltr" role="img" aria-label={label} className={`st-tl${tall ? ' st-tl--tall' : ''}`}>
      {segments.map((g) => (
        <span
          key={g.key}
          className={g.state ? `st-tl--${g.state}` : undefined}
          title={g.title}
          style={{ width: `${g.width * 100}%` }}
        />
      ))}
    </div>
  );
}
