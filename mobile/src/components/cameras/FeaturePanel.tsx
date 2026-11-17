import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { formatEventTime } from '@/services/format';
import type { CameraWallEntry, WallFeature } from '@/services/wire';
import { featureLabelKey, readOf } from './board';
import type { PictureKind, ReadTone } from './board';
import { featurePath, planState } from './viewWords';

/** What the camera's feature says about this one camera, from the camera board
 *  and nothing else: the board's reading, the licence state it implies
 *  (`planState`), and a way into the tool that holds the history.
 *
 *  Never invented: there is no per-camera history, area count, capacity bar or
 *  arrivals list on the engine, so none is drawn; one plain line says the
 *  screen shows the current reading only. Attendance has no reading here by
 *  design (it would be a count of named people): an administrator gets the
 *  way into Attendance, IT gets the sentence that says it is for
 *  administrators. A camera with no signal has no reading and no stats. A
 *  camera that is recording only, paused, or over the Free limit says so and
 *  never shows a price. */

const TAG: Record<ReadTone, string> = {
  normal: 'ptag', dim: 'ptag ptag--neutral', amber: 'ptag ptag--warn', red: 'ptag ptag--bad',
};

export function FeaturePanel({ entry, kind, feature, admin }: {
  entry: CameraWallEntry;
  kind: PictureKind;
  feature: WallFeature | null;
  admin: boolean;
}) {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const plan = planState(entry);

  if (plan === 'recordingOnly') {
    return (
      <div className="cx-panel">
        <div className="cx-panel__title">{t('v2.phone.recOnly')}</div>
        <div className="cx-panel__sub">{t('v2.phone.pfRec')}</div>
        {admin && (
          <button type="button" className="cx-open" onClick={() => navigate('/plan')}>
            {t('v2.licence.chipTitle')}
          </button>
        )}
      </div>
    );
  }
  if (plan === 'paused') {
    return (
      <div className="cx-panel">
        <div className="cx-panel__title">{t('v2.phone.paused')}</div>
        <div className="cx-panel__sub">{t('v2.phone.pausedSub')}</div>
      </div>
    );
  }
  if (plan === 'overLimit') {
    return (
      <div className="cx-panel">
        <div className="cx-panel__title">{t('v2.cameras.overLimit')}</div>
      </div>
    );
  }
  if (!feature || kind === 'noSignal' || kind === 'off') return null;

  const name = t(featureLabelKey(feature));
  const open = (
    <button type="button" className="cx-open" onClick={() => navigate(featurePath(feature))}>
      {t('v2.phone.openIn', { s: name })}
    </button>
  );

  if (feature === 'attendance') {
    return admin ? (
      <div className="cx-panel">
        <div className="cx-panel__title">{name}</div>
        {open}
      </div>
    ) : (
      <div className="cx-panel">
        <div className="cx-panel__title">{name}</div>
        <div className="cx-panel__sub">{t('note.ask.adminsOnly')}</div>
      </div>
    );
  }

  const read = readOf(t, language, entry, feature);
  const raw = entry.readings.find((r) => r.feature === feature);
  if (!read) return null;

  const plate = raw?.kind === 'plate' ? raw.plate : null;
  const plateTag = plate
    ? plate.status === 'unknown' ? t('v2.cameras.plateUnknown')
      : plate.status === 'blacklist' ? t('v2.cameras.plateBlacklist')
        : plate.status === 'expired' ? t('v2.cameras.plateExpired')
          : null
    : null;

  return (
    <div className="cx-panel">
      <div className="cx-panel__chips">
        <span className={TAG[read.tone]}>{name}</span>
        {plateTag && <span className="ptag ptag--warn">{plateTag}</span>}
      </div>
      <div className="cx-stat">
        <div className="cx-stat__label">{t('v2.phone.thisCam')}</div>
        <div className={`cx-stat__value cx-stat__value--${read.tone}`}>
          {read.plate ? <bdi dir="rtl">{read.text}</bdi>
            : read.figure && read.unit ? `${read.figure} ${read.unit}` : read.text}
        </div>
        {plate && (
          <div className="cx-stat__sub">{formatEventTime(plate.at, language)}</div>
        )}
        {read.detail && <div className="cx-stat__sub">{read.detail}</div>}
      </div>
      <div className="cx-panel__sub">{t('v2.phone.pfNowOnly', { s: name })}</div>
      {open}
    </div>
  );
}
