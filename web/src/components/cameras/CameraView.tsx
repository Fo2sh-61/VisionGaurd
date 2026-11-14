/** One camera, full screen: the design's single-camera view.
 *
 *    header   name, "feature · reading" (or "since ... · feature"), the LIVE
 *             badge, previous / n of m / next, close
 *    picture  the camera's own picture; for a camera with no signal the last
 *             picture, dimmed and marked as the last frame received
 *    strip    the other cameras in the current selection (150 px tiles)
 *    footer   a note, the stream address (administrators only), Close, Record
 *
 *  Previous / Next walk the selection the operator came from (the filter and
 *  search, or the wall's page set), never the whole roster. Escape closes;
 *  left and right arrows step.
 *
 *  What it draws over the picture depends on the account. An administrator
 *  sees the face overlay on an attendance camera; an IT account never does,
 *  because those boxes carry names. Every other camera draws its own
 *  feature's overlay and nothing else. A camera with no feature to draw gets
 *  the plain picture, and the stream address never carries a password: the
 *  engine hides it before it is sent. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useAsync } from '@/app/useAsync';
import { getCameraSources } from '@/services/api';
import type { CameraFeature } from '@/services/api';
import type { CameraWallEntry, WallFeature } from '@/services/wire';
import { CameraFrame } from '../CameraFrame';
import type { PictureState } from '../CameraFrame';
import { ZoneScene } from '../ZoneScene';
import {
  READ_COLOUR, STATUS_COLOUR, ageText, cameraOf, featureLabelKey, pictureKind, readOf,
  tileFeature,
} from './board';
import type { BoardFilter } from './board';
import { RecordControl } from './RecordControl';

/** The overlay a feature draws in the single view, if the account may see it. */
export function overlayFor(feature: WallFeature | null, admin: boolean): CameraFeature | null {
  switch (feature) {
    case 'attendance': return admin ? 'attendance' : null;
    case 'counting': return 'counting';
    case 'vehicles': return 'vehicles';
    default: return null;
  }
}

/** Real full screen for the single view: the browser hides its own bars. Only
 *  a click may ask for it, so it is a button, not automatic. Pressed again it
 *  comes back out. */
function toggleFull(e: { currentTarget: HTMLElement }) {
  if (viewIsFull()) {
    void document.exitFullscreen().catch(() => {});
    return;
  }
  // The whole wall is already full screen: leave it alone - exiting it would
  // close the wall. (The button is hidden then; this is the backstop.)
  if (document.fullscreenElement) return;
  void e.currentTarget.closest('.cb-view')?.requestFullscreen?.().catch(() => {});
}

/** Is this single view itself the thing in full screen? */
function viewIsFull(): boolean {
  return document.fullscreenElement?.classList.contains('cb-view') ?? false;
}

/** Which full-screen state the button should show, kept in step with the
 *  browser - Esc and F11 change it without the button knowing. */
function useFullState(): 'none' | 'view' | 'other' {
  const read = () => (viewIsFull() ? 'view' : document.fullscreenElement ? 'other' : 'none');
  const [state, setState] = useState<'none' | 'view' | 'other'>(read);
  useEffect(() => {
    const onChange = () => setState(read());
    document.addEventListener('fullscreenchange', onChange);
    return () => document.removeEventListener('fullscreenchange', onChange);
  }, []);
  return state;
}

export function CameraView({
  entries,
  currentId,
  filter,
  onChange,
  onClose,
}: {
  /** The selection Previous / Next walk, in order. */
  entries: CameraWallEntry[];
  currentId: string;
  /** The filter it came from, for choosing the tile feature. */
  filter: BoardFilter;
  onChange: (id: string) => void;
  onClose: () => void;
}) {
  const { t, language } = useLanguage();
  const full = useFullState();
  const admin = useAccount().role === 'admin';
  const [recording, setRecording] = useState(false);
  const [picture, setPicture] = useState<PictureState>('none');
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const stripRef = useRef<HTMLDivElement | null>(null);

  const index = entries.findIndex((e) => e.id === currentId);
  const entry = index >= 0 ? entries[index] : null;
  const count = entries.length;

  const step = (d: number) => {
    if (count < 2 || index < 0) return;
    onChange(entries[(index + d + count) % count].id);
  };

  // Keys: Escape closes, the arrows step. The wall underneath also listens, so
  // this stops the event first.
  const latest = useRef({ step, onClose });
  latest.current = { step, onClose };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopImmediatePropagation();
        latest.current.onClose();
      } else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.stopImmediatePropagation();
        latest.current.step(e.key === 'ArrowRight' ? 1 : -1);
      }
    };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, []);

  useEffect(() => {
    closeRef.current?.focus();
  }, []);

  // The current tile of the strip stays in view as the arrows step.
  useEffect(() => {
    const el = stripRef.current?.querySelector<HTMLElement>('[data-current="true"]');
    el?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [currentId]);

  // The address is an administrator's: IT never sees a camera address.
  const sources = useAsync(
    () => (admin ? getCameraSources() : Promise.resolve([])),
    [admin],
    [],
  );
  const address = useMemo(
    () => (admin ? sources.data.find((s) => s.id === currentId)?.ip ?? null : null),
    [admin, sources.data, currentId],
  );

  if (!entry) {
    return (
      <div className="cb-view" role="dialog" aria-modal="true" aria-label={t('v2.cameras.notFound')}>
        <div className="cb-view__head">
          <div className="cb-view__title">{t('v2.cameras.notFound')}</div>
          <button type="button" className="cb-view__x" ref={closeRef} onClick={onClose}
            aria-label={t('v2.scene.close')}>✕</button>
        </div>
      </div>
    );
  }

  const kind = pictureKind(entry);
  const down = kind === 'noSignal' || kind === 'off';
  const feature = tileFeature(entry, filter);
  const read = readOf(t, language, entry, feature);
  const camera = cameraOf(entry);
  const overlay = overlayFor(feature, admin);
  const featureName = feature ? t(featureLabelKey(feature)) : t('v2.cameras.noAnalysis');

  const sinceText =
    kind === 'off' ? t('v2.cameras.switchedOff')
      : entry.ageSeconds !== null && entry.ageSeconds !== undefined
        ? t('v2.cameras.lastPicture', { age: ageText(t, entry.ageSeconds, language) })
        : t('v2.cameras.neverPicture');
  const sub = down
    ? `${sinceText} · ${featureName}`
    : read ? `${featureName} · ${read.text}` : featureName;

  const note = down
    ? (kind === 'off' ? t('v2.cameras.switchedOffNote') : t('v2.scene.lastFrame'))
    : recording
      ? t('v2.scene.recNote')
      : kind === 'stale'
        ? t('v2.cameras.stalePicture', { age: ageText(t, entry.ageSeconds ?? 0, language) })
        : feature === 'attendance'
          ? admin
            ? `${t('v2.scene.liveView')} ${t('v2.cameras.entranceNote')}`
            : `${t('v2.scene.liveView')} ${t('v2.cameras.itNoNames')}`
          : t('v2.scene.liveView');

  return (
    <div className="cb-view" role="dialog" aria-modal="true" aria-label={entry.name}>
      <div className="cb-view__head">
        <div className="cb-view__title">
          <div className="cb-view__name">{entry.name}</div>
          <div className="cb-view__sub">{sub}</div>
        </div>
        {kind === 'live' && (
          <span className="cb-view__live"><i />{t('v2.scene.liveBadge')}</span>
        )}
        {kind === 'stale' && (
          <span className="cb-view__live cb-view__live--stale">
            {t('v2.cameras.stale', { age: ageText(t, entry.ageSeconds ?? 0, language) })}
          </span>
        )}
        <div className="cb-pager" dir="ltr">
          <button type="button" onClick={() => step(-1)} title={t('v2.scene.prevCam')}
            aria-label={t('v2.scene.prevCam')} disabled={count < 2}>‹</button>
          <span>{t('v2.cameras.nOfM', { n: index + 1, m: count })}</span>
          <button type="button" onClick={() => step(1)} title={t('v2.scene.nextCam')}
            aria-label={t('v2.scene.nextCam')} disabled={count < 2}>›</button>
        </div>
        {full !== 'other' && (
          <button type="button" className="cb-view__x" onClick={toggleFull}
            title={t(full === 'view' ? 'v2.cameras.viewExitFull' : 'v2.cameras.viewFull')}
            aria-label={t(full === 'view' ? 'v2.cameras.viewExitFull' : 'v2.cameras.viewFull')}
            aria-pressed={full === 'view'}>
            <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d={full === 'view'
                ? 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5'
                : 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'} />
            </svg>
          </button>
        )}
        <button type="button" className="cb-view__x" ref={closeRef} onClick={onClose}
          title={t('v2.scene.close')} aria-label={t('v2.scene.close')}>✕</button>
      </div>

      <div className="cb-view__body">
        <div className="cb-view__frame">
          {kind !== 'off' && (
            <div className="cb-view__pic">
              {feature === 'intrusion' && !down ? (
                <ZoneScene camera={camera} variant="detail" fill />
              ) : (
                <CameraFrame
                  key={entry.id}
                  camera={camera}
                  size="lg"
                  fill
                  live={kind === 'live'}
                  paused={down && picture === 'shown'}
                  onState={setPicture}
                  chrome={false}
                  notices={false}
                  badge={null}
                  feature={overlay ?? undefined}
                  detections={overlay !== null && !down}
                  glow
                  nameCards
                />
              )}
            </div>
          )}
          <span className="cb-view__feed">{t('v2.cameras.feed')}</span>
          {down && (
            <div className="cb-view__nosig">
              {kind === 'off' ? t('v2.cameras.switchedOffNote') : t('v2.scene.lastFrame')}
            </div>
          )}
          {read && !down && (
            <span className="cb-view__read" style={{ color: READ_COLOUR[read.tone] }} title={read.detail}>
              {read.plate ? <bdi dir="rtl">{read.text}</bdi> : read.text}
            </span>
          )}
        </div>
      </div>

      <div className="cb-view__strip" ref={stripRef} aria-label={t('v2.cameras.strip')}>
        {entries.map((s) => {
          const k = pictureKind(s);
          const current = s.id === currentId;
          return (
            <button
              key={s.id}
              type="button"
              className={`cb-strip${current ? ' cb-strip--on' : ''}`}
              data-current={current}
              aria-current={current}
              onClick={() => onChange(s.id)}
            >
              <span className="cb-strip__name">{s.name}</span>
              <span className="cb-strip__st" style={{ color: STATUS_COLOUR[k] }}>
                <i style={{ background: STATUS_COLOUR[k] }} />
                {k === 'live' ? t('v2.scene.live')
                  : k === 'stale' ? t('v2.cameras.stale', { age: ageText(t, s.ageSeconds ?? 0, language) })
                    : k === 'noSignal' ? t('v2.scene.offline')
                      : t('v2.cameras.switchedOff')}
              </span>
            </button>
          );
        })}
      </div>

      <div className="cb-view__foot">
        <span className="cb-view__note">{note}</span>
        {address && (
          <span className="cb-view__addr" dir="ltr" title={t('v2.cameras.address')}>{address}</span>
        )}
        <button type="button" className="cb-view__close" onClick={onClose}>
          {t('v2.scene.close')}
        </button>
        <RecordControl cameraId={entry.id} noSignal={down} onRecording={setRecording} />
      </div>
    </div>
  );
}
