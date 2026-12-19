import '@/styles/editor.css';
import '@/styles/nursery/rooms.css';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { CameraFrame, type PictureState } from '@/components/CameraFrame';
import { withoutZone } from '@/components/AreaPicture';
import { Field, Select } from '@/components/ui';
import type { AreaBase } from '@/components/AreaEditor';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  areaMissingKey, clock12, customHoursOk, pointFromTap, shapeProblem,
} from '@/app/areaRules';
import type { PictureRect } from '@/services/frame';
import type { AreaPoint, Camera, WatchedHours, WatchedMode } from '@/types';

/*  The room's area editor on a phone (spec 039). The console's shared
 *  `AreaEditor` with `kind="room"`, drawn the way the phone's own area editor
 *  is (`components/AreaEditor.tsx`, full screen, the picture edge to edge, the
 *  form below it). The phone's shared editor only knows zones and stations and
 *  is owned by other pages, so rooms keep a copy of their own here: same rules
 *  (`app/areaRules.ts`), the room's words, plus what a room adds - the block
 *  under the drawing buttons (the floor ruler), the page's own fields in
 *  `extraMissing` / `extraDirty`, and "Discard changes?" before throwing
 *  away what was typed or drawn.
 *
 *  A tap becomes a point in fractions of the PICTURE (rule 6), read in the
 *  picture's own rectangle. The picture is pinned left to right, so an Arabic
 *  interface draws the same shape. No recognition boxes (`detections={false}`):
 *  this screen is about a place, not a person (rules 1 and 3). */

const ROOM_HOURS: WatchedMode[] = ['working', 'custom'];
const ROOM_COLOUR = { fill: 'rgba(62, 199, 118, 0.14)', stroke: '#3ec776' } as const;

/* ---- the on-screen keyboard (as the phone's shared editor) -------------- */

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
 *  opens, so Save is never behind it. */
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

/** Draw, name and save one room's floor on a camera. */
export function RoomAreaEditor({
  cameras,
  initial,
  editing,
  hasHoursSettings = true,
  workingHours,
  busy,
  error,
  extraMissing = null,
  extraDirty = false,
  belowPicture,
  children,
  onSave,
  onCancel,
  onDelete,
  onCameraChange,
}: {
  cameras: Camera[];
  initial?: Partial<AreaBase>;
  editing?: boolean;
  /** Whether Settings has working hours; stated, never guessed. */
  hasHoursSettings?: boolean;
  workingHours?: { from: string; to: string } | null;
  busy: boolean;
  error: string | null;
  /** Why the page's own fields cannot be saved yet, in words. */
  extraMissing?: string | null;
  /** The page's own fields changed (the discard question needs it). */
  extraDirty?: boolean;
  /** A block under the drawing buttons (the floor ruler). */
  belowPicture?: ReactNode;
  /** The page's own fields, drawn in the form. */
  children?: ReactNode;
  onSave: (draft: AreaBase) => void;
  onCancel: () => void;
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
  const [watched, setWatched] = useState<WatchedHours>(initial?.watched ?? { mode: 'working' });
  const [inApp, setInApp] = useState(initial?.notifyInApp ?? true);
  const [email, setEmail] = useState(initial?.notifyEmail ?? false);
  const [rect, setRect] = useState<PictureRect | null>(null);
  const [picture, setPicture] = useState<PictureState>('none');
  const [askDelete, setAskDelete] = useState(false);
  const [askDiscard, setAskDiscard] = useState(false);

  const isEditing = editing ?? originalName !== '';
  const { area: visible, keyboard } = useVisibleArea();

  // A room can be drawn on any camera: saving it switches Rooms on for that camera.
  const choices = cameras;
  const cameraId = choices.some((c) => c.id === chosenCamera) ? chosenCamera : (choices[0]?.id ?? '');
  useEffect(() => {
    if (chosenCamera === '' && cameraId !== '') onCameraChange?.(cameraId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId]);
  const camera = cameras.find((c) => c.id === cameraId);
  const problem = shapeProblem(points);
  const customOk = customHoursOk('room', watched);
  const hasPicture = !!camera && !camera.offline && !!camera.snapshotUrl;
  const baseMissing = useMemo(() => {
    const why = areaMissingKey({
      kind: 'room', hasPicture, name, problem, pointCount: points.length, customOk, extraReady: true,
    });
    return why ? t(why.key, why.args) : null;
  }, [hasPicture, name, problem, points.length, customOk, t]);
  const missing = baseMissing ?? extraMissing;

  const aspect = rect && rect.width > 0 && rect.height > 0
    ? Math.round((rect.width / rect.height) * 1000) / 1000 : 16 / 9;

  function addPoint(event: React.MouseEvent<HTMLDivElement>) {
    const point = pointFromTap(event.currentTarget.getBoundingClientRect(),
      event.clientX, event.clientY);
    if (point) setPoints((p) => [...p, point]);
  }

  const line = points.map((p) => `${p.x},${p.y}`).join(' ');

  function hoursHint(): string {
    if (watched.mode === 'custom') {
      return watched.from && watched.to
        ? t('v2.editor.hintTimedCustom',
          { a: clock12(watched.from, language), b: clock12(watched.to, language) }) : '';
    }
    if (!hasHoursSettings) return t('area.editor.noWorkingHours');
    if (!workingHours) return '';
    return t('v2.editor.hintWorking', {
      a: clock12(workingHours.from, language), b: clock12(workingHours.to, language),
    });
  }
  const hint = hoursHint();
  const hintWarn = !hasHoursSettings && watched.mode !== 'custom';

  const title = isEditing ? t('v2.editor.editX', { name: originalName }) : t('v2.rooms.editorAdd');

  // Ask before throwing away what was typed or drawn.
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
    if (dirty) setAskDiscard(true);
    else onCancel();
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || busy) return;
      if (document.querySelector('.sheet-layer')) return;
      leave();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });

  return (
    <div
      className={`ed${keyboard ? ' ed--keyboard' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={title}
      style={visible ? { height: visible.height, top: visible.top } : undefined}
    >
      <header className="ed__top">
        <button type="button" className="ed__close" aria-label={t('v2.rooms.editorBack')}
          disabled={busy} onClick={leave}>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path d="M5 5 L15 15 M15 5 L5 15" stroke="currentColor" strokeWidth="2"
              strokeLinecap="round" />
          </svg>
        </button>
        <h1 className="ed__title">{title}</h1>
      </header>

      <div className="ed__body">
        <div className="ed__pane">
          <div className="ed__stage" dir="ltr" style={{ ['--ed-aspect' as string]: aspect }}>
            {camera && hasPicture ? (
              <>
                <CameraFrame camera={withoutZone(camera)} size="lg" live detections={false}
                  badge={null} fill onPicture={setRect} onState={setPicture} />
                {rect && (
                  <div
                    role="button"
                    aria-label={t('v2.editor.pictureLabel')}
                    className="ed__layer"
                    onClick={addPoint}
                    data-testid="area-click-layer"
                    style={{ left: rect.left, top: rect.top, width: rect.width, height: rect.height }}
                  >
                    <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true"
                      className="ed__shape">
                      {points.length >= 3 ? (
                        <polygon points={line} fill={ROOM_COLOUR.fill} stroke={ROOM_COLOUR.stroke}
                          strokeWidth={2} strokeDasharray="7 5"
                          vectorEffect="non-scaling-stroke" />
                      ) : points.length >= 2 ? (
                        <polyline points={line} fill="none" stroke={ROOM_COLOUR.stroke}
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
                          ['--ed-area' as string]: ROOM_COLOUR.stroke,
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
          <p className="ed__lead">{t('v2.rooms.editorLead')}</p>
        </div>

        <div className="ed__side">
          <div
            className="ed__form"
            onFocus={(e) => {
              const field = e.target;
              if (field instanceof HTMLInputElement) {
                window.setTimeout(() => field.scrollIntoView({ block: 'center' }), 300);
              }
            }}
          >
            <span className="ed__help">{t('v2.editor.feetNote')}</span>
            {belowPicture}
            <label className="ed__field">
              <span className="ed__label">{t('v2.rooms.editorName')}</span>
              <input
                className="ed__input"
                value={name}
                maxLength={80}
                onChange={(e) => setName(e.target.value)}
                placeholder={t('v2.rooms.editorNamePh')}
              />
            </label>
            <div className="ed__field">
              <Field label={t('v2.editor.camera')}>
                <Select
                  value={cameraId}
                  options={choices.map((c) => c.id)}
                  label={(id) => {
                    const c = choices.find((x) => x.id === id);
                    if (!c) return id;
                    return c.offline ? t('v2.rooms.editorOffline', { name: c.name }) : c.name;
                  }}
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
                {ROOM_HOURS.map((m) => (
                  <button key={m} type="button" aria-pressed={watched.mode === m}
                    className={`ed__chip${watched.mode === m ? ' ed__chip--on' : ''}`}
                    onClick={() => setWatched({ mode: m, from: watched.from, to: watched.to })}>
                    {t(m === 'working' ? 'v2.rooms.editorHours' : 'v2.editor.schedCustom')}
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

            {children}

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
            {askDiscard && (
              <div className="ed__confirm" role="alert">
                <span>{t('v2.rooms.discardQ')}</span>
                <div className="ed__confirm-row">
                  <button type="button" className="ed__confirm-btn" disabled={busy} onClick={onCancel}>
                    {t('v2.rooms.discard')}
                  </button>
                  <button type="button" className="ed__link" onClick={() => setAskDiscard(false)}>
                    {t('v2.rooms.stay')}
                  </button>
                </div>
              </div>
            )}
            {askDelete && onDelete && (
              <div className="ed__confirm" role="alert">
                <span>{t('v2.editor.deleteQ', { name: originalName })}</span>
                <div className="ed__confirm-row">
                  <button type="button" className="ed__confirm-btn" disabled={busy} onClick={onDelete}>
                    {t('v2.editor.delete')}
                  </button>
                  <button type="button" className="ed__link" disabled={busy}
                    onClick={() => setAskDelete(false)}>
                    {t('v2.rooms.editorKeep')}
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
                {t('v2.rooms.editorSave')}
              </button>
              <button type="button" className="ed__link" disabled={busy} onClick={leave}>
                {t('v2.editor.cancel')}
              </button>
              {isEditing && onDelete && (
                <button type="button" className="ed__link ed__link--del" disabled={busy}
                  onClick={() => setAskDelete(true)}>
                  {t('v2.rooms.editorDelete')}
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
