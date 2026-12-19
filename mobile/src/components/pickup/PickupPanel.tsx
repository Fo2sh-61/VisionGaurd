import { useEffect, useState } from 'react';
import { DetailPanel } from '@/components/v2/DetailPanel';
import '@/styles/nursery/pickup.css';
import { Avatar } from '@/components/v2/Avatar';
import { checkPickup, pickupPictureUrl } from '@/services/api';
import { formatTime } from '@/services/format';
import { CHIP } from '@/app/zonesView';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  adultName, childName, needsCheck, reasonText, relationLabel, resultHead, resultTone,
} from '@/app/pickupView';
import type { PickupRow } from '@/services/wire';

/** One pickup (or arrival) at the side: who the faces were, what the engine
 *  decided and why, and the one thing a person can do: say they have checked.
 *
 *  Nothing here sends a message to a parent, and the panel says so. A match is
 *  worded "Sure" or "Not sure", never as a percent. The picture of a face that
 *  is not on file is fetched only while the engine says it is still kept, and
 *  every fetch is audited by the engine. */
export function PickupPanel({ row, cameraName, isAdmin, onClose, onChanged, onOpenPerson }: {
  row: PickupRow;
  cameraName: string | null;
  isAdmin: boolean;
  onClose: () => void;
  /** Read the list and the tiles again. */
  onChanged: () => void;
  /** Manager only: open a person in People. */
  onOpenPerson: (name: string) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [broken, setBroken] = useState(false);

  // A different row is a different picture.
  useEffect(() => { setBroken(false); setError(null); }, [row.id]);

  const tone = resultTone(row.result);
  const waiting = needsCheck(row);
  const why = reasonText(t, language, row);
  const time = formatTime(row.at, language);
  const unknownFace = row.reason === 'unknownFace';

  async function check() {
    setBusy(true);
    setError(null);
    try {
      await checkPickup(row.id);
      toast.show(t('v2.pickup.checkDone'), 'good');
      onChanged();
    } catch (e) {
      setError(t('v2.pickup.checkFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <DetailPanel
      label={t('v2.pickup.panelLabel')}
      onClose={onClose}
      head={(
        <div className="pk__pfhead">
          <Avatar name={row.childName} size={52} />
          <div>
            <div className="pk__pfname">{childName(t, row)}</div>
            <div className="pk__muted">
              {t('v2.pickup.doorLine', { camera: cameraName ?? '—', t: time })}
            </div>
          </div>
        </div>
      )}
    >
      <div>
        <span className="pk__chip" style={CHIP[tone]}>{resultHead(t, row)}</span>
        {why && <div className="pk__why">{why}</div>}
      </div>

      {waiting && (
        <div className={`pk__flag${row.result === 'notAuthorised' ? ' pk__flag--bad' : ''}`} role="status">
          <div className="pk__flagt">{t('v2.pickup.checkTitle')}</div>
          <div>{t('v2.pickup.checkText')}</div>
          <button type="button" className="pk__btn" disabled={busy} onClick={() => void check()}>
            {t(busy ? 'v2.pickup.checking' : 'v2.pickup.checkButton')}
          </button>
        </div>
      )}
      {!waiting && row.checkedAt && (
        <div className="pk__flag pk__flag--ok" role="status">
          <div className="pk__flagt">{t('v2.pickup.checked')}</div>
          <div>
            {t('v2.pickup.checkedBy', {
              who: row.checkedBy ?? '—',
              t: formatTime(row.checkedAt, language),
            })}
          </div>
        </div>
      )}
      {error && <div className="pk__error" role="alert">{error}</div>}

      <div className="pk__face">
        <span className="pk__facel">{t('v2.pickup.faceChild')}</span>
        <span className="pk__name">{childName(t, row)}</span>
        {isAdmin && row.childId && !row.childRemoved && (
          <button type="button" className="pk__link" style={{ alignSelf: 'flex-start' }}
            onClick={() => onOpenPerson(row.childName)}>
            {t('v2.pickup.openProfile')}
          </button>
        )}
      </div>

      <div className="pk__face">
        <span className="pk__facel">{t('v2.pickup.faceAdult')}</span>
        <span className={`pk__name${unknownFace ? ' pk__name--amber' : ''}`}>{adultName(t, row)}</span>
        {row.relation && (
          <span className="pk__muted">
            {[relationLabel(t, row.relation), row.family ? t('v2.people.familyOf', { f: row.family }) : '']
              .filter(Boolean).join(' · ')}
          </span>
        )}
        {isAdmin && row.adultId && !row.adultRemoved && row.adultName && (
          <button type="button" className="pk__link" style={{ alignSelf: 'flex-start' }}
            onClick={() => onOpenPerson(row.adultName ?? '')}>
            {t('v2.pickup.openProfile')}
          </button>
        )}
      </div>

      <div className="pk__face">
        <span className="pk__facel">{t('v2.pickup.sureLine')}</span>
        <span>{t(row.sure ? 'v2.pickup.sureWord' : 'v2.pickup.notSureWord')}</span>
        <span className="pk__muted">{t(row.sure ? 'v2.pickup.sureNote' : 'v2.pickup.notSureNote')}</span>
      </div>

      {unknownFace && (
        <div className="pk__face">
          <span className="pk__facel">{t('v2.pickup.pictureTitle')}</span>
          {row.hasPicture && !broken ? (
            <>
              <img className="pk__pic" src={pickupPictureUrl(row.id)} alt={t('v2.pickup.pictureAlt')}
                onError={() => setBroken(true)} />
              <span className="pk__muted">{t('v2.pickup.pictureKeptSome')}</span>
            </>
          ) : (
            <span className="pk__muted">
              {t(row.hasPicture ? 'v2.pickup.pictureFailed' : 'v2.pickup.pictureGone')}
            </span>
          )}
        </div>
      )}

      <div className="pk__note">{t('v2.pickup.parentMsg')}</div>
    </DetailPanel>
  );
}
