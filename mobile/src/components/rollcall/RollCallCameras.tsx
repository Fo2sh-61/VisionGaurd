import { useState, type ReactNode } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useAsync } from '@/app/useAsync';
import { CameraFrame } from '@/components/CameraFrame';
import { Segmented } from '@/components/v2/Segmented';
import { getCameras } from '@/services/api';
import type { RollCall } from '@/services/wire';
import type { Camera } from '@/types';

const NO_CAMERAS: Camera[] = [];
const REFRESH_MS = 15_000;

/** The cameras of a running roll call, on a phone: the exit doors up top
 *  (their face readers are what move people to Out) and, behind the
 *  People | Cameras switch, every other camera in a 1, 2 or 3 column grid.
 *
 *  Pictures only. A tile says live or no signal and nothing else: the
 *  recognition boxes are off (they carry names), and no tile claims "people
 *  here" or "empty", because nothing on this screen measures that. */

type Cols = 1 | 2 | 3;

export interface RollCameras { cameras: Camera[]; error: string | null; loading: boolean }

/** One poll of the camera pictures, shared by the exit tiles and the grid. */
export function useRollCameras(): RollCameras {
  const { language } = useLanguage();
  const { data, error, loading } = useAsync(() => getCameras(language), [language], NO_CAMERAS, REFRESH_MS);
  return { cameras: data, error, loading };
}

function Tile({ camera, online, exit }: { camera: Camera; online: boolean; exit?: boolean }) {
  const t = useT();
  const state = online ? t('camera.live') : t('phone.camera.noSignal');
  return (
    <div
      className={`rcc${exit ? ' rcc--exit' : ''}${online ? '' : ' rcc--off'}`}
      role="group"
      aria-label={`${camera.name} · ${state}`}
    >
      <div className="rcc__pic">
        <CameraFrame camera={camera} fill chrome={false} detections={false} quiet />
      </div>
      <div className="rcc__foot">
        <span className="rcc__name">{camera.name}</span>
        <span className="rcc__state">{state}</span>
      </div>
    </div>
  );
}

/** The exit doors of the call, as live tiles. Nothing is drawn when the call
 *  has no exit door or the picture list has not answered. */
export function ExitTiles({ call, cameras }: { call: RollCall; cameras: Camera[] }) {
  const exits = call.doors.filter((d) => d.kind === 'exit');
  const tiles = exits.flatMap((d) => {
    const camera = cameras.find((c) => c.id === d.cameraId);
    return camera ? [{ door: d, camera }] : [];
  });
  if (tiles.length === 0) return null;
  return (
    <div className="rc__exits">
      {tiles.map(({ door, camera }) => (
        <Tile key={door.cameraId} camera={camera} online={door.online && !camera.offline} exit />
      ))}
    </div>
  );
}

/** The two views of the list below the exit tiles. */
export function RollCallViews({ call, rolls, people, peopleLabel }: {
  call: RollCall;
  rolls: RollCameras;
  people: ReactNode;
  peopleLabel: string;
}) {
  const t = useT();
  const [view, setView] = useState<'people' | 'cameras'>('people');
  return (
    <>
      <Segmented
        tabs
        value={view}
        onChange={setView}
        options={[
          { value: 'people', label: peopleLabel },
          { value: 'cameras', label: t('nav.tab.cameras') },
        ]}
      />
      {view === 'people' ? people : <CamerasGrid call={call} rolls={rolls} />}
    </>
  );
}

function CamerasGrid({ call, rolls }: { call: RollCall; rolls: RollCameras }) {
  const t = useT();
  const { cameras, error, loading } = rolls;
  const [cols, setCols] = useState<Cols>(2);
  const exitIds = new Set(call.doors.filter((d) => d.kind === 'exit').map((d) => d.cameraId));
  const others = cameras.filter((c) => !exitIds.has(c.id));

  if (loading && cameras.length === 0 && !error) return <div className="rc__muted">{t('v2.cameras.loading')}</div>;
  if (error && cameras.length === 0) return <div className="rc__error" role="alert">{t('v2.cameras.loadFailed')}</div>;
  if (cameras.length === 0) return <div className="rc__muted">{t('v2.cameras.noneSetUp')}</div>;
  if (others.length === 0) return null;
  return (
    <>
      <div className="rc__gridbar">
        <div className="rc__grid" role="radiogroup" aria-label={t('v2.cameras.gridSize')}>
          {([1, 2, 3] as const).map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={cols === n}
              aria-label={`${t('v2.cameras.gridSize')} ${n}`}
              className={cols === n ? 'rc__gridbtn rc__gridbtn--on' : 'rc__gridbtn'}
              onClick={() => setCols(n)}
            >
              <svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                {Array.from({ length: n }, (_, i) => (
                  <rect key={i} x={2 + (i * 20) / n} y="3" width={20 / n - 2} height="18" rx="1.5" />
                ))}
              </svg>
              {n}
            </button>
          ))}
        </div>
      </div>
      {error && <div className="rc__warn" role="status">{t('v2.cameras.loadFailed')}</div>}
      <div className={`rc__cams rc__cams--${cols}`}>
        {others.map((c) => <Tile key={c.id} camera={c} online={!c.offline} />)}
      </div>
    </>
  );
}
