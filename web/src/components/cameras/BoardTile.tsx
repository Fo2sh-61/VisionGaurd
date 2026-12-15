/** One camera, as the design draws it: a 16:9 dark frame with the camera's own
 *  picture behind its labels.
 *
 *    top-left      the camera name
 *    top-right     a dot and Live / Stale · 6 seconds / Offline / Switched off
 *    middle        NO SIGNAL and "since ..." (the last picture, marked old,
 *                  shows behind it)
 *    bottom-left   the feature tag
 *    bottom-right  what the feature reads now (a plate, "12 people", "in zone")
 *
 *  `variant="grid"` is the Cameras page's tile; `"wall"` is the full-window
 *  wall's: bigger name, the reading as a figure or a plate chip, and a ring
 *  (amber: an unknown plate, a station away; red: somebody in a zone, a
 *  station absent) that is also named in words.
 *
 *  Only the feature's own overlay is ever drawn. A restricted-zones tile draws
 *  the zones and the entry animation; every other tile is the plain picture.
 *  Nothing here carries a name, and nothing raises the camera's analysis
 *  (`quiet`): looking at sixteen pictures must not make sixteen cameras work
 *  harder. */

import { useState } from 'react';
import type { KeyboardEvent } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { CameraFrame } from '../CameraFrame';
import type { PictureState } from '../CameraFrame';
import { liveStatus } from '@/services/liveWords';
import { ZoneScene } from '../ZoneScene';
import type { CameraWallEntry } from '@/services/wire';
import {
  STATUS_COLOUR, READ_COLOUR, ageText, cameraOf, featureLabelKey, pictureKind,
  readOf, ringText, tileFeature,
} from './board';
import type { BoardFilter } from './board';
import { overlayFor } from './CameraView';

export function BoardTile({
  entry,
  filter,
  variant = 'grid',
  columns = 3,
  onOpen,
}: {
  entry: CameraWallEntry;
  filter: BoardFilter;
  variant?: 'grid' | 'wall';
  /** The wall's grid size, which sets the type size. */
  columns?: number;
  onOpen: () => void;
}) {
  const { t, language } = useLanguage();
  const kind = pictureKind(entry);
  const [picture, setPicture] = useState<PictureState>('none');
  const camera = cameraOf(entry);
  const feature = tileFeature(entry, filter);
  // The feature's own boxes, nameless. The face overlay is an administrator's.
  const overlay = overlayFor(feature, useAccount().role === 'admin');
  const read = readOf(t, language, entry, feature);
  const wall = variant === 'wall';
  const ring = wall && kind === 'live' ? entry.ring ?? null : null;
  const ringWords = ring ? ringText(t, entry) : null;

  const statusText =
    kind === 'live' ? liveStatus(t)
      : kind === 'stale'
        ? t('v2.cameras.stale', { age: ageText(t, entry.ageSeconds ?? 0, language) })
        : kind === 'noSignal' ? t('v2.scene.offline')
          : t('v2.cameras.switchedOff');

  const since =
    kind === 'noSignal' || kind === 'off'
      ? kind === 'off'
        ? t('v2.cameras.switchedOffNote')
        : entry.ageSeconds !== null && entry.ageSeconds !== undefined
          ? t('v2.cameras.lastPicture', { age: ageText(t, entry.ageSeconds, language) })
          : t('v2.cameras.neverPicture')
      : '';

  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onOpen();
    }
  };

  const zones = feature === 'intrusion' && (kind === 'live' || kind === 'stale');
  const label = [
    entry.name, statusText, ringWords, read?.text,
  ].filter(Boolean).join(', ');

  return (
    <div
      className={[
        'cb-tile', `cb-tile--${variant}`, `cb-tile--${kind}`,
        ring ? `cb-tile--ring-${ring.level}` : '',
        wall && kind === 'noSignal' ? 'cb-tile--ring-down' : '',
        wall ? `cb-tile--n${columns}` : '',
      ].filter(Boolean).join(' ')}
      role="button"
      tabIndex={0}
      aria-label={label}
      onClick={onOpen}
      onKeyDown={onKey}
    >
      {kind !== 'off' && (
        <div className="cb-tile__pic" aria-hidden="true">
          {zones ? (
            <ZoneScene
              camera={camera}
              variant={wall ? 'wall' : 'tile'}
              panel={false}
              fill
              quiet
            />
          ) : (
            <CameraFrame
              camera={camera}
              fill
              chrome={false}
              notices={false}
              badge={null}
              feature={overlay ?? undefined}
              tileOverlay={overlay !== null}
              detections={overlay !== null}
              glow
              nameCards={overlay !== 'counting' && overlay !== 'rooms'}
              // A camera with no signal has the one last picture it was asked
              // for; nothing new is coming, so the tile stops asking.
              paused={kind === 'noSignal' && picture === 'shown'}
              onState={setPicture}
              quiet
            />
          )}
        </div>
      )}

      <div className="cb-tile__top">
        <span className="cb-tile__name">{entry.name}</span>
        <span className="cb-tile__status" style={{ color: STATUS_COLOUR[kind] }}>
          <i style={{ background: STATUS_COLOUR[kind] }} />
          {statusText}
        </span>
      </div>

      {(kind === 'noSignal' || kind === 'off') && (
        <div className="cb-tile__mid">
          {wall && <b>{kind === 'off' ? t('v2.cameras.switchedOff') : t('v2.scene.noSignal')}</b>}
          {since}
        </div>
      )}

      <div className="cb-tile__bot">
        {feature ? (
          <span className="cb-tile__feat">{t(featureLabelKey(feature))}</span>
        ) : <span />}

        {read && wall && read.plate && (
          <span className={`cb-plate${read.plate.amber ? ' cb-plate--amber' : ''}`}>
            <span className="cb-plate__top">مصر · EGYPT</span>
            <span className="cb-plate__no">{read.plate.text}</span>
          </span>
        )}
        {read && wall && !read.plate && (
          read.figure && read.unit ? (
            <span className="cb-tile__big" style={{ color: READ_COLOUR[read.tone] }}>
              {read.figure} <small>{read.unit}</small>
            </span>
          ) : (
            <span
              className="cb-tile__big cb-tile__big--word"
              style={{ color: READ_COLOUR[read.tone] }}
              title={read.detail}
            >
              {read.text}
            </span>
          )
        )}
        {read && wall && read.badge && (
          <span className="cb-tile__feat">{read.badge}</span>
        )}
        {read && !wall && (
          <span
            className="cb-tile__read"
            style={{ color: READ_COLOUR[read.tone] }}
            title={read.detail}
          >
            {read.plate ? <bdi dir="rtl">{read.text}</bdi> : read.text}
          </span>
        )}
      </div>
    </div>
  );
}
