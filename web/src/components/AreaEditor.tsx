import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { CameraFrame } from '@/components/CameraFrame';
import { withoutZone } from '@/components/AreaPicture';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { getCameraSources } from '@/services/api';
import type { MessageKey } from '@/i18n';
import type { PictureRect } from '@/services/frame';
import type { AreaPoint, Camera, FaceReachResult, WatchedHours, WatchedMode } from '@/types';
import {
  MAX_MINUTES_OR_SECONDS, MIN_AREA_FRACTION, areaMissingKey, clock12, customHoursOk, pointFromTap,
  shapeProblem,
} from '@/app/areaRules';

// The rules live in `app/areaRules.ts`, shared with the phone's editor. These
// are re-exported so the pages' imports from here keep working.
export { MAX_MINUTES_OR_SECONDS, MIN_AREA_FRACTION, shapeProblem };

/** The fields every area has. The page adds its own (alert timing for a zone,
 *  assignee and limit for a station) through `children` and says whether they
 *  are complete through `extraReady`. */
export interface AreaBase {
  name: string;
  cameraId: string;
  polygon: AreaPoint[];
  watched: WatchedHours;
  notifyInApp: boolean;
  notifyEmail: boolean;
}

const ZONE_HOURS: WatchedMode[] = ['always', 'outsideWorking', 'custom'];
const STATION_HOURS: WatchedMode[] = ['working', 'custom'];

/** The words that change with the kind of area: one row each, so a new kind is
 *  one more row and not another ternary. */
const WORDS: Record<'zone' | 'station' | 'room', {
  add: MessageKey; back: MessageKey; lead: MessageKey; nameL: MessageKey;
  namePh: MessageKey; save: MessageKey; working: MessageKey;
  del: MessageKey; keep: MessageKey;
}> = {
  zone: {
    add: 'v2.editor.drawZone', back: 'v2.editor.backZones', lead: 'v2.editor.leadZone',
    nameL: 'v2.editor.zoneName', namePh: 'v2.editor.zoneNamePh', save: 'v2.editor.saveZone',
    working: 'v2.editor.schedWorking', del: 'v2.editor.delete', keep: 'v2.editor.cancel',
  },
  station: {
    add: 'v2.editor.drawStation', back: 'v2.editor.backStations', lead: 'v2.editor.leadStation',
    nameL: 'v2.editor.stationName', namePh: 'v2.editor.stationNamePh', save: 'v2.editor.saveStation',
    working: 'v2.editor.schedWorking', del: 'v2.editor.delete', keep: 'v2.editor.cancel',
  },
  room: {
    add: 'v2.rooms.editorAdd', back: 'v2.rooms.editorBack', lead: 'v2.rooms.editorLead',
    nameL: 'v2.rooms.editorName', namePh: 'v2.rooms.editorNamePh', save: 'v2.rooms.editorSave',
    working: 'v2.rooms.editorHours', del: 'v2.rooms.editorDelete', keep: 'v2.rooms.editorKeep',
  },
};

const AREA_COLOUR = {
  zone: { fill: 'rgba(229, 86, 74, 0.24)', stroke: '#e5564a' },
  station: { fill: 'rgba(62, 199, 118, 0.22)', stroke: '#3ec776' },
  room: { fill: 'rgba(62, 199, 118, 0.14)', stroke: '#3ec776' },
} as const;

/** Alert delay for a zone, drawn as the design's field. Used as a child of
 *  `AreaEditor` by the zones page. 0 means the moment someone steps in. */
export function ZoneAlertField({ value, onChange }: {
  value: number;
  onChange: (seconds: number) => void;
}) {
  const t = useT();
  return (
    <label className="ed__field">
      {t('v2.editor.alertAfterL')}
      <input type="number" min={0} max={MAX_MINUTES_OR_SECONDS} value={value}
        onChange={(e) => onChange(Math.min(MAX_MINUTES_OR_SECONDS, Math.max(0, Number(e.target.value) || 0)))} />
      <span className="ed__help">{t('v2.editor.alertAfterHelp')}</span>
    </label>
  );
}

/** StationFields tells the editor "One person is chosen but nobody is picked
 *  yet", so Save can say why it is off. The page cannot know this: the choice
 *  lives inside the fields. */
const PickPendingContext = createContext<(pending: boolean) => void>(() => undefined);

/** Assigned person, the face-distance note and the empty limit for a station,
 *  drawn as the design's fields. `people` are the names the engine knows;
 *  `reach` is what the engine measured for the chosen camera (null = not
 *  measured, which is said, never guessed). */
export function StationFields({ people, assignee, onAssignee, limit, onLimit, reach, reachUnknown }: {
  people: { id: string; name: string }[];
  assignee: string;
  onAssignee: (id: string) => void;
  limit: number;
  onLimit: (minutes: number) => void;
  reach: FaceReachResult | null;
  /** Wording for "not measured", from the page that knows why. */
  reachUnknown: string;
}) {
  const t = useT();
  // "One person" is a choice of its own: a station with an assignee opens on it.
  const [oneChosen, setOneChosen] = useState(assignee !== '');
  const one = oneChosen || assignee !== '';
  const setPending = useContext(PickPendingContext);
  useEffect(() => {
    setPending(one && assignee === '');
    return () => setPending(false);
  }, [one, assignee, setPending]);
  const near = reach !== null && reach.facePx !== null && reach.facePx >= reach.needed;
  let note = one ? '' : t('v2.editor.anyoneNote');
  let warn = false;
  if (one && assignee) {
    if (!reach || reach.facePx === null) {
      note = reachUnknown;
      warn = true;
    } else if (near) {
      note = t('v2.editor.faceOk');
    } else {
      note = t('v2.editor.faceFar', { needed: reach.needed });
      warn = true;
    }
  }
  return (
    <>
      <div className="ed__field">
        {t('v2.editor.assignL')}
        <div className="ed__chips" role="group" aria-label={t('v2.editor.assignL')}>
          <button type="button" aria-pressed={!one}
            className={`ed__chip${!one ? ' ed__chip--on' : ''}`}
            onClick={() => { setOneChosen(false); onAssignee(''); }}>
            {t('v2.editor.anyoneArea')}
          </button>
          <button type="button" aria-pressed={one}
            className={`ed__chip${one ? ' ed__chip--on' : ''}`}
            onClick={() => setOneChosen(true)}>
            {t('v2.editor.onePerson')}
          </button>
        </div>
        {one && (
          <select value={assignee} aria-label={t('v2.editor.pickPerson')}
            onChange={(e) => onAssignee(e.target.value)}>
            <option value="">{t('v2.editor.pickPerson')}</option>
            {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        )}
        {note && <span className={`ed__help${warn ? ' ed__help--warn' : ''}`}>{note}</span>}
      </div>
      <label className="ed__field">
        {t('v2.editor.limitL')}
        <input type="number" min={1} max={MAX_MINUTES_OR_SECONDS} value={limit}
          onChange={(e) => onLimit(Math.min(MAX_MINUTES_OR_SECONDS, Number(e.target.value) || 0))} />
      </label>
    </>
  );
}

/** Draw, name and save one area on a camera.
 *
 *  Shared by Zones and Stations, so the two cannot drift. A second screen: back
 *  link, title and lead, then the picture on the left and the form card on the
 *  right. The picture is live but carries **no recognition boxes**
 *  (`detections={false}`): this page is about a place, and a name on a body here
 *  answers a question nobody asked.
 *
 *  A click becomes a point in fractions of the PICTURE (never pixels), so what
 *  is saved does not depend on the screen it was drawn on. Drawing is
 *  direction-independent: the picture is pinned left-to-right and the clicks
 *  are read in physical coordinates, so an Arabic interface draws the same
 *  shape.
 *
 *  The page adds its own fields as `children` (use `ZoneAlertField` or
 *  `StationFields`); they sit in the form card between the hours and Notify.
 *  The page must NOT draw a PageHeader above this: the editor draws its own
 *  title. `onDelete` (editing only) adds the red Delete link with its inline
 *  confirm bar. */
export function AreaEditor({
  kind,
  cameras,
  initial,
  editing,
  hasHoursSettings = true,
  workingHours,
  busy,
  error,
  extraReady = true,
  extraMissing = null,
  extraDirty = false,
  belowPicture,
  children,
  onSave,
  onCancel,
  onDelete,
  onCameraChange,
}: {
  kind: 'zone' | 'station' | 'room';
  cameras: Camera[];
  initial?: Partial<AreaBase>;
  /** True when changing an existing area. Defaults to "it has a name". */
  editing?: boolean;
  /** Whether Settings has working hours; stated, never guessed. */
  hasHoursSettings?: boolean;
  /** The working hours from Settings, "HH:MM", to word the hours hint. */
  workingHours?: { from: string; to: string } | null;
  busy: boolean;
  error: string | null;
  extraReady?: boolean;
  /** Rooms: why the page's own fields cannot be saved yet, in words. */
  extraMissing?: string | null;
  /** Rooms: the page's own fields changed (the discard bar needs it). */
  extraDirty?: boolean;
  /** Rooms: a block under the drawing buttons (the floor ruler). */
  belowPicture?: ReactNode;
  /** Page-specific fields, drawn in the form card. */
  children?: ReactNode;
  onSave: (draft: AreaBase) => void;
  onCancel: () => void;
  /** Only when editing: removes the area. The page does the call. */
  onDelete?: () => void;
  onCameraChange?: (cameraId: string) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [chosenCamera, setChosenCamera] = useState(initial?.cameraId ?? '');
  const [name, setName] = useState(initial?.name ?? '');
  const [originalName] = useState(initial?.name ?? '');
  const [points, setPoints] = useState<AreaPoint[]>(initial?.polygon ?? []);
  const [watched, setWatched] = useState<WatchedHours>(
    initial?.watched ?? { mode: kind === 'zone' ? 'always' : 'working' },
  );
  const [inApp, setInApp] = useState(initial?.notifyInApp ?? true);
  const [email, setEmail] = useState(initial?.notifyEmail ?? false);
  const [rect, setRect] = useState<PictureRect | null>(null);
  const [askDelete, setAskDelete] = useState(false);
  const [pickPending, setPickPending] = useState(false);
  const [askDiscard, setAskDiscard] = useState(false);

  const isEditing = editing ?? originalName !== '';
  const isZone = kind === 'zone';
  const isRoom = kind === 'room';
  const words = WORDS[kind];
  // Only cameras that watch for this kind of area (or count people) are
  // offered, as in the design. If the engine will not say what each camera is
  // watched for, or none qualify, every camera is listed rather than none.
  const { data: sources } = useAsync(() => getCameraSources().catch(() => null), [], null);
  const watchFeature = isZone ? 'intrusion' : 'stations';
  const choices = useMemo(() => {
    // A room can be drawn on any camera: saving it switches Rooms on for that camera.
    if (!sources || isRoom) return cameras;
    const wanted = new Set(sources
      .filter((s) => s.features.includes(watchFeature) || s.features.includes('counting'))
      .map((s) => s.id));
    const listed = cameras.filter((c) => wanted.has(c.id) || c.id === initial?.cameraId);
    return listed.length > 0 ? listed : cameras;
  }, [sources, cameras, watchFeature, initial?.cameraId, isRoom]);
  const cameraId = choices.some((c) => c.id === chosenCamera) ? chosenCamera : (choices[0]?.id ?? '');
  useEffect(() => {
    // The default pick is a choice too: tell the page (face reach follows it).
    if (chosenCamera === '' && cameraId !== '') onCameraChange?.(cameraId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId]);
  const camera = cameras.find((c) => c.id === cameraId);
  const problem = shapeProblem(points);
  const modes = isZone ? ZONE_HOURS : STATION_HOURS;
  const customOk = customHoursOk(kind, watched);
  const hasPicture = !!camera && !camera.offline && !!camera.snapshotUrl;
  const baseMissing = useMemo(() => {
    const why = areaMissingKey({
      kind, hasPicture, name, problem, pointCount: points.length, customOk, extraReady,
    });
    return why ? t(why.key, why.args) : null;
  }, [hasPicture, name, problem, points.length, customOk, extraReady, kind, t]);
  // "One person" chosen but nobody picked: said plainly, after the other reasons.
  const missing = baseMissing ?? extraMissing ?? (pickPending ? t('v2.editor.needPerson') : null);

  function addPoint(event: React.MouseEvent<HTMLDivElement>) {
    const point = pointFromTap(event.currentTarget.getBoundingClientRect(),
      event.clientX, event.clientY);
    if (point) setPoints((p) => [...p, point]);
  }

  const line = points.map((p) => `${p.x},${p.y}`).join(' ');
  const colour = AREA_COLOUR[kind];

  function hoursHint(): string {
    if (watched.mode === 'always') return t('v2.editor.hintAlways');
    if (watched.mode === 'custom') {
      return watched.from && watched.to
        ? t(isZone ? 'v2.editor.hintCustom' : 'v2.editor.hintTimedCustom',
          { a: clock12(watched.from, language), b: clock12(watched.to, language) }) : '';
    }
    if (!hasHoursSettings) return t('area.editor.noWorkingHours');
    if (!workingHours) return '';
    // Outside working hours runs from the end of the day to its start.
    return watched.mode === 'outsideWorking'
      ? t('v2.editor.hintAfter', {
        a: clock12(workingHours.to, language), b: clock12(workingHours.from, language),
      })
      : t('v2.editor.hintWorking', {
        a: clock12(workingHours.from, language), b: clock12(workingHours.to, language),
      });
  }
  const hint = hoursHint();
  const hintWarn = !hasHoursSettings && watched.mode !== 'custom' && watched.mode !== 'always';

  const title = isEditing
    ? t('v2.editor.editX', { name: originalName })
    : t(words.add);

  // Rooms ask before throwing away what was typed or drawn.
  const startWatched: WatchedHours = initial?.watched ?? { mode: 'working' };
  const dirty = extraDirty
    || name !== (initial?.name ?? '')
    || JSON.stringify(points) !== JSON.stringify(initial?.polygon ?? [])
    || (chosenCamera !== '' && chosenCamera !== (initial?.cameraId ?? ''))
    || watched.mode !== startWatched.mode
    || (watched.mode === 'custom'
      && (watched.from !== startWatched.from || watched.to !== startWatched.to))
    || inApp !== (initial?.notifyInApp ?? true)
    || email !== (initial?.notifyEmail ?? false);
  function leave() {
    if (isRoom && dirty) setAskDiscard(true);
    else onCancel();
  }

  return (
    <div className="ed">
      <button type="button" className="ed__back" onClick={leave} disabled={busy}>
        {t(words.back)}
      </button>
      {askDiscard && (
        <div className="ed__confirm" role="alert">
          <span>{t('v2.rooms.discardQ')}</span>
          <button type="button" className="ed__confirm-btn" disabled={busy} onClick={onCancel}>
            {t('v2.rooms.discard')}
          </button>
          <button type="button" className="ed__link" onClick={() => setAskDiscard(false)}>
            {t('v2.rooms.stay')}
          </button>
        </div>
      )}
      <div>
        <h1 className="ed__title">{title}</h1>
        <div className="ed__lead">{t(words.lead)}</div>
      </div>

      <div className="ed__cols">
        <div className="ed__left">
          <div className="ed__pic" role="img" aria-label={t('v2.editor.pictureLabel')}>
            {camera && hasPicture ? (
              <div className="ed__stage" dir="ltr">
                <CameraFrame camera={withoutZone(camera)} size="lg" live detections={false}
                  badge={null} fill onPicture={setRect} />
                {rect && (
                  <div
                    role="presentation"
                    onClick={addPoint}
                    data-testid="area-click-layer"
                    style={{
                      position: 'absolute',
                      left: rect.left,
                      top: rect.top,
                      width: rect.width,
                      height: rect.height,
                      cursor: 'crosshair',
                    }}
                  >
                    <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true"
                      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%',
                        pointerEvents: 'none' }}>
                      {points.length >= 3 ? (
                        <polygon points={line} fill={colour.fill} stroke={colour.stroke}
                          strokeWidth={2} strokeDasharray="7 5"
                          vectorEffect="non-scaling-stroke" />
                      ) : points.length >= 2 ? (
                        <polyline points={line} fill="none" stroke={colour.stroke}
                          strokeWidth={2} strokeDasharray="7 5"
                          vectorEffect="non-scaling-stroke" />
                      ) : null}
                    </svg>
                    {points.map((p, i) => (
                      <span
                        key={`${p.x}-${p.y}-${i}`}
                        className="ed__dot"
                        style={{
                          left: `${p.x * 100}%`,
                          top: `${p.y * 100}%`,
                          ['--ed-area' as string]: colour.stroke,
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="ed__pic-empty">{t('area.editor.needPicture')}</div>
            )}
            {camera && hasPicture && (
              <>
                <span className="ed__pic-name">{camera.name} · {t('v2.editor.live')}</span>
                <span className="ed__pic-hint">
                  {t('v2.editor.clickHint')} · {t('v2.editor.ptsN', { n: points.length })}
                </span>
              </>
            )}
          </div>
          <div className="ed__tools">
            <button type="button" className="ed__tool" disabled={points.length === 0}
              onClick={() => setPoints((p) => p.slice(0, -1))}>
              {t('v2.editor.undo')}
            </button>
            <button type="button" className="ed__tool" disabled={points.length === 0}
              onClick={() => setPoints([])}>
              {t('v2.editor.clear')}
            </button>
            <span className="ed__feet">{t('v2.editor.feetNote')}</span>
          </div>
          {belowPicture}
        </div>

        <div className="ed__form">
          <label className="ed__field">
            {t(words.nameL)}
            <input
              value={name}
              maxLength={80}
              onChange={(e) => setName(e.target.value)}
              placeholder={t(words.namePh)}
            />
          </label>
          <label className="ed__field">
            {t('v2.editor.camera')}
            <select
              value={cameraId}
              onChange={(e) => {
                setChosenCamera(e.target.value);
                setPoints([]);
                onCameraChange?.(e.target.value);
              }}
            >
              {choices.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.offline ? t('v2.rooms.editorOffline', { name: c.name }) : c.name}
                </option>
              ))}
            </select>
          </label>

          <div className="ed__field">
            {t('v2.editor.whenActive')}
            <div className="ed__chips">
              {modes.map((m) => (
                <button key={m} type="button" aria-pressed={watched.mode === m}
                  className={`ed__chip${watched.mode === m ? ' ed__chip--on' : ''}`}
                  onClick={() => setWatched({ mode: m, from: watched.from, to: watched.to })}>
                  {t(m === 'always' ? 'v2.editor.schedAlways'
                    : m === 'outsideWorking' ? 'v2.editor.schedAfter'
                      : m === 'working' ? words.working : 'v2.editor.schedCustom')}
                </button>
              ))}
            </div>
            {watched.mode === 'custom' && (
              <div className="ed__times">
                <input className="ed__time" type="time" value={watched.from ?? ''}
                  aria-label={t('v2.editor.from')}
                  onChange={(e) => setWatched({ ...watched, from: e.target.value })} />
                <span>{t('v2.editor.to')}</span>
                <input className="ed__time" type="time" value={watched.to ?? ''}
                  aria-label={t('v2.editor.to')}
                  onChange={(e) => setWatched({ ...watched, to: e.target.value })} />
              </div>
            )}
            {hint && <span className={`ed__help${hintWarn ? ' ed__help--warn' : ''}`}>{hint}</span>}
          </div>

          <PickPendingContext.Provider value={setPickPending}>{children}</PickPendingContext.Provider>

          <div className="ed__field">
            {t('v2.editor.notifyL')}
            <div className="ed__chips">
              <button type="button" aria-pressed={inApp}
                className={`ed__chip${inApp ? ' ed__chip--on' : ''}`}
                onClick={() => setInApp(!inApp)}>
                {t('v2.editor.chInApp')}
              </button>
              <button type="button" aria-pressed={email}
                className={`ed__chip${email ? ' ed__chip--on' : ''}`}
                onClick={() => setEmail(!email)}>
                {t('v2.editor.chEmail')}
              </button>
            </div>
            <span className="ed__help">{t('v2.editor.notifyHelp')}</span>
          </div>

          {error && <div role="alert" className="ed__error">{error}</div>}
          {missing && <div className="ed__why">{missing}</div>}

          <div className="ed__actions">
            <button
              type="button"
              className="ed__save"
              disabled={busy}
              aria-disabled={missing !== null}
              data-incomplete={missing !== null ? '' : undefined}
              onClick={() => {
                // Not a dead button: until it can save, pressing it says why.
                if (missing !== null) { toast.show(missing, 'warn'); return; }
                onSave({
                name: name.trim(), cameraId, polygon: points, watched,
                notifyInApp: inApp, notifyEmail: email,
                });
              }}
            >
              {t(words.save)}
            </button>
            <button type="button" className="ed__link" disabled={busy} onClick={leave}>
              {t('v2.editor.cancel')}
            </button>
            {isEditing && onDelete && (
              <button type="button" className="ed__link ed__link--del" disabled={busy}
                onClick={() => setAskDelete(true)}>
                {t(words.del)}
              </button>
            )}
          </div>

          {askDelete && onDelete && (
            <div className="ed__confirm" role="alert">
              <span>{t('v2.editor.deleteQ', { name: originalName })}</span>
              <button type="button" className="ed__confirm-btn" disabled={busy} onClick={onDelete}>
                {t('v2.editor.delete')}
              </button>
              <button type="button" className="ed__link" disabled={busy}
                onClick={() => setAskDelete(false)}>
                {t(words.keep)}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
