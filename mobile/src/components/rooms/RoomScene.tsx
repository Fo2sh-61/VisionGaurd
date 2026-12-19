/** A camera picture with one room's floor drawn on it (spec 038, slice 2).
 *
 *  What it draws: the floor as a dashed outline with a soft fill, coloured by
 *  the room's state (the engine's decision, never worked out here), and every
 *  body the rooms overlay sends as white corner brackets with a dot at the
 *  feet. In the large view each body says how big the engine measured it:
 *  child-sized, adult-sized or unsure.
 *
 *  It draws NO name, ever (AGENTS.md rules 1 and 3). The rooms overlay
 *  (`feature="rooms"`) is its own list: the engine sends it nameless, so no
 *  recognition box can reach this picture. Geometry is fractions of the
 *  picture, drawn as percentages (rule 6). */

import '@/styles/nursery/rooms.css';
import { useState } from 'react';
import { useT } from '@/app/LanguageContext';
import { liveBadge } from '@/services/liveWords';
import type { Camera, Room } from '@/types';
import { CameraFrame, type PictureState } from '@/components/CameraFrame';
import type { MessageKey } from '@/i18n';

export type RoomSceneVariant = 'card' | 'detail' | 'wall';

const SIZE_WORD: Record<string, MessageKey> = {
  child: 'v2.rooms.sizeChild',
  adult: 'v2.rooms.sizeAdult',
  unsure: 'v2.rooms.sizeUnsure',
};

export function RoomScene({ camera, room, variant, quiet }: {
  camera: Camera;
  room: Room;
  variant: RoomSceneVariant;
  /** Look without raising the camera's analysis rate (cards, wall tiles). */
  quiet?: boolean;
}) {
  const t = useT();
  const [picture, setPicture] = useState<PictureState>('none');
  const points = room.polygon.map((p) => `${p.x * 100},${p.y * 100}`).join(' ');
  const clip = `polygon(${room.polygon.map((p) => `${p.x * 100}% ${p.y * 100}%`).join(', ')})`;
  const full = variant !== 'card';

  return (
    <div className="zscene-wrap" style={{ position: 'absolute', inset: 0 }}>
      <CameraFrame
        camera={camera}
        fill
        chrome={false}
        notices={full}
        onState={setPicture}
        size={full ? 'lg' : 'sm'}
        feature="rooms"
        live={variant === 'detail'}
        tileOverlay={variant !== 'detail'}
        drawBoxes={false}
        badge={null}
        quiet={quiet}
        overlay={({ drawn, glideMs }) => (
          <div className={`zscene zscene--${variant === 'wall' ? 'wall' : variant}`}>
            <div className={`rm__floor rm__floor--${room.state}`}>
              <div className="rm__fill" style={{ clipPath: clip }} />
              <svg className="rm__edge" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                <polygon points={points} vectorEffect="non-scaling-stroke" />
              </svg>
            </div>
            {drawn.map((b) => (
              <div key={b.key} className={`zscene__who${b.leaving ? ' is-leaving' : ''}`}
                style={{ ['--move' as string]: `${glideMs}ms` }}>
                <div className="zscene__body"
                  style={{ left: `${b.x}%`, top: `${b.y}%`, width: `${b.w}%`, height: `${b.h}%` }}>
                  <i className="zscene__c zscene__c--tl" />
                  <i className="zscene__c zscene__c--tr" />
                  <i className="zscene__c zscene__c--bl" />
                  <i className="zscene__c zscene__c--br" />
                  {variant === 'detail' && b.sizeClass && (
                    <span className="rm__size">{t(SIZE_WORD[b.sizeClass])}</span>
                  )}
                </div>
                <span className="zscene__foot" style={{ left: `${b.x + b.w / 2}%`, top: `${b.y + b.h}%` }} />
              </div>
            ))}
          </div>
        )}
      />
      {variant === 'detail' && picture === 'shown' && !camera.offline && (
        <span className="zscene__live"><i />{liveBadge(t)}</span>
      )}
    </div>
  );
}
