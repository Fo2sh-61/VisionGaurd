import { useLanguage } from '@/app/LanguageContext';
import type { CameraWallEntry } from '@/services/wire';
import { STATUS_COLOUR, pictureKind } from './board';
import { statusText } from './viewWords';

/** The other cameras of the list this one came from: name and state, two
 *  across. No pictures (the page already has one live picture); a tap opens
 *  that camera in place of this one. */
export function OtherCameras({ entries, currentId, onOpen }: {
  entries: CameraWallEntry[];
  currentId: string;
  onOpen: (id: string) => void;
}) {
  const { t, language } = useLanguage();
  const others = entries.filter((e) => e.id !== currentId);
  if (others.length === 0) return null;
  return (
    <section className="cx-others" aria-label={t('v2.cameras.strip')}>
      <div className="cx-others__title">{t('v2.cameras.strip')}</div>
      <div className="cx-others__grid">
        {others.map((s) => {
          const k = pictureKind(s);
          return (
            <button key={s.id} type="button" className="cx-other" onClick={() => onOpen(s.id)}>
              <span className="cx-other__name">{s.name}</span>
              <span className="cx-other__st" style={{ color: STATUS_COLOUR[k] }}>
                <i aria-hidden="true" style={{ background: STATUS_COLOUR[k] }} />
                {statusText(t, language, s, k)}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
