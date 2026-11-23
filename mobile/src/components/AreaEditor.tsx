import '@/styles/editor.css';
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { CameraFrame, type PictureState } from '@/components/CameraFrame';
import { withoutZone } from '@/components/AreaPicture';
import { Field, Select } from '@/components/ui';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  MAX_MINUTES_OR_SECONDS, MIN_AREA_FRACTION, areaMissingKey, clock12, customHoursOk, pointFromTap,
  shapeProblem,
} from '@/app/areaRules';
import { getCameraSources } from '@/services/api';
import type { PictureRect } from '@/services/frame';
import type { AreaPoint, Camera, FaceReachResult, WatchedHours, WatchedMode } from '@/types';

/*  The area editor on a phone (spec 030, slice 4): the console's
 *  `web/src/components/AreaEditor.tsx` with the same exports, props and
 *  behaviour, drawn full screen.
 *
 *  What is true (the three shape rules, why Save is off, the hours rule, how a
 *  tap becomes a point) is `app/areaRules.ts`, shared with the console. The
 *  markup and the page around the picture are the phone's.
 *
 *  A tap becomes a point in fractions of the PICTURE (never pixels, rule 6),
 *  read in the picture's own rectangle from `CameraFrame`'s `onPicture`, so a
 *  phone held upright or sideways saves the same shape. The picture is pinned
 *  left-to-right, so an Arabic interface draws the same shape too. It is live
 *  but carries no recognition boxes (`detections={false}`): this screen is
 *  about a place, not a person (rules 1 and 3).
 *
 *  The editor covers the whole app, so it draws its own title and Close. Close,
 *  Cancel and Escape call `onCancel`; the page owns the address (`?edit=`), so
 *  the phone's Back pops that entry and the page drops the editor. The editor
 *  keeps no history entry of its own. It never locks the screen's direction;
 *  the layout follows the media query. */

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

const AREA_COLOUR = {
  zone: { fill: 'rgba(229, 86, 74, 0.24)', stroke: '#e5564a' },
  station: { fill: 'rgba(62, 199, 118, 0.22)', stroke: '#3ec776' },
} as const;

/** Alert delay for a zone. Used as a child of `AreaEditor` by the zones page.
 *  0 means the moment someone steps in. */
export function ZoneAlertField({ value, onChange }: {
  value: number;
  onChange: (seconds: number) => void;
}) {
  const t = useT();
  return (
    <label className="ed__field">
      <span className="ed__label">{t('v2.editor.alertAfterL')}</span>
      <input className="ed__input ed__input--num" type="number" inputMode="numeric"
        min={0} max={MAX_MINUTES_OR_SECONDS} value={value}
        onChange={(e) => onChange(Math.min(MAX_MINUTES_OR_SECONDS, Math.max(0, Number(e.target.value) || 0)))} />
      <span className="ed__help">{t('v2.editor.alertAfterHelp')}</span>
    </label>
  );
}

/** StationFields tells the editor "One person is chosen but nobody is picked
 *  yet", so Save can say why it is off. The page cannot know this: the choice
 *  lives inside the fields. */
const PickPendingContext = createContext<(pending: boolean) => void>(() => undefined);

/** Assigned person, the face-distance note and the empty limit for a station.
 *  `people` are the names the engine knows; `reach` is what the engine measured
 *  for the chosen camera (null = not measured, which is said, never guessed). */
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
  const names = new Map(people.map((p) => [p.id, p.name]));
  return (
    <>
      <div className="ed__field">
        <span className="ed__label">{t('v2.editor.assignL')}</span>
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
          <Field label={t('v2.editor.pickPerson')}>
            <Select value={assignee} onChange={onAssignee}
              options={['', ...people.map((p) => p.id)]}
              label={(id) => (id === '' ? t('v2.editor.pickPerson') : (names.get(id) ?? id))} />
          </Field>
        )}
        {note && <span className={`ed__help${warn ? ' ed__help--warn' : ''}`}>{note}</span>}
      </div>
      <label className="ed__field">
        <span className="ed__label">{t('v2.editor.limitL')}</span>
        <input className="ed__input ed__input--num" type="number" inputMode="numeric"
          min={1} max={MAX_MINUTES_OR_SECONDS} value={limit}
          onChange={(e) => onLimit(Math.min(MAX_MINUTES_OR_SECONDS, Number(e.target.value) || 0))} />
      </label>
    </>
  );
}

/* ---- the on-screen keyboard ---------------------------------------------- */

/** Is a text field inside the editor focused? Only then can a smaller visual
 *  viewport mean "keyboard". */
function useTyping() {
  const [typing, setTyping] = useState(false);
  useEffect(() => {
    const check = () => {
      const el = document.activeElement;
      setTyping(el instanceof HTMLElement && !!el.closest('.ed') && (
        el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement
        || (el instanceof HTMLInputElement
          && !['button', 'checkbox', 'radio', 'submit', 'reset', 'range'].includes(el.type))));
    };
    document.addEventListener('focusin', check);
    document.addEventListener('focusout', check);
    return () => {
      document.removeEventListener('focusin', check);
      document.removeEventListener('focusout', check);
    };
  }, []);
  return typing;
}

/** The part of the screen that is really visible: it shrinks when the keyboard
 *  opens, so Save is never behind it. `keyboard` is true only while a text
 *  field has focus AND the visual viewport is much shorter than the page's own
 *  viewport. `height * scale` is the visible height in layout pixels, so a
 *  pinch-zoom (smaller height, bigger scale) and a rotation (innerHeight
 *  changes with it) never read as a keyboard. */
function useVisibleArea() {
  const [, setTick] = useState(0);
  const typing = useTyping();
  useEffect(() => {
    const v = window.visualViewport;
    if (!v) return undefined;
    const update = () => setTick((n) => n + 1);
    v.addEventListener('resize', update);
    v.addEventListener('scroll', update);
    window.addEventListener('resize', update);
    return () => {
      v.removeEventListener('resize', update);
      v.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, []);
  const v = window.visualViewport;
  const keyboard = typing && !!v && v.height * v.scale < window.innerHeight * 0.75;
  const area = keyboard && v ? { height: v.height, top: v.offsetTop } : null;
  return { area, keyboard };
}

/** The fewest points a shape can have: read from the shared rule, never a
 *  second copy of the number. */
const MIN_POINTS = (() => {
  let n = 1;
  while (n < 50 && shapeProblem(Array.from({ length: n }, () => ({ x: 0, y: 0 }))) === 'few') n += 1;
  return n;
})();

/** Draw, name and save one area on a camera. Shared by Zones and Stations, so
 *  the two cannot drift. The page adds its own fields as `children` (use
 *  `ZoneAlertField` or `StationFields`); they sit between the hours and Notify.
 *  The page must NOT draw its own header above this. `onDelete` (editing only)
 *  adds the red Delete with its confirm. */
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
  children,
  onSave,
  onCancel,
  onDelete,
  onCameraChange,
}: {
  kind: 'zone' | 'station';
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
  /** Page-specific fields, drawn in the form. */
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
  const [picture, setPicture] = useState<PictureState>('none');
  const [askDelete, setAskDelete] = useState(false);
  const [pickPending, setPickPending] = useState(false);

  const isEditing = editing ?? originalName !== '';
  const isZone = kind === 'zone';
  const { area: visible, keyboard } = useVisibleArea();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || busy) return;
      // A picker sheet that is open takes this Escape for itself.
      if (document.querySelector('.sheet-layer')) return;
      onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });

  // Only cameras that watch for this kind of area (or count people) are
  // offered, as in the design. If the engine will not say what each camera is
  // watched for, or none qualify, every camera is listed rather than none.
  const { data: sources } = useAsync(() => getCameraSources().catch(() => null), [], null);
  const watchFeature = isZone ? 'intrusion' : 'stations';
  const choices = useMemo(() => {
    if (!sources) return cameras;
    const wanted = new Set(sources
      .filter((s) => s.features.includes(watchFeature) || s.features.includes('counting'))
      .map((s) => s.id));
    const listed = cameras.filter((c) => wanted.has(c.id) || c.id === initial?.cameraId);
    return listed.length > 0 ? listed : cameras;
  }, [sources, cameras, watchFeature, initial?.cameraId]);
  const cameraId = choices.some((c) => c.id === chosenCamera) ? chosenCamera : (choices[0]?.id ?? '');
  useEffect(() => {
    // The default pick is a choice too: tell the page (face reach follows it).
    if (chosenCamera === '' && cameraId !== '') onCameraChange?.(cameraId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId]);
  const camera = cameras.find((c) => c.id === cameraId);
  const problem = shapeProblem(points);
  const modes = kind === 'zone' ? ZONE_HOURS : STATION_HOURS;
  const customOk = customHoursOk(kind, watched);
  const hasPicture = !!camera && !camera.offline && !!camera.snapshotUrl;
  const baseMissing = useMemo(() => {
    const why = areaMissingKey({
      kind, hasPicture, name, problem, pointCount: points.length, customOk, extraReady,
    });
    return why ? t(why.key, why.args) : null;
  }, [hasPicture, name, problem, points.length, customOk, extraReady, kind, t]);
  // "One person" chosen but nobody picked: said plainly, after the other reasons.
  const missing = baseMissing ?? (pickPending ? t('v2.editor.needPerson') : null);

  // The stage takes the picture's own shape once it is known, so the picture
  // runs edge to edge across the phone's width.
  const aspect = rect && rect.width > 0 && rect.height > 0
    ? Math.round((rect.width / rect.height) * 1000) / 1000 : 16 / 9;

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
    : t(isZone ? 'v2.editor.drawZone' : 'v2.editor.drawStation');

  return (
    <div
      className={`ed${keyboard ? ' ed--keyboard' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={title}
      style={visible ? { height: visible.height, top: visible.top } : undefined}
    >
      <header className="ed__top">
        <button type="button" className="ed__close" aria-label={t('v2.shell.close')}
          disabled={busy} onClick={onCancel}>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path d="M5 5 L15 15 M15 5 L5 15" stroke="currentColor" strokeWidth="2"
              strokeLinecap="round" />
          </svg>
        </button>
        <h1 className="ed__title">{title}</h1>
      </header>

      <div className="ed__body">
        <div className="ed__pane">
          <div className="ed__stage" dir="ltr"
            style={{ ['--ed-aspect' as string]: aspect }}>
            {camera && hasPicture ? (
              <>
                <CameraFrame camera={withoutZone(camera)} size="lg" live detections={false}
                  badge={null} fill onPicture={setRect} onState={setPicture} />
                {rect && (
                  <div
                    role="button"
                    aria-label={t('v2.phone.drawPicture')}
                    className="ed__layer"
                    onClick={addPoint}
                    data-testid="area-click-layer"
                    style={{
                      left: rect.left, top: rect.top, width: rect.width, height: rect.height,
                    }}
                  >
                    <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true"
                      className="ed__shape">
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
                <span className="ed__pic-name">
                  {camera.name}{picture === 'shown' ? ` · ${t('v2.editor.live')}` : ''}
                </span>
                <span className="ed__pic-count">{t('v2.editor.ptsN', { n: points.length })}</span>
              </>
            ) : (
              <div className="ed__pic-empty">{t('area.editor.needPicture')}</div>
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
          </div>
          <p className="ed__lead">
            {t(isZone ? 'v2.phone.drawLeadZone' : 'v2.phone.drawLeadStation', { n: MIN_POINTS })}
          </p>
        </div>

        <div className="ed__side">
          <div
            className="ed__form"
            onFocus={(e) => {
              // Bring a field into view above the keyboard once it has opened.
              const field = e.target;
              if (field instanceof HTMLInputElement) {
                window.setTimeout(() => field.scrollIntoView({ block: 'center' }), 300);
              }
            }}
          >
            <span className="ed__help">{t('v2.editor.feetNote')}</span>
            <label className="ed__field">
              <span className="ed__label">{t(isZone ? 'v2.editor.zoneName' : 'v2.editor.stationName')}</span>
              <input
                className="ed__input"
                value={name}
                maxLength={80}
                onChange={(e) => setName(e.target.value)}
                placeholder={t(isZone ? 'v2.editor.zoneNamePh' : 'v2.editor.stationNamePh')}
              />
            </label>
            <div className="ed__field">
              <Field label={t('v2.editor.camera')}>
                <Select
                  value={cameraId}
                  options={choices.map((c) => c.id)}
                  label={(id) => choices.find((c) => c.id === id)?.name ?? id}
                  onChange={(id) => {
                    if (id === cameraId) return;
                    setChosenCamera(id);
                    // A shape drawn on one camera must never be saved on another.
                    setPoints([]);
                    onCameraChange?.(id);
                  }}
                />
              </Field>
            </div>

            <div className="ed__field">
              <span className="ed__label">{t('v2.editor.whenActive')}</span>
              <div className="ed__chips">
                {modes.map((m) => (
                  <button key={m} type="button" aria-pressed={watched.mode === m}
                    className={`ed__chip${watched.mode === m ? ' ed__chip--on' : ''}`}
                    onClick={() => setWatched({ mode: m, from: watched.from, to: watched.to })}>
                    {t(m === 'always' ? 'v2.editor.schedAlways'
                      : m === 'outsideWorking' ? 'v2.editor.schedAfter'
                        : m === 'working' ? 'v2.editor.schedWorking' : 'v2.editor.schedCustom')}
                  </button>
                ))}
              </div>
              {watched.mode === 'custom' && (
                <div className="ed__times">
                  <input className="ed__input ed__time" type="time" value={watched.from ?? ''}
                    aria-label={t('v2.editor.from')}
                    onChange={(e) => setWatched({ ...watched, from: e.target.value })} />
                  <span>{t('v2.editor.to')}</span>
                  <input className="ed__input ed__time" type="time" value={watched.to ?? ''}
                    aria-label={t('v2.editor.to')}
                    onChange={(e) => setWatched({ ...watched, to: e.target.value })} />
                </div>
              )}
              {hint && <span className={`ed__help${hintWarn ? ' ed__help--warn' : ''}`}>{hint}</span>}
            </div>

            <PickPendingContext.Provider value={setPickPending}>{children}</PickPendingContext.Provider>

            <div className="ed__field">
              <span className="ed__label">{t('v2.editor.notifyL')}</span>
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
          </div>

          <div className="ed__bar">
            {error && <div role="alert" className="ed__error">{error}</div>}
            {missing && <div className="ed__why">{missing}</div>}
            {askDelete && onDelete && (
              <div className="ed__confirm" role="alert">
                <span>{t('v2.editor.deleteQ', { name: originalName })}</span>
                <div className="ed__confirm-row">
                  <button type="button" className="ed__confirm-btn" disabled={busy} onClick={onDelete}>
                    {t('v2.editor.delete')}
                  </button>
                  <button type="button" className="ed__link" disabled={busy}
                    onClick={() => setAskDelete(false)}>
                    {t('v2.editor.cancel')}
                  </button>
                </div>
              </div>
            )}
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
                {t(isZone ? 'v2.editor.saveZone' : 'v2.editor.saveStation')}
              </button>
              <button type="button" className="ed__link" disabled={busy} onClick={onCancel}>
                {t('v2.editor.cancel')}
              </button>
              {isEditing && onDelete && (
                <button type="button" className="ed__link ed__link--del" disabled={busy}
                  onClick={() => setAskDelete(true)}>
                  {t('v2.editor.delete')}
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
