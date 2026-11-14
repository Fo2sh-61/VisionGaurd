/** The Live tab's reads: the table of the day's passes, and the docked panel
 *  for the one that is open.
 *
 *  **This list came back on 28 Aug, and why is worth writing down.** It was
 *  removed at the owner's request, on the understanding that "inside now" and
 *  the visit tables would carry the day's record instead. They cannot: both
 *  are derived from *pairing* an entry with an exit, and a gate with one
 *  camera has no exit to pair against, so they correctly refuse to print a
 *  figure. The result was a gate that recorded nine cars and showed none of
 *  them anywhere. A page that hides real recorded data is as dishonest as one
 *  that invents it.
 *
 *  The rows are loaded for today only, so they and the tiles above them count
 *  the same cars (SC-003). `VehicleLive` owns the data; this file draws it. */

import { type ReactNode, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Plate } from '@/components/Plate';
import { VehiclePlateFix } from '@/components/VehiclePlateFix';
import type { RegisterPrefill } from '@/components/VehicleRegister';
import { DetailPanel } from '@/components/v2/DetailPanel';
import {
  correctVehiclePlate, deleteVehiclePass, getVehiclePasses, vehiclePassSnapshotUrl,
} from '@/services/api';
import {
  formatCount, formatEventTime, formatTime, plateLatin,
} from '@/services/format';
import type { Language } from '@/i18n';
import type * as W from '@/services/wire';

/** How many reads of one plate the panel lists. At the limit it says
 *  "and N more" about the ones it did not draw, never a total it did not reach. */
const WEEK_LIMIT = 500;

/** How many of this week's reads the panel draws. */
const WEEK_SHOWN = 5;

const NONE: W.VehiclePass[] = [];

/** Which tile is pressed. `null` shows every read. */
export type PassFilter = 'entered' | 'left' | 'inside' | 'unknown' | 'blacklist' | null;

/** Whether a row belongs under a pressed tile. The tiles count the same day
 *  the same way, so a pressed tile and the rows under it always agree.
 *
 *  `insideIds` is the entry passes of the cars that are inside now. */
export function passMatches(
  pass: W.VehiclePass, filter: PassFilter, insideIds?: ReadonlySet<string>,
): boolean {
  if (filter === 'entered') return pass.direction !== 'exit';
  if (filter === 'left') return pass.direction === 'exit';
  if (filter === 'inside') return insideIds?.has(pass.id) ?? false;
  if (filter === 'unknown') return pass.status === 'unknown';
  if (filter === 'blacklist') return pass.status === 'blacklist';
  return true;
}

type Chip = 'ok' | 'am' | 'rd';

function statusChip(status: string): { chip: Chip; label: 'v2.plates.kRegistered' | 'v2.plates.kNotReg' | 'v2.plates.kExpired' | 'v2.plates.kBlack' } {
  if (status === 'known') return { chip: 'ok', label: 'v2.plates.kRegistered' };
  if (status === 'blacklist') return { chip: 'rd', label: 'v2.plates.kBlack' };
  if (status === 'expired') return { chip: 'am', label: 'v2.plates.kExpired' };
  return { chip: 'am', label: 'v2.plates.kNotReg' };
}

/** The car as the register holds it, in the order each language says it:
 *  "grey Hyundai Elantra", "هيونداي إلنترا رمادي". Empty when nothing is known. */
export function carLine(
  vehicle: Pick<W.RegisteredVehicle, 'carMake' | 'carColour'> | null | undefined,
  language: Language,
): string {
  if (!vehicle) return '';
  const parts = language === 'ar'
    ? [vehicle.carMake, vehicle.carColour] : [vehicle.carColour, vehicle.carMake];
  return parts.filter(Boolean).join(' ');
}

function directionText(direction: string, language: Language) {
  const out = direction === 'exit';
  // The arrows point the way the page reads, so they flip in Arabic.
  const arrow = out ? (language === 'ar' ? '→ ' : '← ') : (language === 'ar' ? '← ' : '→ ');
  return { out, arrow };
}

/** The table of reads. A real table: a header row, then one row per pass. */
export function ReadsTable({
  passes, total, openId, onOpen, vehicleOf, loading, error, empty, filtered, limitReached,
}: {
  /** The rows to draw, already narrowed by a pressed tile. */
  passes: W.VehiclePass[];
  /** Every read of the day that was loaded. */
  total: number;
  openId: string | null;
  onOpen: (id: string) => void;
  vehicleOf: (plate: string) => W.RegisteredVehicle | null;
  loading: boolean;
  error: string | null;
  /** What to say when there is nothing to list (an `<Empty>`). */
  empty: ReactNode;
  filtered: boolean;
  /** The day had more reads than were asked for. */
  limitReached: boolean;
}) {
  const { language } = useLanguage();
  const t = useT();

  return (
    <div className="v2-pl__card v2-pl__card--clip">
      <div className="v2-pl__cols v2-pl__cols--reads">
        <span>{t('v2.plates.colPlate')}</span>
        <span>{t('v2.plates.colTime')}</span>
        <span>{t('v2.plates.colGate')}</span>
        <span>{t('v2.plates.colDir')}</span>
        <span>{t('v2.plates.colOwner')}</span>
        <span>{t('v2.plates.colStatus')}</span>
      </div>

      {!error && !loading && passes.length === 0 && empty}

      {passes.map((pass) => {
        const vehicle = vehicleOf(pass.plate);
        const dir = directionText(pass.direction, language);
        const status = statusChip(pass.status);
        const on = pass.id === openId;
        return (
          <div
            key={pass.id}
            className={`v2-pl__row v2-pl__row--reads v2-pl__row--click${on ? ' v2-pl__row--on' : ''}`}
            role="button"
            tabIndex={0}
            aria-pressed={on}
            title={t('v2.plates.rowOpen')}
            onClick={() => onOpen(pass.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onOpen(pass.id);
              }
            }}
          >
            <Plate display={pass.plateDisplay} compact latin />
            <span className="v2-pl__num">{formatTime(pass.at, language)}</span>
            <span className="v2-pl__small">{pass.gateName}</span>
            <span className={`v2-pl__dir ${dir.out ? 'v2-pl__dir--out' : 'v2-pl__dir--in'}`}>
              {dir.arrow}{t(dir.out ? 'v2.plates.outLbl' : 'v2.plates.inLbl')}
            </span>
            <span className="v2-pl__two">
              {/* Never blank. "Not on file" is a fact about the car; an empty
                  cell reads as data we failed to load. */}
              <span>{pass.owner ?? vehicle?.owner ?? t('v2.plates.noOwner')}</span>
              <small>{carLine(vehicle, language)}</small>
            </span>
            <span>
              <span className={`v2-pl__chip v2-pl__chip--${status.chip}`}>
                {t(status.label)}
              </span>
            </span>
          </div>
        );
      })}

      <div className={`v2-pl__foot${limitReached ? ' v2-pl__foot--warn' : ''}`}>
        {limitReached
          ? t('v2.plates.footLimit', { total: formatCount(total, language) })
          : filtered
            ? t('v2.plates.footToday', {
              n: formatCount(passes.length, language),
              total: formatCount(total, language),
            })
            : t('v2.plates.foot', { n: formatCount(passes.length, language) })}
      </div>
    </div>
  );
}

function Fact({ label, children, title }: {
  label: string;
  children: ReactNode;
  title?: string;
}) {
  return (
    <div className="v2-pl__fact">
      <span>{label}</span>
      <span title={title}>{children}</span>
    </div>
  );
}

/** One read opened, in the docked panel: the figures behind it, and what an
 *  administrator can do.
 *
 *  **No live camera frame here, only the photograph the read was made from.**
 *  A live frame carries recognition boxes with names, and a plate read has no
 *  business showing an identity. */
export function ReadDetail({
  pass, isAdmin, votesNeeded, vehicle, lookupFailed, onClose, onChanged, onRegister,
}: {
  pass: W.VehiclePass;
  isAdmin: boolean;
  /** The engine's own votes-needed figure, never a number copied here. */
  votesNeeded: number;
  /** This plate as the register holds it, or null when it is not on it. */
  vehicle: W.RegisteredVehicle | null;
  lookupFailed: boolean;
  onClose: () => void;
  onChanged: () => void;
  onRegister: (prefill: RegisterPrefill) => void;
}) {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const { data: week } = useAsync(
    () => getVehiclePasses({
      plate: pass.plate, exact: true, days: 7, limit: WEEK_LIMIT,
    }), [pass.plate], NONE);

  async function fix(plate: string) {
    setBusy(true);
    setProblem(null);
    try {
      await correctVehiclePlate(pass.id, plate);
      setEditing(false);
      toast.show(t('v2.plates.fixed'));
      onChanged();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.plateNotSaved'));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setProblem(null);
    try {
      await deleteVehiclePass(pass.id);
      toast.show(t('v2.plates.passRemoved'));
      onClose();
      onChanged();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.rowNotRemoved'));
      setBusy(false);
    }
  }

  const status = statusChip(pass.status);
  const snapCaption = `${pass.gateName} · ${formatTime(pass.at, language)}`;
  const car = carLine(vehicle, language);
  const owner = vehicle?.owner ?? pass.owner;
  const shownWeek = week.slice(0, WEEK_SHOWN);

  return (
    <DetailPanel
      label={pass.plateDisplay}
      onClose={onClose}
      head={(
        <span className="v2-pl__dhead">
          <Plate display={pass.plateDisplay} large />
          <span dir="ltr" className="v2-pl__lat">{plateLatin(pass.plateDisplay)}</span>
        </span>
      )}
    >
      <span className={`v2-pl__chip v2-pl__chip--lg v2-pl__chip--${status.chip}`}>
        {t(status.label)}
      </span>

      <div className={`v2-pl__snap${pass.hasSnapshot ? '' : ' v2-pl__snap--none'}`}>
        {pass.hasSnapshot && (
          <img src={vehiclePassSnapshotUrl(pass.id)} alt="" loading="lazy" />
        )}
        <span>{pass.hasSnapshot ? snapCaption : t('v2.plates.snapNone')}</span>
      </div>

      <div className="v2-pl__facts">
        <div className="v2-pl__fact v2-pl__fact--lg">
          <span>{t('v2.plates.vehicle')}</span>
          <span>{car || '—'}</span>
        </div>
        <div className="v2-pl__fact v2-pl__fact--lg">
          <span>{t('v2.plates.owner')}</span>
          <span>{owner ?? t('v2.plates.noOwner')}</span>
        </div>
      </div>
      {lookupFailed && (
        <div className="v2-pl__muted" role="status">{t('v2.plates.lookupFailed')}</div>
      )}

      <div>
        <div className="v2-pl__dsec">{t('v2.plates.visits')}</div>
        <div className="v2-pl__visits">
          {shownWeek.map((read) => (
            <div key={read.id} className="v2-pl__visit">
              <span>{formatEventTime(read.at, language)}</span>
              <span>
                {read.gateName} · {t(read.direction === 'exit'
                  ? 'v2.plates.outLbl' : 'v2.plates.inLbl')}
              </span>
            </div>
          ))}
          {week.length > WEEK_SHOWN && (
            <div className="v2-pl__muted">
              {t('v2.plates.visitsMore', {
                n: formatCount(week.length - WEEK_SHOWN, language),
              })}
            </div>
          )}
        </div>
      </div>

      <div>
        <div className="v2-pl__dsec v2-pl__dsec--row">
          <span>{t('v2.plates.reader')}</span>
          {isAdmin && !editing && (
            <button
              type="button"
              className="v2-pl__linkbtn"
              title={t('v2.plates.fixTitle')}
              onClick={() => setEditing(true)}
            >
              {t('v2.plates.fix')}
            </button>
          )}
        </div>
        <div className="v2-pl__facts">
          <Fact label={t('v2.plates.readConf')}>
            {formatCount(Math.round(pass.confidence * 100), language)}%
          </Fact>
          <Fact label={t('v2.plates.readVotes')}>
            {votesNeeded > 0
              ? t('v2.plates.votesVNeed', {
                a: formatCount(pass.votes, language), b: formatCount(votesNeeded, language),
              })
              : t('v2.plates.votesV', { a: formatCount(pass.votes, language) })}
          </Fact>
          <Fact label={t('v2.plates.readWidth')} title={t('v2.plates.widthNote')}>
            {pass.plateWidth === null
              ? t('v2.plates.widthNone')
              : t('v2.plates.widthV', { w: formatCount(pass.plateWidth, language) })}
          </Fact>
        </div>

        {pass.needsReview && (
          <div className="v2-pl__muted" style={{ marginTop: 8, color: 'var(--am)' }}>
            {t('v2.plates.weak')}
          </div>
        )}
        {pass.readPlateDisplay && (
          <div className="v2-pl__muted" style={{ marginTop: 8 }}>
            {t('v2.plates.wasRead')}: <Plate display={pass.readPlateDisplay} compact />
          </div>
        )}
        {pass.correctedBy && (
          <div className="v2-pl__muted" style={{ marginTop: 8 }}>
            {t('v2.plates.typedBy', { name: pass.correctedBy })}
          </div>
        )}

        {isAdmin && editing && (
          <div className="v2-pl__fix">
            <div className="v2-pl__fix-title">{t('v2.plates.fixTitle')}</div>
            <VehiclePlateFix
              plate={pass.plate}
              busy={busy}
              onCancel={() => setEditing(false)}
              onSave={(plate) => { void fix(plate); }}
            />
          </div>
        )}
      </div>

      {problem && <div role="alert" className="v2-pl__problem">{problem}</div>}

      {isAdmin && !confirming && (
        <div className="v2-pl__actions">
          {pass.status === 'unknown' && (
            <div className="v2-pl__actions-pair">
              <button
                type="button"
                className="v2-pl__abtn v2-pl__abtn--fill"
                onClick={() => onRegister({ plate: pass.plate })}
              >
                {t('v2.plates.doAdd')}
              </button>
              <button
                type="button"
                className="v2-pl__abtn v2-pl__abtn--rd"
                onClick={() => onRegister({ plate: pass.plate, category: 'blacklist' })}
              >
                {t('v2.plates.blacklistIt')}
              </button>
            </div>
          )}
          {pass.status === 'expired' && (
            <button
              type="button"
              className="v2-pl__abtn v2-pl__abtn--fill"
              onClick={() => onRegister({ plate: pass.plate, renew: true })}
            >
              {t('v2.plates.doRenew')}
            </button>
          )}
          {pass.status === 'known' && (
            <button
              type="button"
              className="v2-pl__abtn"
              onClick={() => onRegister({ plate: pass.plate })}
            >
              {t('v2.plates.editInReg')}
            </button>
          )}
          <button
            type="button"
            className="v2-pl__linkbtn v2-pl__linkbtn--faint"
            style={{ alignSelf: 'flex-start' }}
            title={t('v2.plates.removePassT')}
            onClick={() => setConfirming(true)}
          >
            {t('v2.plates.removePass')}
          </button>
        </div>
      )}

      {isAdmin && confirming && (
        <div className="v2-pl__confirm">
          {t('v2.plates.removeConfirm')}
          <div className="v2-pl__confirm-row">
            <button
              type="button"
              className="v2-pl__rdbtn"
              disabled={busy}
              onClick={() => { void remove(); }}
            >
              {t(busy ? 'v2.plates.removing' : 'v2.plates.removeYes')}
            </button>
            <button
              type="button"
              className="v2-pl__linkbtn v2-pl__linkbtn--grey"
              onClick={() => setConfirming(false)}
            >
              {t('v2.plates.keep')}
            </button>
          </div>
        </div>
      )}
    </DetailPanel>
  );
}
