/** Enrol a face, on the phone (spec 030, slice 2).
 *
 *  The console's page on a narrow screen: the details, then the photos, then
 *  Saved. The engine-session rules are the console's; see
 *  `web/src/pages/Enrol.tsx`. What the phone changes is only the drawing, plus
 *  one colour: the face outline and its label are amber. Green means a
 *  recognised name on this product and nobody is named here.
 *
 *  What decides truth (which preview is fresh, what the status line says, how
 *  a failed save reads) lives in `app/enrolGuide.ts`, shared with the console. */

import '@/styles/enrol.css';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useBlocker, useNavigate } from 'react-router-dom';
import { CameraFrame } from '@/components/CameraFrame';
import { Field, Select } from '@/components/ui';
import {
  addEnrolmentPhoto,
  cancelEnrolment,
  captureEnrolmentPhoto,
  commitEnrolment,
  getCameras,
  getEnrolmentPreview,
  getGroups,
  removeEnrolmentPhoto,
  startEnrolment,
} from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { ApiError } from '@/services/http';
import type * as W from '@/services/wire';
import { enrolmentReasonLine } from '@/services/format';
import type { Camera, PersonType } from '@/types';
import {
  PHONE_ENROL_TYPES, PREVIEW_REFRESH_MS, enrolMeta, groupChoices, previewIsFresh, previewStatus, saveFailedText,
} from '@/app/enrolGuide';

/** Thumbnails the browser holds, keyed by the engine's photo id. Uploads only:
 *  the engine reads its own frame for a camera capture and keeps no pixels. */
type Thumbs = Record<string, string>;

export function Enrol() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();

  const [name, setName] = useState('');
  const [type, setType] = useState<PersonType>('Staff');
  const [group, setGroup] = useState('');
  const [detail, setDetail] = useState('');
  const [groupNames, setGroupNames] = useState<string[]>([]);

  const [session, setSession] = useState<W.EnrolmentSession | null>(null);
  const [thumbs, setThumbs] = useState<Thumbs>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraId, setCameraId] = useState('');
  const [preview, setPreview] = useState<W.EnrolmentPreview | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const fileInput = useRef<HTMLInputElement>(null);
  const objectUrls = useRef<string[]>([]);
  const latestSession = useRef<W.EnrolmentSession | null>(null);
  useEffect(() => {
    latestSession.current = session;
  }, [session]);
  const sessionRef = useRef<W.EnrolmentSession | null>(null);
  sessionRef.current = session;

  useEffect(() => {
    void getCameras(language)
      .then((list) => {
        setCameras(list);
        const firstOnline = list.find((c) => !c.offline);
        if (firstOnline) setCameraId((current) => current || firstOnline.id);
      })
      .catch(() => setCameras([]));
  }, []);

  useEffect(() => {
    void getGroups(language)
      .then((list) => setGroupNames(groupChoices(list)))
      .catch(() => setGroupNames([]));
  }, [language]);

  useEffect(
    () => () => {
      objectUrls.current.forEach((url) => URL.revokeObjectURL(url));
      // Left with a session open and nothing staged: close it on the engine.
      // (With photos the leave banner asks first and discards itself.)
      const open = sessionRef.current;
      if (open && open.photos.length === 0) void cancelEnrolment(open.id).catch(() => undefined);
    },
    [],
  );

  const live = useMemo(() => cameras.find((c) => c.id === cameraId) ?? null, [cameras, cameraId]);
  const hasPhotos = (session?.photos.length ?? 0) > 0;

  // Leaving with photos taken asks first, whichever way the person goes: the
  // shell's Back, the tab bar, the browser's back.
  const leaveBanner = useRef<HTMLDivElement>(null);
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hasPhotos && currentLocation.pathname !== nextLocation.pathname,
  );

  useEffect(() => {
    if (blocker.state === 'blocked') {
      leaveBanner.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [blocker.state]);

  useEffect(() => {
    if (!hasPhotos) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [hasPhotos]);

  useEffect(() => {
    if (!session) return;
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, [session]);

  // Keyed on the id, not the object: the engine returns a new session after
  // every staged photo and the poll must survive that.
  const sessionId = session?.id ?? null;
  useEffect(() => {
    if (!sessionId || !cameraId) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    const poll = () => {
      void getEnrolmentPreview(cameraId)
        .then((result) => { if (!cancelled) setPreview(result); })
        .catch(() => { /* a dropped poll is not worth a message; the next lands soon */ });
    };
    poll();
    const timer = setInterval(poll, PREVIEW_REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [sessionId, cameraId]);

  const previewFresh = previewIsFresh(preview, now);
  const camDown = !!live?.offline;
  const status = previewStatus(t, !!session, !!live && !camDown, preview, previewFresh);

  const say = useCallback((err: unknown) => {
    setError(
      err instanceof ApiError || err instanceof Error ? err.message : t('enrol.somethingWentWrong'),
    );
  }, [t]);

  async function begin() {
    if (!name.trim()) {
      toast.show(t('v2.people.needName'), 'warn');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setSession(await startEnrolment({ name: name.trim(), type, group, detail }));
    } catch (err) {
      say(err);
    } finally {
      setBusy(false);
    }
  }

  async function stage(call: () => Promise<W.EnrolmentSession>, thumbUrl: string | null) {
    setBusy(true);
    setError(null);
    try {
      // Ids before THIS upload, from the engine's last answer (not the render's thumbs).
      const before = new Set((latestSession.current?.photos ?? []).map((p) => p.id));
      const next = await call();
      latestSession.current = next;
      if (thumbUrl) {
        const fresh = next.photos.find((p) => !before.has(p.id));
        if (fresh) {
          objectUrls.current.push(thumbUrl);
          setThumbs((prev) => ({ ...prev, [fresh.id]: thumbUrl }));
        } else {
          URL.revokeObjectURL(thumbUrl);
        }
      }
      setSession(next);
    } catch (err) {
      if (thumbUrl) URL.revokeObjectURL(thumbUrl);
      say(err);
    } finally {
      setBusy(false);
    }
  }

  async function onFiles(files: FileList | null) {
    if (!files?.length || !session) return;
    // One at a time: each upload runs the detector, and the duplicate check
    // has to see the previous photo.
    for (const file of Array.from(files)) {
      await stage(() => addEnrolmentPhoto(session.id, file, file.name), URL.createObjectURL(file));
    }
    if (fileInput.current) fileInput.current.value = '';
  }

  async function captureFromCamera() {
    if (!session || !cameraId) return;
    await stage(() => captureEnrolmentPhoto(session.id, cameraId), null);
  }

  async function drop(photoId: string) {
    if (!session) return;
    setBusy(true);
    try {
      setSession(await removeEnrolmentPhoto(session.id, photoId));
      setThumbs((prev) => {
        const { [photoId]: gone, ...rest } = prev;
        if (gone) URL.revokeObjectURL(gone);
        return rest;
      });
    } catch (err) {
      say(err);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const person = await commitEnrolment(session.id, language);
      setSaved(person.name);
      setSession(null);
      setThumbs({});
      setName('');
      setGroup('');
      setDetail('');
    } catch (err) {
      // Say why, and keep the photos: the session is untouched.
      setError(saveFailedText(t, err));
    } finally {
      setBusy(false);
    }
  }

  async function discard() {
    if (session) {
      try {
        await cancelEnrolment(session.id);
      } catch {
        /* the session expires by itself; nothing was committed either way */
      }
    }
    setSession(null);
    setThumbs({});
    setError(null);
    setPreview(null);
  }

  async function discardAndLeave() {
    await discard();
    blocker.proceed?.();
  }

  const photoCount = session?.photos.length ?? 0;
  const required = session?.requiredCount ?? 5;
  const slotCount = Math.max(required, photoCount);
  const firstBad = session?.photos.findIndex((p) => !p.usable) ?? -1;
  const meta = enrolMeta(t, session);
  const noCameraAtAll = cameras.length === 0 || cameras.every((c) => c.offline);
  const typeLabel = (o: string) => (o === 'Visitor' ? t('v2.people.personVisitor') : t('v2.people.personStaff'));

  return (
    <div className="penrol">
      <p className="plead" style={{ marginTop: 0 }}>{t('v2.people.enrolLead')}</p>

      {blocker.state === 'blocked' && (
        <div className="penrol__leave" role="alert" ref={leaveBanner}>
          <span className="penrol__leave-text">
            {photoCount === 1 ? t('v2.people.leaveWarnOne') : t('v2.people.leaveWarn', { n: photoCount })}
          </span>
          <button type="button" className="pbtn pbtn--amber" onClick={() => void discardAndLeave()}>
            {t('v2.people.discardLeave')}
          </button>
          <button type="button" className="pbtn pbtn--link" onClick={() => blocker.reset?.()}>
            {t('v2.people.stay')}
          </button>
        </div>
      )}

      {error && <div className="penrol__error" role="alert">{error}</div>}

      {saved && !session && (
        <div className="pcard penrol__saved">
          <span className="penrol__pill">✓ {t('v2.people.saved')}</span>
          <div className="penrol__line">{t('v2.people.savedLead', { name: saved })}</div>
          <div className="penrol__btns" style={{ alignSelf: 'stretch' }}>
            <button
              type="button"
              className="pbtn"
              onClick={() => navigate(`/people?query=${encodeURIComponent(saved)}`)}
            >
              {t('v2.people.viewPeople')}
            </button>
            <button type="button" className="pbtn pbtn--plain" onClick={() => setSaved(null)}>
              {t('v2.people.enrolAnother')}
            </button>
          </div>
        </div>
      )}

      {!saved && !session && (
        <div className="pcard penrol__card">
          <div>
            <div className="penrol__title">{t('v2.people.whoEnrol')}</div>
            <div className="penrol__sub">{t('v2.people.photosNext')}</div>
          </div>
          <label className="pfield">
            {t('v2.people.fullName')}
            <input
              className="pinput"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('v2.people.namePh')}
              autoComplete="off"
            />
          </label>
          <div className="ptwo">
            <Field label={t('v2.people.colType')}>
              <Select
                value={type}
                onChange={(v) => setType(v as PersonType)}
                options={PHONE_ENROL_TYPES}
                label={typeLabel}
              />
            </Field>
            <Field label={t('v2.people.groupOpt')}>
              <Select
                value={group}
                onChange={setGroup}
                options={['', ...groupNames]}
                label={(g) => (g === '' ? t('v2.people.noGroup') : g)}
              />
            </Field>
          </div>
          <label className="pfield">
            {t('v2.people.detail')}
            <input
              className="pinput"
              value={detail}
              onChange={(e) => setDetail(e.target.value)}
              placeholder={t('v2.people.detailPh')}
              autoComplete="off"
            />
          </label>
          <button
            type="button"
            className="pbtn pbtn--start"
            aria-disabled={!name.trim() || busy}
            disabled={busy}
            onClick={() => void begin()}
          >
            {t(busy ? 'v2.people.starting' : 'v2.people.startEnrol')}
          </button>
        </div>
      )}

      {session && (
        <div className="penrol__cols">
          <div className="pcard penrol__card">
            <div className="penrol__who">
              {session.name}{meta && <span> · {meta}</span>}
            </div>

            {cameras.length > 0 && (
              <Field label={t('v2.people.camCapture')}>
                <Select
                  value={cameraId}
                  onChange={setCameraId}
                  options={cameras.map((c) => c.id)}
                  label={(id) => {
                    const c = cameras.find((x) => x.id === id);
                    return c ? `${c.name}${c.offline ? ` · ${t('v2.people.camDown')}` : ''}` : id;
                  }}
                />
              </Field>
            )}

            <div className={`penrol__pic${live && !camDown ? ' penrol__pic--live' : ''}`}>
              {live && !camDown && (
                // The real stream and our own nameless outline over it.
                // `detections={false}`: the engine's recognition boxes carry
                // names, and a page deciding who somebody IS must not show the
                // system's guess at who they are.
                <CameraFrame camera={live} size="lg" live detections={false} badge={null} />
              )}
              {live && (
                <span className="penrol__cam">
                  <span
                    className="penrol__dot"
                    style={{ background: camDown ? 'var(--det-red)' : 'var(--det-green)' }}
                  />
                  {live.name}
                </span>
              )}
              {(previewFresh ? preview?.faces ?? [] : []).map((face, i, all) => (
                <div
                  key={`box-${i}`}
                  className="penrol__face"
                  style={{
                    left: `${face.x * 100}%`,
                    top: `${face.y * 100}%`,
                    width: `${face.w * 100}%`,
                    height: `${face.h * 100}%`,
                  }}
                >
                  {all.length === 1 && <span>{t('v2.people.faceOk')}</span>}
                  {face.points.map((point, j) => (
                    <i
                      key={`pt-${i}-${j}`}
                      style={{
                        left: `${((point.x - face.x) / face.w) * 100}%`,
                        top: `${((point.y - face.y) / face.h) * 100}%`,
                      }}
                    />
                  ))}
                </div>
              ))}
              {(camDown || cameras.length === 0) && (
                <div className="penrol__down">
                  {noCameraAtAll ? t('v2.people.noCamera') : t('v2.people.camNoPic')}
                </div>
              )}
              <span className="penrol__status">{status}</span>
            </div>

            <div className="penrol__btns">
              <button
                type="button"
                className="pbtn"
                disabled={busy || !cameraId || !live || camDown || !previewFresh}
                onClick={() => void captureFromCamera()}
              >
                {t(busy ? 'v2.people.working' : 'v2.people.capture')}
              </button>
              <button
                type="button"
                className="pbtn pbtn--plain"
                disabled={busy}
                onClick={() => fileInput.current?.click()}
              >
                {t('v2.people.uploadPhotos')}
              </button>
              <input
                ref={fileInput}
                type="file"
                accept="image/jpeg,image/png"
                multiple
                hidden
                onChange={(e) => void onFiles(e.target.files)}
              />
            </div>
            {/* A disabled Capture has no hover to explain itself on a phone:
                the status line on the picture says why, in words. */}
            <div className="penrol__note">{t('v2.people.thumbsNote')}</div>
          </div>

          <div className="pcard penrol__card">
            <div className="penrol__count">
              {t('v2.people.usableOf', { n: session.usableCount, required: session.requiredCount })}
            </div>
            <div className="pslots">
              {Array.from({ length: slotCount }, (_, i) => {
                const photo = session.photos[i];
                return (
                  <div key={photo?.id ?? `empty-${i}`} className="pslot">
                    {!photo && <div className="pslot__box pslot__box--empty" />}
                    {photo?.usable && (
                      <div
                        className="pslot__box pslot__box--ok"
                        style={thumbs[photo.id] ? { backgroundImage: `url(${thumbs[photo.id]})` } : undefined}
                      >
                        <span aria-hidden="true" style={{ textShadow: '0 1px 3px rgba(0,0,0,.7)' }}>✓</span>
                      </div>
                    )}
                    {photo && !photo.usable && (
                      <div className="pslot__box pslot__box--bad">
                        {t('v2.people.unusable')}
                        <button
                          type="button"
                          className="pslot__remove"
                          disabled={busy}
                          onClick={() => void drop(photo.id)}
                        >
                          {t('v2.people.remove')}
                        </button>
                      </div>
                    )}
                    <span className="pslot__n">{t('v2.people.photoN', { n: i + 1 })}</span>
                  </div>
                );
              })}
            </div>
            {firstBad >= 0 && (
              <div className="penrol__problem">
                {t('v2.people.problemLine', {
                  n: firstBad + 1,
                  reason: enrolmentReasonLine(session.photos[firstBad], language),
                })}
              </div>
            )}
            {session.advice && photoCount > 0 && !session.ready && (
              <div className="penrol__note">{session.advice}</div>
            )}
            <button
              type="button"
              className="pbtn"
              disabled={!session.ready || busy}
              onClick={() => void save()}
            >
              {t(busy ? 'v2.people.saving' : 'v2.people.saveEnrol', { name: session.name.trim() || '…' })}
            </button>
            {/* The reason Save is off, as text (no tooltip on a phone). */}
            {!session.ready && (
              <div className="penrol__note">{t('v2.people.needsMore', { required: session.requiredCount })}</div>
            )}
            <div className="penrol__note">{t('enrol.photoNote')}</div>
          </div>
        </div>
      )}
    </div>
  );
}
