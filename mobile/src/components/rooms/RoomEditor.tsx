import { useState } from 'react';
import { RoomAreaEditor } from '@/components/rooms/RoomAreaEditor';
import { RoomRuler } from '@/components/rooms/RoomRuler';
import { useT } from '@/app/LanguageContext';
import type { Camera, Room, RoomDraft } from '@/types';

/** Add or edit a room: the shared area editor with the room's own fields.
 *  Manager only; the page never shows it to a Teacher. */

const PLACES = { min: 1, max: 60, def: 12 };
const RATIO = { min: 1, max: 20, def: 6 };
const ALONE = { min: 0, max: 600, def: 30 };

/** A whole number inside the limits, or null. */
function whole(text: string, lim: { min: number; max: number }): number | null {
  if (!/^\d+$/.test(text.trim())) return null;
  const n = Number(text);
  return n >= lim.min && n <= lim.max ? n : null;
}

export function RoomEditor({ room, cameras, hours, busy, error, onSave, onCancel, onDelete }: {
  room: Room | null;
  cameras: Camera[];
  hours: { from: string; to: string } | null;
  busy: boolean;
  error: string | null;
  onSave: (draft: RoomDraft) => void;
  onCancel: () => void;
  onDelete?: () => void;
}) {
  const t = useT();
  const [places, setPlaces] = useState(String(room?.places ?? PLACES.def));
  const [ratio, setRatio] = useState(String(room?.targetRatio ?? RATIO.def));
  const [alone, setAlone] = useState(String(room?.alertAfterSeconds ?? ALONE.def));
  const [cameraId, setCameraId] = useState(room?.cameraId ?? '');

  const p = whole(places, PLACES);
  const r = whole(ratio, RATIO);
  const a = whole(alone, ALONE);
  const extraMissing = p === null ? t('v2.rooms.edNeedPlaces')
    : r === null ? t('v2.rooms.edNeedRatio')
      : a === null ? t('v2.rooms.edNeedAlone') : null;
  const extraDirty = places !== String(room?.places ?? PLACES.def)
    || ratio !== String(room?.targetRatio ?? RATIO.def)
    || alone !== String(room?.alertAfterSeconds ?? ALONE.def);

  const number = (value: string, set: (v: string) => void, lim: { min: number; max: number }, label: string) => (
    <input type="number" inputMode="numeric" className="ed__input ed__input--num" min={lim.min}
      max={lim.max} value={value} dir="ltr" aria-label={label} onChange={(e) => set(e.target.value)} />
  );

  return (
    <RoomAreaEditor
      cameras={cameras}
      editing={room !== null}
      initial={room ? {
        name: room.name, cameraId: room.cameraId, polygon: room.polygon,
        watched: { mode: room.watched.mode, from: room.watched.from ?? undefined, to: room.watched.to ?? undefined },
        notifyInApp: room.notifyInApp, notifyEmail: room.notifyEmail,
      } : undefined}
      hasHoursSettings={hours !== null}
      workingHours={hours}
      busy={busy}
      error={error}
      extraMissing={extraMissing}
      extraDirty={extraDirty}
      belowPicture={<RoomRuler room={room} cameraSame={room !== null && cameraId === room.cameraId} />}
      onCameraChange={setCameraId}
      onCancel={onCancel}
      onDelete={onDelete}
      onSave={(base) => onSave({
        ...base,
        places: p ?? PLACES.def,
        targetRatio: r ?? RATIO.def,
        alertAfterSeconds: a ?? ALONE.def,
      })}
    >
      <label className="ed__field">
        <span className="ed__label">{t('v2.rooms.edPlaces')}</span>
        {number(places, setPlaces, PLACES, t('v2.rooms.edPlaces'))}
      </label>
      <label className="ed__field">
        <span className="ed__label">{t('v2.rooms.edRatio')}</span>
        <span className="ed__ratio" dir="ltr">
          <span>{t('v2.rooms.edRatioPre')}</span>
          {number(ratio, setRatio, RATIO, t('v2.rooms.edRatio'))}
        </span>
        <span className="ed__help">{t('v2.rooms.edRatioHelp')}</span>
      </label>
      <div className="ed__field">
        <span className="ed__label">{t('v2.rooms.edAlone')}</span>
        <span className="ed__ratio">
          {number(alone, setAlone, ALONE, t('v2.rooms.edAlone'))}
          <span>{t('v2.rooms.edAloneUnit')}</span>
        </span>
      </div>
      <span className="ed__help">{t('v2.rooms.edTeacherNote')}</span>
    </RoomAreaEditor>
  );
}
