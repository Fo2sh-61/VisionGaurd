import { useMemo } from 'react';
import { useCameraBoard } from '@/app/useCameraBoard';

/** Which cameras really do pickup work: the feature is on AND the camera has a
 *  door type (arrival or pickup). A camera with the feature and no type is
 *  doing nothing, so it must not read as "watched" (spec 038, slice 3).
 *
 *  The door type comes on the camera board itself (`doorKind`), which both
 *  roles can read, so a Teacher and a manager count the same doors. */

export interface Doors {
  /** False until the camera board answered. */
  ready: boolean;
  /** Ids of the cameras that do pickup work. */
  ids: Set<string>;
  /** Cameras with the pickup feature but no door type. */
  noType: number;
}

export function useDoors(): Doors {
  const board = useCameraBoard();
  return useMemo(() => {
    const featured = board.entries.filter((e) => (e.features as string[]).includes('pickup'));
    const ids = new Set(featured.filter((e) => e.doorKind).map((e) => e.id));
    return { ready: board.status === 'ready', ids, noType: featured.length - ids.size };
  }, [board.entries, board.status]);
}
