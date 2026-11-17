/** The Fix editor in the car profile, on a phone: two plain inputs, Letters
 *  and Numbers, then Save and Cancel (the console's `VehiclePlateFix`).
 *
 *  The two halves and the canonical form come from the shared kit, so a fix
 *  made here stores exactly the plate the console would. */

import { useState } from 'react';
import { useT } from '@/app/LanguageContext';
import { canonicalFromHalves, halvesOf } from './kit';

export function PlateFix({ plate, busy, onSave, onCancel }: {
  /** Canonical, as the engine stores it. */
  plate: string;
  busy?: boolean;
  onSave: (canonical: string) => void;
  onCancel: () => void;
}) {
  const t = useT();
  const start = halvesOf(plate);
  const [letters, setLetters] = useState(start.letters);
  const [digits, setDigits] = useState(start.digits);

  const canonical = canonicalFromHalves(letters, digits);
  const usable = canonical.length > 0;

  return (
    <>
      <div className="plp-halves">
        <input
          className="input"
          value={letters}
          onChange={(e) => setLetters(e.target.value)}
          aria-label={t('v2.plates.letters')}
          dir="rtl"
        />
        <input
          className="input"
          value={digits}
          onChange={(e) => setDigits(e.target.value)}
          aria-label={t('v2.plates.digits')}
          dir="rtl"
          inputMode="numeric"
        />
      </div>
      <div className="btnrow">
        <button type="button" className="btn" disabled={busy || !usable} onClick={() => onSave(canonical)}>
          {t(busy ? 'v2.plates.saving' : 'v2.plates.save')}
        </button>
        <button type="button" className="btn btn--soft" onClick={onCancel}>
          {t('v2.plates.cancel')}
        </button>
      </div>
      {!usable && <div className="plp-muted">{t('v2.plates.fixNeeds')}</div>}
    </>
  );
}
