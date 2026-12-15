/** The strip of live tiles a page carries: a header with a pulsing red dot and
 *  "Live · {up} of {total} cameras up", "All cameras ->" at the other end, and
 *  up to `max` tiles beneath.
 *
 *  Props:
 *    cameras   every camera this strip speaks for. "up of total" counts the
 *              switched-on ones (off is not down, as in the top bar); the
 *              first `max` are drawn, switched-on cameras first.
 *    filter    the Cameras page filter "All cameras" opens: 'attendance',
 *              'counting', 'vehicles', 'intrusion', 'stations' or 'offline'.
 *              Left out: /cameras with no filter.
 *    note      a grey line under the tiles, for a page that has something true
 *              to say about what the strip shows.
 *    max       how many tiles to draw. Default 4.
 *    reading   the reading to show on each tile, or nothing.
 *    feature   the feature tag to show on each tile, or nothing.
 *    title     the header text. Left out: "Live · {up} of {total} cameras up".
 *
 *  A tile opens the full-screen view of that camera: /cameras?camera=<id>,
 *  with the same filter so previous and next stay within it. */

import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useT } from '@/app/LanguageContext';
import type { CameraFeature } from '@/services/api';
import type { Camera } from '@/types';
import { CameraTile } from './CameraTile';
import type { TileReading } from './CameraTile';

export function LiveStrip({
  cameras,
  filter,
  note,
  max = 4,
  reading,
  feature,
  overlayOf,
  title,
}: {
  cameras: Camera[];
  filter?: string;
  note?: string;
  max?: number;
  reading?: (camera: Camera) => TileReading | string | undefined;
  feature?: (camera: Camera) => string | undefined;
  /** For a strip with no feature of its own (Home): each camera's own
   *  feature overlay, decided by the page. Never carries names. */
  overlayOf?: (camera: Camera) => CameraFeature | undefined;
  title?: string;
}) {
  const t = useT();
  const admin = useAccount().role === 'admin';
  // Each strip draws its own feature's boxes (rule 3). A strip with no
  // feature of its own, such as Home's, draws none. The face overlay carries
  // names, so it is for administrators alone.
  const overlay: CameraFeature | undefined =
    filter === 'counting' ? 'counting'
    : filter === 'vehicles' ? 'vehicles'
    : filter === 'attendance' && admin ? 'attendance'
    : undefined;
  const navigate = useNavigate();

  const on = cameras.filter((c) => !c.switchedOff);
  const up = on.filter((c) => !c.offline).length;
  const shown = [...on, ...cameras.filter((c) => c.switchedOff)];
  const query = (extra?: Record<string, string>) => {
    const params = new URLSearchParams();
    if (filter) params.set('filter', filter);
    for (const [k, v] of Object.entries(extra ?? {})) params.set(k, v);
    const text = params.toString();
    return `/cameras${text ? `?${text}` : ''}`;
  };

  if (cameras.length === 0) {
    return <div className="vgs__none">{t('v2.scene.stripNone')}</div>;
  }

  return (
    <div className="vgs">
      <div className="vgs__head">
        <span className="vgs__title">
          <i />
          {title ?? t('v2.scene.stripTitle', { up, total: on.length })}
        </span>
        <button type="button" className="vgs__all" onClick={() => navigate(query())}>
          {t('v2.scene.allCameras')}
        </button>
      </div>
      <div className="vgs__tiles" style={{ gridTemplateColumns: `repeat(${max}, minmax(0, 1fr))` }}>
        {shown.slice(0, max).map((camera) => (
          <CameraTile
            key={camera.id}
            camera={camera}
            reading={reading?.(camera)}
            feature={feature?.(camera)}
            overlay={overlay ?? overlayOf?.(camera)}
            onOpen={() => navigate(query({ camera: camera.id }))}
          />
        ))}
      </div>
      {note && <div className="vgs__note">{note}</div>}
    </div>
  );
}
