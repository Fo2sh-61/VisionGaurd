import { useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { CameraFrame } from '@/components/CameraFrame';
import type { PictureState } from '@/components/CameraFrame';
import { liveBadge } from '@/services/liveWords';
import type { CameraWallEntry } from '@/services/wire';
import { READ_COLOUR, ageText, cameraOf } from './board';
import type { PictureKind, Read } from './board';
import type { CameraFeature } from '@/services/api';

/** The top of one camera's screen: the line under its name with the LIVE pill,
 *  then the picture at its true 16:9 across the width.
 *
 *    picture   NO SIGNAL over a down camera, the reading
 *              bottom-end, the round full-screen button bottom-start
 *
 *  LIVE is shown only while the picture is current; a late one says Stale and
 *  its age, a camera with no signal shows no pill. No "Camera feed" caption:
 *  in the design it stood in for missing video, and over a real picture it
 *  only covered it. In the page's
 *  full-screen state the line becomes a bar over the picture with the camera's
 *  name and an exit button. */
export function PictureStage({ entry, kind, sub, overlay, read, full, onFull, onExit }: {
  entry: CameraWallEntry;
  kind: PictureKind;
  sub: string;
  /** The feature's own boxes, or null (a name never draws for IT). */
  overlay: CameraFeature | null;
  read: Read | null;
  full: boolean;
  onFull: () => void;
  onExit: () => void;
}) {
  const { t, language } = useLanguage();
  const down = kind === 'noSignal' || kind === 'off';
  // A camera with no signal has the one last picture it was asked for; nothing
  // new is coming, so the picture stops asking (as the console's does).
  const [picture, setPicture] = useState<PictureState>('none');

  return (
    <div className="cx-top">
      <div className="cx-top__bar">
        {full && (
          <button type="button" className="cx-round" onClick={onExit}
            aria-label={t('v2.cameras.wallExitShort')} title={t('v2.cameras.viewExitFull')}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
            </svg>
          </button>
        )}
        <div className="cx-top__text">
          <div className="cx-top__name">{entry.name}</div>
          <div className="cx-top__sub">{sub}</div>
        </div>
        {kind === 'live' && (
          <span className="cx-live"><i aria-hidden="true" />{liveBadge(t)}</span>
        )}
        {kind === 'stale' && (
          <span className="cx-live cx-live--stale">
            {t('v2.cameras.stale', { age: ageText(t, entry.ageSeconds ?? 0, language) })}
          </span>
        )}
      </div>

      <div className="cx-pic">
        {kind !== 'off' && (
          <div className="cx-pic__frame">
            <CameraFrame
              key={entry.id}
              camera={cameraOf(entry)}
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
              nameCards={overlay !== 'counting'}
              zoom
            />
          </div>
        )}
        {down && (
          <div className="cx-pic__nosig">
            {kind === 'off' ? t('v2.cameras.switchedOffNote') : t('v2.scene.noSignal')}
          </div>
        )}
        {read && !down && (
          <span className="cx-pic__read" style={{ color: READ_COLOUR[read.tone] }} title={read.detail}>
            {read.plate ? <bdi dir="rtl">{read.text}</bdi> : read.text}
          </span>
        )}
        {!full && (
          <button type="button" className="cx-round cx-pic__full" onClick={onFull}
            aria-label={t('v2.cameras.viewFull')} title={t('v2.cameras.viewFull')}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
}
