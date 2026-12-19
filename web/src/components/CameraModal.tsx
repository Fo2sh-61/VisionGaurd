import { useCallback, useEffect, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import type { CameraFeature } from '@/services/api';
import { describeCount } from '@/services/format';
import type { Camera } from '@/types';
import { CameraFrame } from './CameraFrame';
import type { PictureState } from './CameraFrame';
import { liveBadge, liveStatus, liveViewNote } from '@/services/liveWords';
import { RecordButton } from './RecordButton';

export function CameraModal({
  camera,
  onClose,
  feature,
  colour,
  cameras,
  onSelect,
}: {
  camera: Camera;
  onClose: () => void;
  /** Which overlay the page that opened this was asking about. Counting
   *  wants bodies, not faces — an enlarged view that answered a different
   *  question from the page behind it would put names on a headcount. */
  feature?: CameraFeature;
  colour?: string;
  /** The cameras previous / next and the strip walk through (the current
   *  filter on the Cameras page). Left out: no pager and no strip. */
  cameras?: Camera[];
  onSelect?: (camera: Camera) => void;
}) {
  const { language } = useLanguage();
  const t = useT();
  const [count, setCount] = useState<number | null>(null);
  // Whether a picture has really drawn. LIVE and "live view" are said only
  // while it has: a failed stream under a LIVE chip is a false claim.
  const [picture, setPicture] = useState<PictureState>('none');
  const onState = useCallback((next: PictureState) => setPicture(next), []);
  const shown = picture === 'shown';

  // The frame already polls detections ~10x a second; it hands the headcount
  // back from the same response rather than the modal running its own timer
  // against a second endpoint. One inference pass, one poll, one number — so
  // the count can never disagree with the boxes drawn beside it.
  const onCount = useCallback((next: number | null) => setCount(next), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const list = cameras && cameras.some((c) => c.id === camera.id) ? cameras : null;
  const index = list ? list.findIndex((c) => c.id === camera.id) : 0;
  const step = (d: number) => () => {
    if (!list || !onSelect) return;
    onSelect(list[(index + d + list.length) % list.length]);
  };

  const sub = camera.offline
    ? camera.status
    : describeCount(count, camera.status, language);
  const note = camera.offline
    ? shown
      ? t('v2.scene.lastFrame')
      : (camera.offlineReason ?? t('v2.scene.noFrameYet'))
    : shown
      ? liveViewNote(t)
      : picture === 'failed' || !camera.snapshotUrl
        ? t('v2.scene.noPictureNote')
        : t('v2.scene.picturePending');

  return (
    <div className="vgf" role="dialog" aria-modal="true" aria-label={camera.name}>
      <div className="vgf__head">
        <div className="vgf__who">
          <div className="vgf__name">{camera.name}</div>
          <div className="vgf__sub">{sub}</div>
        </div>
        {!camera.offline && shown && (
          <span className="vgf__live">
            <i />
            {liveBadge(t)}
          </span>
        )}
        {list && onSelect && list.length > 1 && (
          <div className="vgf__pager" dir="ltr">
            <button type="button" title={t('v2.scene.prevCam')} aria-label={t('v2.scene.prevCam')} onClick={step(-1)}>
              ‹
            </button>
            <span className="vgf__pos">
              {index + 1} / {list.length}
            </span>
            <button type="button" title={t('v2.scene.nextCam')} aria-label={t('v2.scene.nextCam')} onClick={step(1)}>
              ›
            </button>
          </div>
        )}
        <button type="button" className="vgf__x" title={t('v2.scene.close')} aria-label={t('v2.scene.close')} onClick={onClose}>
          ✕
        </button>
      </div>

      <div className="vgf__body">
        <div className="vgf__pic">
          <CameraFrame
            camera={camera}
            size="lg"
            live
            zoom
            badge={null}
            onCount={onCount}
            onState={onState}
            feature={feature}
            colour={colour}
          />
        </div>
      </div>

      {list && onSelect && list.length > 1 && (
        <div className="vgf__strip">
          {list.map((c) => (
            <button
              key={c.id}
              type="button"
              className={`vgf__s${c.id === camera.id ? ' is-on' : ''}`}
              onClick={() => onSelect(c)}
            >
              <span>{c.name}</span>
              <span style={{ color: c.offline ? '#e5564a' : '#3ec776' }}>
                <i style={{ background: c.offline ? '#e5564a' : '#3ec776' }} />
                {c.offline ? t('v2.scene.offline') : liveStatus(t)}
              </span>
            </button>
          ))}
        </div>
      )}

      <div className="vgf__foot">
        <span className="vgf__note">{note}</span>
        {camera.streamUrl && <span className="vgf__addr">{camera.streamUrl}</span>}
        <button type="button" className="vgf__close" onClick={onClose}>
          {t('v2.scene.close')}
        </button>
        <div className="vgf__rec">
          <RecordButton cameraId={camera.id} disabled={camera.offline} note={t('v2.scene.recNote')} />
        </div>
      </div>
    </div>
  );
}
