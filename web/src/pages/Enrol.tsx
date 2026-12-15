/** Enrolment Studio — putting a face in the gallery from the browser.
 *
 *  You cannot enrol 400 people from a command line, so this replaces
 *  `engine/tools/enroll.py` for everything except developer use.
 *
 *  Two rules the page exists to enforce, both of which come from how
 *  recognition actually fails:
 *
 *  1. **Five varied photos minimum.** One photo is one angle under one light.
 *     Recognition then fails the moment someone turns their head — and it does
 *     not fail cleanly, it produces an unreliable match, which on a register
 *     looks exactly like a working system. Save stays disabled until the engine
 *     says the set is good enough.
 *
 *  2. **Nothing is saved until Save.** Photos are staged on the engine and only
 *     written to the gallery on commit, so an abandoned enrolment leaves no
 *     half-enrolled person behind.
 *
 *  The thumbnails live here in the browser and are never uploaded for storage.
 *  The engine embeds each photo, returns an assessment, and drops the pixels —
 *  the gallery holds 128-number vectors and no images.
 *
 *  Three steps, as in the design: the details, the photos, then Saved. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useBlocker, useNavigate } from 'react-router-dom';
import { CameraFrame } from '@/components/CameraFrame';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { PhoneFields } from '@/components/people/ProfilePanel';
import { Empty } from '@/components/ui';
import {
  addEnrolmentPhoto,
  cancelEnrolment,
  captureEnrolmentPhoto,
  commitEnrolment,
  getCameras,
  getEnrolmentPreview,
  getGroups,
  getPeople,
  getRooms,
  removeEnrolmentPhoto,
  startEnrolment,
} from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { ApiError } from '@/services/http';
import type * as W from '@/services/wire';
import type { Relation } from '@/services/wire';
import { enrolmentReasonLine } from '@/services/format';
import type { Camera, DirectoryPerson, PersonType } from '@/types';
import {
  ENROL_TYPES, PREVIEW_REFRESH_MS, enrolMeta, groupChoices, previewIsFresh, previewStatus, saveFailedText,
} from '@/app/enrolGuide';
import { typeLabel } from '@/app/peopleView';
import { RELATIONS, relationLabel } from '@/app/pickupView';

/** Thumbnails the browser holds for display, keyed by the engine's photo id.
 *  Deliberately not part of the session state on the server. */
type Thumbs = Record<string, string>;

export function Enrol() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();

  // -- the form, before a session exists --------------------------------
  const [name, setName] = useState('');
  const [type, setType] = useState<PersonType>('Staff');
  const [group, setGroup] = useState('');
  const [detail, setDetail] = useState('');
  const [groupNames, setGroupNames] = useState<string[]>([]);
  // A child's and an authorised adult's own fields (spec 038, slice 3).
  const [family, setFamily] = useState('');
  const [roomId, setRoomId] = useState('');
  const [relation, setRelation] = useState<Relation | ''>('');
  const [phones, setPhones] = useState<string[]>([]);
  /** The children an adult may collect, ticked, each with an optional last day. */
  const [picks, setPicks] = useState<Record<string, string | null>>({});
  const [rooms, setRooms] = useState<W.Room[]>([]);
  const [roomsFailed, setRoomsFailed] = useState(false);
  const [kids, setKids] = useState<DirectoryPerson[]>([]);
  const [kidsFailed, setKidsFailed] = useState(false);
  const [savedType, setSavedType] = useState<PersonType>('Staff');

  // -- the session, once it does ----------------------------------------
  const [session, setSession] = useState<W.EnrolmentSession | null>(null);
  const [thumbs, setThumbs] = useState<Thumbs>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  // -- capturing from a live camera --------------------------------------
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraId, setCameraId] = useState<string>('');
  const [preview, setPreview] = useState<W.EnrolmentPreview | null>(null);

  // Re-judges how old the preview is once a second, so a stalled poll turns
  // into "no picture" by itself rather than freezing on the last outline.
  const [now, setNow] = useState(() => Date.now());

  const fileInput = useRef<HTMLInputElement>(null);
  // Object URLs have to be revoked or the tab leaks a blob per photo.
  const objectUrls = useRef<string[]>([]);
  const latestSession = useRef<W.EnrolmentSession | null>(null);
  useEffect(() => {
    latestSession.current = session;
  }, [session]);

  useEffect(() => {
    void getCameras(language)
      .then((list) => {
        setCameras(list);
        // The first camera that is sending a picture; an offline one cannot capture.
        const firstOnline = list.find((c) => !c.offline);
        if (firstOnline) setCameraId((current) => current || firstOnline.id);
      })
      .catch(() => setCameras([]));
  }, []);

  // The groups that exist, to file someone in. A list that cannot load leaves
  // "No group" as the only choice, which is true.
  useEffect(() => {
    void getGroups(language)
      .then((list) => setGroupNames(groupChoices(list)))
      .catch(() => setGroupNames([]));
  }, [language]);

  // Rooms to put a child in, and children to link an adult to. A list that
  // cannot load says so; it is never shown as "none".
  useEffect(() => {
    void getRooms()
      .then((list) => { setRooms(list); setRoomsFailed(false); })
      .catch(() => { setRooms([]); setRoomsFailed(true); });
    void getPeople(language)
      .then((list) => { setKids(list.filter((p) => p.type === 'Child')); setKidsFailed(false); })
      .catch(() => { setKids([]); setKidsFailed(true); });
  }, [language]);

  useEffect(
    () => () => {
      objectUrls.current.forEach((url) => URL.revokeObjectURL(url));
    },
    [],
  );

  const live = useMemo(
    () => cameras.find((c) => c.id === cameraId) ?? null,
    [cameras, cameraId],
  );

  const hasPhotos = (session?.photos.length ?? 0) > 0;

  // Leaving with photos taken asks first, whichever way the person goes: the
  // Back link, the sidebar, the browser's back button. A data router
  // (main.tsx) is what makes this possible.
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hasPhotos && currentLocation.pathname !== nextLocation.pathname,
  );

  // Closing the tab or the window cannot be intercepted with our own dialog;
  // the browser's is the best there is, and the engine drops the unsaved
  // session by itself when it expires.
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

  // Keyed on the id, not the session object: the engine returns a fresh
  // session after every staged photo, and depending on the object would tear
  // the poll down and build it again each time somebody pressed Capture.
  const sessionId = session?.id ?? null;

  useEffect(() => {
    if (!sessionId || !cameraId) {
      setPreview(null);
      return;
    }

    let cancelled = false;
    const poll = () => {
      void getEnrolmentPreview(cameraId)
        .then((result) => {
          if (!cancelled) setPreview(result);
        })
        .catch(() => {
          // A dropped poll is not worth a message on screen; the next one
          // lands in 300ms and the outline stays where it was meanwhile.
        });
    };

    poll();
    const timer = setInterval(poll, PREVIEW_REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [sessionId, cameraId]);

  const previewFresh = previewIsFresh(preview, now);

  const status = previewStatus(t, !!session, !!live && !live.offline, preview, previewFresh);

  const say = useCallback((err: unknown) => {
    setError(
      err instanceof ApiError
        ? err.message
        : err instanceof Error
          ? err.message
          : t('enrol.somethingWentWrong'),
    );
  }, []);

  async function begin() {
    if (!name.trim()) {
      toast.show(t('v2.people.needName'), 'warn');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const profile: W.EnrolProfile | undefined = type === 'Child'
        ? { family: family.trim() || null, roomId: roomId || null }
        : type === 'Adult'
          ? {
            family: family.trim() || null,
            relation: relation || null,
            phones: phones.map((p) => p.trim()).filter(Boolean),
            children: Object.entries(picks).map(([childId, validUntil]) => ({
              childId, validUntil: validUntil || null,
            })),
          }
          : undefined;
      setSession(await startEnrolment({
        name: name.trim(),
        type,
        group: type === 'Staff' ? group : '',
        detail: type === 'Staff' ? detail : '',
        profile,
      }));
    } catch (err) {
      say(err);
    } finally {
      setBusy(false);
    }
  }

  /** Stage a photo and remember its thumbnail against whichever id came back.
   *
   *  The engine returns the whole session, so the new photo is the one at the
   *  end that we have no thumbnail for yet. */
  async function stage(
    call: () => Promise<W.EnrolmentSession>,
    thumbUrl: string | null,
  ) {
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
    // One at a time: each upload runs the detector and embedder, and the
    // similarity check has to see the previous photo to reject a duplicate.
    for (const file of Array.from(files)) {
      await stage(
        () => addEnrolmentPhoto(session.id, file, file.name),
        URL.createObjectURL(file),
      );
    }
    if (fileInput.current) fileInput.current.value = '';
  }

  async function captureFromCamera() {
    if (!session || !cameraId) return;
    // The engine reads its own current frame, so there is no browser-side
    // image to thumbnail.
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
      setSavedType(type);
      setSession(null);
      setThumbs({});
      setName('');
      setGroup('');
      setDetail('');
      setFamily('');
      setRoomId('');
      setRelation('');
      setPhones([]);
      setPicks({});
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

  /** Back to People, from any step.
   *
   *  With photos staged the blocker asks once (Discard and leave / Stay). With
   *  a session but no photos there is nothing to lose: the session is
   *  cancelled and it simply navigates. */
  async function leave() {
    if (session && !hasPhotos) await discard();
    navigate('/people');
  }

  async function discardAndLeave() {
    await discard();
    blocker.proceed?.();
  }

  const photoCount = session?.photos.length ?? 0;
  const required = session?.requiredCount ?? 5;
  const slotCount = Math.max(required, photoCount);
  const firstBad = session?.photos.findIndex((p) => !p.usable) ?? -1;
  const camDown = !!live?.offline;
  const meta = enrolMeta(t, session);

  return (
    <div className="v2p">
      {/* Visible at every step, including before a session exists. The page
          had no way out at all, which on a flow this long is a trap. */}
      <button type="button" className="v2p__back" onClick={() => void leave()}>
        {t('v2.people.backPeople')}
      </button>

      <PageHead title={t('v2.people.enrolFace')} lead={t('v2.people.enrolLead')} />

      {blocker.state === 'blocked' && (
        <div className="v2p-leaving" role="alert">
          <span className="v2p-leaving__text">
            {photoCount === 1
              ? t('v2.people.leaveWarnOne')
              : t('v2.people.leaveWarn', { n: photoCount })}
          </span>
          <button type="button" className="v2p-leaving__go" onClick={() => void discardAndLeave()}>
            {t('v2.people.discardLeave')}
          </button>
          <button type="button" className="v2p-link" onClick={() => blocker.reset?.()}>
            {t('v2.people.stay')}
          </button>
        </div>
      )}

      {error && <div className="v2p-error" role="alert">{error}</div>}

      {saved && !session && (
        <div className="v2p-card v2p-card--saved">
          <span className="v2p-savedpill">✓ {t('v2.people.saved')}</span>
          <div className="v2p-savedline">{t('v2.people.savedLead', { name: saved })}</div>
          {(savedType === 'Adult' || savedType === 'Child') && (
            <div className="v2p-hint">
              {t(savedType === 'Adult' ? 'v2.people.savedAdult' : 'v2.people.savedChild')}
            </div>
          )}
          <div className="v2p-savedbtns">
            <button type="button" className="v2p-btn v2p-btn--sm" onClick={() => navigate(`/people?query=${encodeURIComponent(saved)}`)}>
              {t('v2.people.viewPeople')}
            </button>
            <button type="button" className="v2p-btn v2p-btn--plain v2p-btn--sm" onClick={() => setSaved(null)}>
              {t('v2.people.enrolAnother')}
            </button>
          </div>
        </div>
      )}

      {!saved && !session && (
        <div className="v2p-card v2p-card--form">
          <div>
            <div className="v2p-card__title">{t('v2.people.whoEnrol')}</div>
            <div className="v2p-card__sub">{t('v2.people.photosNext')}</div>
          </div>
          <label className="v2p-field">
            {t('v2.people.fullName')}
            <input
              className="v2p-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('v2.people.namePh')}
              autoFocus
            />
          </label>
          <div className="v2p-field">
            {t('v2.people.colType')}
            <div className="v2p-kinds">
              <Segmented<PersonType>
                label={t('v2.people.colType')}
                value={type}
                onChange={setType}
                options={ENROL_TYPES.map((o) => ({ value: o, label: typeLabel(t, o) }))}
              />
            </div>
          </div>

          {type === 'Staff' && (
            <>
              <label className="v2p-field">
                {t('v2.people.groupOpt')}
                <select
                  className="v2p-input"
                  value={group}
                  onChange={(e) => setGroup(e.target.value)}
                >
                  <option value="">{t('v2.people.noGroup')}</option>
                  {groupNames.map((g) => <option key={g} value={g}>{g}</option>)}
                </select>
              </label>
              <label className="v2p-field">
                {t('v2.people.detail')}
                <input
                  className="v2p-input"
                  value={detail}
                  onChange={(e) => setDetail(e.target.value)}
                  placeholder={t('v2.people.detailPh')}
                />
              </label>
            </>
          )}

          {type === 'Child' && (
            <>
              <div className="v2p-two">
                <label className="v2p-field">
                  {t('v2.people.roomLabel')}
                  {rooms.length === 0 ? (
                    <span className="v2p-hint">
                      {t(roomsFailed ? 'v2.people.roomsFailed' : 'v2.people.noRooms')}
                    </span>
                  ) : (
                    <select className="v2p-input" value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                      <option value="">{t('v2.people.roomPick')}</option>
                      {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </select>
                  )}
                </label>
                <label className="v2p-field">
                  {t('v2.people.familyName')}
                  <input
                    className="v2p-input"
                    value={family}
                    onChange={(e) => setFamily(e.target.value)}
                    placeholder={t('v2.people.familyPh')}
                  />
                </label>
              </div>
              <div className="v2p-hint">{t('v2.people.childNote')}</div>
            </>
          )}

          {type === 'Adult' && (
            <>
              <div className="v2p-two">
                <label className="v2p-field">
                  {t('v2.people.relationLabel')}
                  <select
                    className="v2p-input"
                    value={relation}
                    onChange={(e) => setRelation(e.target.value as Relation | '')}
                  >
                    <option value="">{t('v2.people.relationPick')}</option>
                    {RELATIONS.map((r) => <option key={r} value={r}>{relationLabel(t, r)}</option>)}
                  </select>
                </label>
                <label className="v2p-field">
                  {t('v2.people.familyName')}
                  <input
                    className="v2p-input"
                    value={family}
                    onChange={(e) => setFamily(e.target.value)}
                    placeholder={t('v2.people.familyPh')}
                  />
                </label>
              </div>
              <PhoneFields phones={phones} onChange={setPhones} />
              <div className="v2p-field">
                {t('v2.people.childrenPick')}
                <span className="v2p-hint">{t('v2.people.childrenPickSub')}</span>
                {kidsFailed && <span className="v2p-hint">{t('v2.people.childrenFailed')}</span>}
                {!kidsFailed && kids.length === 0 && (
                  <span className="v2p-hint">{t('v2.people.noChildrenYet')}</span>
                )}
                {kids.length > 0 && (
                  <div className="v2p-kids">
                    {kids.map((k) => {
                      const on = k.id in picks;
                      return (
                        <div key={k.id} className="v2p-kid">
                          <input
                            type="checkbox"
                            id={`kid-${k.id}`}
                            checked={on}
                            onChange={(e) => setPicks((prev) => {
                              const { [k.id]: _gone, ...rest } = prev;
                              return e.target.checked ? { ...rest, [k.id]: null } : rest;
                            })}
                          />
                          <label htmlFor={`kid-${k.id}`} style={{ flex: 1 }}>{k.name}</label>
                          {on && (
                            <input
                              type="date"
                              className="v2p-input v2p-input--sm"
                              aria-label={t('v2.people.untilOpt')}
                              title={t('v2.people.untilOpt')}
                              value={picks[k.id] ?? ''}
                              onChange={(e) => setPicks((prev) => ({ ...prev, [k.id]: e.target.value || null }))}
                            />
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          )}
          <button
            type="button"
            className="v2p-btn"
            style={{ alignSelf: 'flex-start' }}
            aria-disabled={!name.trim() || busy}
            disabled={busy}
            onClick={() => void begin()}
          >
            {t(busy ? 'v2.people.starting' : 'v2.people.startEnrol')}
          </button>
        </div>
      )}

      {session && (
        <div className="v2p-capture">
          <div className="v2p-card v2p-card--cap">
            <div className="v2p-cap__who">
              {session.name} <span>· {meta}</span>
            </div>

            {cameras.length > 0 && (
              <label className="v2p-field">
                {t('v2.people.camCapture')}
                <select
                  className="v2p-input v2p-input--cam"
                  value={cameraId}
                  onChange={(e) => setCameraId(e.target.value)}
                >
                  {/* Offline cameras stay in the list and explain themselves
                      when chosen; they cannot capture. */}
                  {cameras.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}{c.offline ? ` · ${t('v2.people.camDown')}` : ''}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <div className="v2p-preview">
              {live && !camDown && (
                <div className="v2p-preview__pic">
                  {/* The real stream, and our own outline over it.
                      `detections={false}` because the engine's recognition
                      boxes carry names, and the page deciding who somebody IS
                      must not show the system's guess at who they are. */}
                  <CameraFrame camera={live} size="lg" live detections={false} fill chrome={false} notices={false} />
                </div>
              )}
              <span className="v2p-preview__cam">
                {live && (
                  <>
                    <span
                      className="v2p-preview__dot"
                      style={{ background: camDown ? 'var(--det-red)' : 'var(--det-green)' }}
                    />
                    {live.name}
                  </>
                )}
              </span>
              {(previewFresh ? preview?.faces ?? [] : []).map((face, i, all) => (
                <div
                  key={`box-${i}`}
                  className="v2p-face"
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
                <Empty className="v2p-preview__down">
                  {cameras.length === 0 || cameras.every((c) => c.offline)
                    ? t('v2.people.noCamera')
                    : t('v2.people.camNoPic')}
                </Empty>
              )}
              <span className="v2p-preview__status">{status}</span>
            </div>

            <div className="v2p-btns">
              <button
                type="button"
                className="v2p-btn"
                disabled={busy || !cameraId || !live || camDown || !previewFresh}
                onClick={() => void captureFromCamera()}
              >
                {t(busy ? 'v2.people.working' : 'v2.people.capture')}
              </button>
              <button
                type="button"
                className="v2p-btn v2p-btn--plain"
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
            <div className="v2p-note">{t('v2.people.thumbsNote')}</div>
          </div>

          <div className="v2p-card v2p-card--cap">
            <div className="v2p-card__count">
              {t('v2.people.usableOf', { n: session.usableCount, required: session.requiredCount })}
            </div>
            <div className="v2p-slots">
              {Array.from({ length: slotCount }, (_, i) => {
                const photo = session.photos[i];
                return (
                  <div key={photo?.id ?? `empty-${i}`} className="v2p-slot">
                    {!photo && <div className="v2p-slot__box v2p-slot__box--empty" />}
                    {photo?.usable && (
                      <div
                        className="v2p-slot__box v2p-slot__box--ok"
                        style={thumbs[photo.id] ? { backgroundImage: `url(${thumbs[photo.id]})` } : undefined}
                      >
                        <span aria-hidden="true" style={{ textShadow: '0 1px 3px rgba(0,0,0,.7)' }}>✓</span>
                      </div>
                    )}
                    {photo && !photo.usable && (
                      <div className="v2p-slot__box v2p-slot__box--bad">
                        {t('v2.people.unusable')}
                        <button type="button" disabled={busy} onClick={() => void drop(photo.id)}>
                          {t('v2.people.remove')}
                        </button>
                      </div>
                    )}
                    <span className="v2p-slot__n">{t('v2.people.photoN', { n: i + 1 })}</span>
                  </div>
                );
              })}
            </div>
            {/* The reason is worded here from the engine's code, so it reads
                in the page's language and carries its number. */}
            {firstBad >= 0 && (
              <div className="v2p-problem">
                {t('v2.people.problemLine', {
                  n: firstBad + 1,
                  reason: enrolmentReasonLine(session.photos[firstBad], language),
                })}
              </div>
            )}
            {session.advice && photoCount > 0 && !session.ready && (
              <div className="v2p-note">{session.advice}</div>
            )}
            <button
              type="button"
              className="v2p-btn"
              disabled={!session.ready || busy}
              onClick={() => void save()}
              title={session.ready ? undefined : t('v2.people.needsMore', { required: session.requiredCount })}
            >
              {t(busy ? 'v2.people.saving' : 'v2.people.saveEnrol', { name: session.name.trim() || '…' })}
            </button>
            <div className="v2p-note">{t('enrol.photoNote')}</div>
          </div>
        </div>
      )}
    </div>
  );
}
