/** The design's camera tile: a 16:9 dark frame with the camera's own picture
 *  behind its labels.
 *
 *    top-left      the camera name
 *    top-right     a dot and Live / Offline / Connecting / No picture
 *    middle        NO SIGNAL and "since ..." for an offline camera
 *    bottom-left   the feature tag (Car plates, Attendance ...)
 *    bottom-right  the current reading (a plate, "12 people", "in zone")
 *
 *  Props:
 *    camera    the camera to show
 *    reading   what it reads right now, already worded: a string, or
 *              { text, tone, unit } where tone is 'normal' | 'warn' | 'hot'.
 *              The page that owns the number says it; this draws it.
 *    feature   the feature tag, already translated. Left out: no tag.
 *    onOpen    makes the whole tile a button (the full-screen view)
 *    size      'sm' (default) for a grid, 'lg' for the camera wall
 *    ring      an outline colour for the wall: 'amber' (an unknown plate, a
 *              station away) or 'red' (somebody in a zone, a station absent)
 *    overlay   which feature's boxes to draw over the picture, with the glow
 *              look: brackets, outline and a banner on every person. A name
 *              appears only on a recognised face, and the engine sends face
 *              boxes to administrators alone. Left out: none.
 *    zones     draw the restricted zones and the entry animation over the
 *              picture. Default: when the camera carries a zone.
 *
 *  The Live dot is true only while a picture has really drawn. A camera the
 *  engine calls online whose picture is not arriving says "No picture", and
 *  one that has not delivered its first picture says "Connecting...". */

import { useState } from 'react';
import type { KeyboardEvent } from 'react';
import { useT } from '@/app/LanguageContext';
import { CameraFrame } from '../CameraFrame';
import type { PictureState } from '../CameraFrame';
import { liveStatus } from '@/services/liveWords';
import { ZoneScene } from '../ZoneScene';
import type { CameraFeature } from '@/services/api';
import type { Camera } from '@/types';

export type TileTone = 'normal' | 'warn' | 'hot';

export interface TileReading {
  text: string;
  tone?: TileTone;
  /** A small word after the number: "people", "arrivals". */
  unit?: string;
  /** Draw the text as an Egyptian-style plate chip (the wall's gate tiles).
   *  tone 'warn' gives it the amber border an unknown plate has. */
  plate?: boolean;
}

export function CameraTile({
  camera,
  reading,
  feature,
  onOpen,
  size = 'sm',
  ring,
  zones,
  overlay,
}: {
  camera: Camera;
  reading?: TileReading | string;
  feature?: string;
  onOpen?: () => void;
  size?: 'sm' | 'lg';
  ring?: 'amber' | 'red';
  zones?: boolean;
  overlay?: CameraFeature;
}) {
  const t = useT();
  const [picture, setPicture] = useState<PictureState>('none');

  const offline = !!camera.offline;
  const read: TileReading | undefined =
    typeof reading === 'string' ? { text: reading } : reading;
  const scene = zones ?? !!camera.zone;

  const status = camera.switchedOff
    ? { label: t('v2.cameras.switchedOff'), colour: '#9aa59f' }
    : offline
    ? { label: t('v2.scene.offline'), colour: 'var(--det-red)' }
    : picture === 'shown'
      ? { label: liveStatus(t), colour: 'var(--det-green)' }
      : picture === 'none' && camera.snapshotUrl
        ? { label: t('v2.scene.connecting'), colour: '#9aa59f' }
        : { label: t('v2.scene.noPicture'), colour: 'var(--det-amber)' };

  // A switched-off camera already says so in the corner; repeating the same
  // words in the middle would say it twice.
  const since = offline && !camera.switchedOff
    ? camera.time
      ? t('v2.scene.since', { time: camera.time })
      : (camera.offlineReason ?? '')
    : '';

  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onOpen?.();
    }
  };

  return (
    <div
      className={`vgt vgt--${size}${ring ? ` vgt--${ring}` : ''}${onOpen ? ' is-open' : ''}`}
      onClick={onOpen}
      onKeyDown={onOpen ? onKey : undefined}
      role={onOpen ? 'button' : undefined}
      tabIndex={onOpen ? 0 : undefined}
      aria-label={onOpen ? camera.name : undefined}
    >
      <div className="vgt__pic" aria-hidden="true">
        {scene ? (
          <ZoneScene camera={camera} variant={size === 'lg' ? 'wall' : 'tile'} panel={false} fill onState={setPicture} />
        ) : (
          <CameraFrame
            camera={camera}
            fill
            chrome={false}
            notices={false}
            badge={null}
            onState={setPicture}
            feature={overlay}
            tileOverlay={!!overlay}
            detections={!!overlay}
            quiet
            glow
            nameCards={overlay !== 'counting'}
          />
        )}
      </div>

      <div className="vgt__top">
        <span className="vgt__name">{camera.name}</span>
        <span className="vgt__status" style={{ color: status.colour }}>
          <i style={{ background: status.colour }} />
          {status.label}
        </span>
      </div>

      {offline && (
        <div className="vgt__mid">
          {size === 'lg' && <b>{t('v2.scene.noSignal')}</b>}
          {since}
        </div>
      )}

      {!offline && (feature || read) && (
        <div className="vgt__bot">
          {feature && <span className="vgt__feat">{feature}</span>}
          {read && (
            read.plate ? (
              <span className={`vgt__plate vgt__plate--${read.tone ?? 'normal'}`}>
                <span className="vgt__plate-top">مصر · EGYPT</span>
                <span className="vgt__plate-no">{read.text}</span>
              </span>
            ) : (
              <span className={`vgt__read vgt__read--${read.tone ?? 'normal'}`}>
                {read.text}
                {read.unit && <small>{read.unit}</small>}
              </span>
            )
          )}
        </div>
      )}
    </div>
  );
}
