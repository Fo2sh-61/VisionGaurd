import { useEffect, useState } from 'react';
import { setCameraDoor } from '@/services/api';
import { useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import type { DoorKind as DoorType } from '@/services/wire';

/** The door type of one camera that has the pickup feature: an arrival door, a
 *  pickup door or an exit door (spec 038, slices 3 and 4).
 *
 *  A camera with the feature and no type does no pickup work, and the field
 *  says so in words. The choice is saved the moment it is made (the engine
 *  keeps it apart from the camera's other settings); what is shown afterwards
 *  is what the engine answered, never what was clicked. */
export function DoorKind({ cameraId, kind, onSaved }: {
  cameraId: string;
  /** What the engine says today; absent when none has been set. */
  kind: DoorType | undefined;
  /** Told the new kind once the engine has saved it. */
  onSaved?: (kind: DoorType) => void;
}) {
  const t = useT();
  const toast = useToast();
  const [saved, setSaved] = useState<DoorType | undefined>(kind);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // The list was read again: believe it over what this field remembers.
  useEffect(() => setSaved(kind), [kind]);

  async function choose(next: DoorType) {
    if (next === saved) return;
    setBusy(true);
    setError(null);
    try {
      await setCameraDoor(cameraId, next);
      setSaved(next);
      onSaved?.(next);
      toast.show(t('v2.pickup.doorSaved'), 'good');
    } catch (e) {
      setError(t('v2.pickup.doorFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="pk__door">
      <label className="pk__doorrow">
        <span className="pk__doorl">{t('v2.pickup.doorKind')}</span>
        <select
          className="input"
          value={saved ?? ''}
          disabled={busy}
          onChange={(e) => { if (e.target.value) void choose(e.target.value as DoorType); }}
          aria-label={t('v2.pickup.doorKind')}
        >
          {!saved && <option value="">{t('v2.pickup.doorChoose')}</option>}
          <option value="pickup">{t('v2.pickup.kindPickup')}</option>
          <option value="arrival">{t('v2.pickup.kindArrival')}</option>
          <option value="exit">{t('v2.pickup.kindExit')}</option>
        </select>
      </label>
      <div className={`pk__doorhelp${saved ? '' : ' pk__doorhelp--warn'}`}>
        {saved === 'exit' ? t('v2.pickup.doorKindHelpExit') : saved ? t('v2.pickup.doorKindHelp') : t('v2.pickup.doorNotSet')}
      </div>
      {error && <div className="pk__doorerr" role="alert">{error}</div>}
    </div>
  );
}
