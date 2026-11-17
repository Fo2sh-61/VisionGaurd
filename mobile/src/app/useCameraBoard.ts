/** Every camera, its picture state and its readings, from ONE request.
 *
 *  The Cameras page, the single-camera view and the wall all read this, and it
 *  is polled every two seconds however many tiles are on screen, so demand
 *  grows with the number of screens, never with the number of cameras (spec
 *  027, P14-FR-623). It carries no name or attendance value, so an IT account
 *  may read it.
 *
 *  `status` is what a page needs to tell three situations apart that all look
 *  like an empty grid:
 *
 *    loading  the first answer has not come
 *    error    the engine could not be reached (or answered with a refusal,
 *             which includes demo mode, which has no cameras); the last good
 *             cameras, if any, stay in `entries`
 *    ready    answered; `entries` may truly be empty - nothing is set up */

import { useMemo } from 'react';
import { useAsync } from '@/app/useAsync';
import { getCameraWall } from '@/services/api';
import type { CameraWall, CameraWallEntry } from '@/services/wire';

/** How often the board is read again. A camera that drops turns to No signal
 *  within the engine's own 10 seconds plus one of these. */
export const BOARD_REFRESH_MS = 2_000;

export interface CameraBoard {
  entries: CameraWallEntry[];
  /** Cameras with a current picture. The same number the top bar shows. */
  up: number;
  /** Cameras that should be up (switched-off ones left out). */
  total: number;
  status: 'loading' | 'error' | 'ready';
  error: string | null;
  reload: () => void;
}

export function useCameraBoard(): CameraBoard {
  const { data, error, loading, reload } = useAsync<CameraWall | null>(
    () => getCameraWall(),
    [],
    null,
    BOARD_REFRESH_MS,
  );

  return useMemo<CameraBoard>(() => {
    // With answers in hand the board is ready even when a later poll fails:
    // the last good cameras stay up and `error` says the refresh failed.
    const status: CameraBoard['status'] =
      data !== null ? 'ready' : loading && !error ? 'loading' : 'error';
    return {
      entries: data?.cameras ?? [],
      up: data?.up ?? 0,
      total: data?.total ?? 0,
      status,
      error,
      reload,
    };
  }, [data, error, loading, reload]);
}
