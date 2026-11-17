import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { CameraFrame } from '@/components/CameraFrame';
import type { CameraWallEntry } from '@/services/wire';
import {
  READ_COLOUR, STATUS_COLOUR, cameraOf, featureLabelKey, pictureKind, readOf, ringText, tileFeature,
} from './board';
import type { BoardFilter } from './board';
import { overlayFor, sinceText, statusText } from './viewWords';

/** One camera as a 16:9 tile, for the Cameras list (`grid`) and the wall
 *  (`wall`), the console's BoardTile folded for a phone.
 *
 *    top      name; status dot and word (the wall keeps the dot only)
 *    middle   a camera with no signal says so, with since when
 *    bottom   the feature tag and what it reads now (the wall: the figure,
 *             or a plate chip, and the ring named in words)
 *
 *  The picture is the polled snapshot only. A camera with no signal or
 *  switched off draws no picture at all, so nothing keeps asking a dead
 *  camera for one. Only the feature's own boxes are drawn, never a name
 *  except the administrator's face overlay on an attendance camera. A tile
 *  never raises a camera's analysis: no `live`. */
export function CamTile({ entry, filter, variant, onOpen }: {
  entry: CameraWallEntry;
  filter: BoardFilter;
  variant: 'grid' | 'wall';
  onOpen: () => void;
}) {
  const { t, language } = useLanguage();
  const admin = useAccount().role === 'admin';
  const kind = pictureKind(entry);
  const feature = tileFeature(entry, filter);
  const overlay = overlayFor(feature, admin);
  const read = readOf(t, language, entry, feature);
  const wall = variant === 'wall';
  const ring = wall && kind === 'live' ? entry.ring ?? null : null;
  const ringWords = ring ? ringText(t, entry) : null;
  const status = statusText(t, language, entry, kind);
  const since = sinceText(t, language, entry, kind);
  const down = kind === 'noSignal' || kind === 'off';

  const cls = [
    'cx-tile', `cx-tile--${variant}`, `cx-tile--${kind}`,
    ring ? `cx-tile--ring-${ring.level}` : '',
    wall && kind === 'noSignal' ? 'cx-tile--ring-down' : '',
  ].filter(Boolean).join(' ');

  return (
    <button
      type="button"
      className={cls}
      aria-label={[entry.name, status, ringWords, read?.text].filter(Boolean).join(', ')}
      onClick={onOpen}
    >
      {!down && (
        <span className="cx-tile__pic" aria-hidden="true">
          <CameraFrame
            camera={cameraOf(entry)}
            fill
            chrome={false}
            notices={false}
            quiet
            badge={null}
            feature={overlay ?? undefined}
            tileOverlay={overlay !== null}
            detections={overlay !== null}
          />
        </span>
      )}

      <span className="cx-tile__top">
        <span className="cx-tile__name">{entry.name}</span>
        <span className="cx-tile__st" style={{ color: STATUS_COLOUR[kind] }}>
          <i aria-hidden="true" style={{ background: STATUS_COLOUR[kind] }} />
          {!wall && <span>{status}</span>}
        </span>
      </span>

      {down && (
        <span className="cx-tile__mid">
          {wall && <b>{kind === 'off' ? t('v2.cameras.switchedOff') : t('v2.scene.noSignal')}</b>}
          {since}
        </span>
      )}

      <span className="cx-tile__bot">
        {wall ? (
          ringWords ? <span className="cx-tile__ring">{ringWords}</span> : <span />
        ) : feature ? (
          <span className="cx-tile__feat">{t(featureLabelKey(feature))}</span>
        ) : <span />}

        {read && wall && read.plate && (
          <span className={`cx-plate${read.plate.amber ? ' cx-plate--amber' : ''}`}>
            <span className="cx-plate__top">مصر · EGYPT</span>
            <bdi dir="rtl" className="cx-plate__no">{read.plate.text}</bdi>
          </span>
        )}
        {read && wall && !read.plate && (
          read.figure && read.unit ? (
            <span className="cx-tile__big" style={{ color: READ_COLOUR[read.tone] }}>
              {read.figure} <small>{read.unit}</small>
            </span>
          ) : (
            <span className="cx-tile__big cx-tile__big--word" style={{ color: READ_COLOUR[read.tone] }}>
              {read.text}
            </span>
          )
        )}
        {read && !wall && (
          <span className="cx-tile__read" style={{ color: READ_COLOUR[read.tone] }}>
            {read.plate ? <bdi dir="rtl">{read.text}</bdi> : read.text}
          </span>
        )}
      </span>
    </button>
  );
}
