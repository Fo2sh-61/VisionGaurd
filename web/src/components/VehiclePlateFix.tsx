/** The Fix editor in the read panel: two plain inputs, Letters and Numbers,
 *  then Save and Cancel (design: "Type what the photograph shows").
 *
 *  The engine stores a plate as `"بجد 1234"`: letters joined, one space, ASCII
 *  digits. The inputs take letters in any spacing and digits in either
 *  alphabet; this turns them into that canonical form on save. */

import { useState } from 'react';
import { useT } from '@/app/LanguageContext';

const INDIC = '٠١٢٣٤٥٦٧٨٩';

const toIndic = (s: string) => s.replace(/[0-9]/g, (d) => INDIC[Number(d)]);
const toAscii = (s: string) => s.replace(/[٠-٩]/g, (d) => String(INDIC.indexOf(d)));

export function VehiclePlateFix({ plate, busy, onSave, onCancel }: {
  /** Canonical, as the engine stores it. */
  plate: string;
  busy?: boolean;
  onSave: (canonical: string) => void;
  onCancel: () => void;
}) {
  const t = useT();
  const [first = '', second = ''] = plate.trim().split(/\s+/);
  const [letters, setLetters] = useState(first);
  const [digits, setDigits] = useState(toIndic(second));

  const canonical = `${letters.replace(/\s+/g, '')} ${toAscii(digits).replace(/\s+/g, '')}`.trim();
  const usable = canonical.length > 0;

  return (
    <>
      <div className="v2-pl__fix-inputs">
        <input
          value={letters}
          onChange={(e) => setLetters(e.target.value)}
          aria-label={t('v2.plates.letters')}
          dir="rtl"
        />
        <input
          value={digits}
          onChange={(e) => setDigits(e.target.value)}
          aria-label={t('v2.plates.digits')}
          dir="rtl"
        />
      </div>
      <div className="v2-pl__fix-btns">
        <button
          type="button"
          className="v2-pl__fix-save"
          disabled={busy || !usable}
          onClick={() => onSave(canonical)}
        >
          {t(busy ? 'v2.plates.saving' : 'v2.plates.save')}
        </button>
        <button type="button" className="v2-pl__linkbtn v2-pl__linkbtn--grey" onClick={onCancel}>
          {t('v2.plates.cancel')}
        </button>
        {!usable && <span className="v2-pl__muted">{t('v2.plates.fixNeeds')}</span>}
      </div>
    </>
  );
}
