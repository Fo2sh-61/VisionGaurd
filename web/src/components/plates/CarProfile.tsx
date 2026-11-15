/** The car profile: one car, docked beside the Car plates page.
 *
 *  Opened from any row, alert, register entry or gate camera. It is keyed on
 *  the PLATE, not on one read: what the gate saw of this car today, the
 *  photograph of its latest read, what the register holds, what an
 *  administrator can do, what the reader made of it, and the week.
 *
 *  **No live picture here with names on it.** The photograph is the one the
 *  read was made from; the ⤢ opens that gate camera with plate boxes only. */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Plate } from '@/components/Plate';
import { VehiclePlateFix } from '@/components/VehiclePlateFix';
import { carLine } from '@/components/VehiclePasses';
import { DetailPanel } from '@/components/v2/DetailPanel';
import {
  correctVehiclePlate, deleteVehiclePass, getVehiclePasses, markVehicleGone,
  vehiclePassSnapshotUrl,
} from '@/services/api';
import {
  formatCount, formatEventTime, formatShortDate, formatTime, plateLatin,
} from '@/services/format';
import type * as W from '@/services/wire';
import type { GateCam } from './GateCams';
import { BOX, CATEGORY_CHIP, CATEGORY_LABEL, KIND_CHIP, KIND_LABEL, isExit, kindOf } from './kit';
import type { RegisterPrefill } from './RegisterPanel';

/** The most reads of one plate the week asks for, and how many it draws. */
const WEEK_LIMIT = 500;
const WEEK_SHOWN = 5;
const NONE: W.VehiclePass[] = [];

export function CarProfile({
  plate, display, todayPasses, vehicle, registerFailed, insideVisit, doneVisit,
  votesNeeded, cams, isAdmin, onEnlarge, onRegister, onChanged, onPlateChanged, onClose,
}: {
  /** The plate as the engine stores it. */
  plate: string;
  /** The plate as drawn, from whichever read named it. */
  display: string;
  todayPasses: W.VehiclePass[];
  vehicle: W.RegisteredVehicle | null;
  registerFailed: boolean;
  /** Today's visit that has not ended, if the car is inside. */
  insideVisit: W.VehicleVisit | null;
  /** Today's completed visit, the latest. */
  doneVisit: W.VehicleVisit | null;
  votesNeeded: number;
  cams: GateCam[];
  isAdmin: boolean;
  onEnlarge: (cameraId: string) => void;
  onRegister: (prefill: RegisterPrefill) => void;
  onChanged: () => void;
  /** A plate was corrected: the profile follows the car to its new plate. */
  onPlateChanged: (plate: string, display: string) => void;
  onClose: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [fixing, setFixing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const { data: week, reload: reloadWeek } = useAsync(
    () => getVehiclePasses({ plate, exact: true, days: 7, limit: WEEK_LIMIT }),
    [plate], NONE);

  // Today's latest read of this car, else the latest this week.
  const latest = todayPasses.find((p) => p.plate === plate) ?? week[0] ?? null;
  const seenToday = todayPasses.some((p) => p.plate === plate);
  const kind = kindOf(latest, vehicle);
  const shownDisplay = latest?.plateDisplay ?? vehicle?.plateDisplay ?? display;

  // The camera that actually took the read: same gate, same facing.
  const snapCam = latest
    ? cams.find((c) => c.gate === latest.gate && c.exit === isExit(latest.direction)) ?? null
    : null;

  async function run<R>(work: () => Promise<R>, done: string | ((r: R) => string), failed: string, after?: (r: R) => void) {
    setBusy(true);
    setProblem(null);
    try {
      const result = await work();
      toast.show(t((typeof done === 'function' ? done(result) : done) as Parameters<typeof t>[0]));
      after?.(result);
      onChanged();
      reloadWeek();
    } catch (err) {
      setProblem(err instanceof Error && err.message ? err.message : t(failed as Parameters<typeof t>[0]));
    } finally {
      setBusy(false);
    }
  }

  const visit = insideVisit ?? doneVisit;
  const facts: { k: string; v: string; red?: boolean }[] = vehicle ? [
    { k: t('v2.plates.owner'), v: vehicle.owner ?? t('v2.plates.noOwnerR') },
    { k: t('v2.plates.phone'), v: vehicle.phone ?? '—' },
    { k: t('v2.plates.unit'), v: vehicle.unit ?? '—' },
    { k: t('v2.plates.vehicle'), v: carLine(vehicle, language) || '—' },
    {
      k: t('v2.plates.validUntil'),
      v: vehicle.validUntil
        ? t(vehicle.expired ? 'v2.plates.expiredOn' : 'v2.plates.validTo', {
          date: formatShortDate(vehicle.validUntil, language),
        })
        : t('v2.plates.noExpiry'),
      red: vehicle.expired,
    },
    ...(vehicle.notes ? [{ k: t('v2.plates.notes'), v: vehicle.notes }] : []),
  ] : [];

  return (
    <DetailPanel
      label={shownDisplay}
      onClose={onClose}
      gap={16}
      head={(
        <span className="v2-pl__dhead">
          <Plate display={shownDisplay} large />
          <span dir="ltr" className="v2-pl__lat">{plateLatin(shownDisplay)}</span>
        </span>
      )}
    >
      <div className="pl1__chiprow">
        <span className={`v2-pl__chip v2-pl__chip--lg v2-pl__chip--${KIND_CHIP[kind]}`}>{t(KIND_LABEL[kind])}</span>
        {vehicle && (
          <span className={`v2-pl__chip v2-pl__chip--lg v2-pl__chip--${CATEGORY_CHIP[vehicle.category] ?? 'mute'}`}>
            {CATEGORY_LABEL[vehicle.category] ? t(CATEGORY_LABEL[vehicle.category]) : vehicle.category}
          </span>
        )}
      </div>

      {latest && (
        <div className="pl1__snap" dir="ltr" style={{ boxShadow: `inset 0 0 0 2px ${BOX[kind]}` }}>
          {latest.hasSnapshot
            ? <img src={vehiclePassSnapshotUrl(latest.id)} alt="" loading="lazy" />
            : <span className="pl1__snapnone">{t('v2.plates.snapNone')}</span>}
          <span className="pl1__snaptag" style={{ background: BOX[kind] }}>
            {t(KIND_LABEL[kind])} · {formatCount(Math.round(latest.confidence * 100), language)}%
          </span>
          <span className="pl1__snapcap" dir="auto">
            {snapCam
              ? t('v2.plates.snapAt', {
                gate: latest.gateName, camera: snapCam.camera.name, time: formatEventTime(latest.at, language),
              })
              : t('v2.plates.snapAtNoCam', { gate: latest.gateName, time: formatEventTime(latest.at, language) })}
          </span>
          {snapCam && (
            <button
              type="button"
              className="pl1__enlarge pl1__enlarge--snap"
              title={t('v2.plates.enlarge')}
              aria-label={`${t('v2.plates.enlarge')} · ${snapCam.camera.name}`}
              onClick={() => onEnlarge(snapCam.camera.id)}
            >
              <svg aria-hidden="true" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" /></svg>
            </button>
          )}
        </div>
      )}

      {seenToday && visit ? (
        <div className="pl1__card">
          <div className="pl1__cardh">{t('v2.plates.todayVisit')}</div>
          <div className="pl1__inout">
            <span><small>{t('v2.plates.inLbl')}</small><b>{formatTime(visit.entered, language)}</b></span>
            <span className="pl1__arrow mirror-rtl" aria-hidden="true">→</span>
            <span>
              <small>{t('v2.plates.outLbl')}</small>
              <b style={{ color: insideVisit ? 'var(--ac)' : undefined }}>
                {insideVisit ? t('v2.plates.stillInside')
                  : visit.endedBy ? t('v2.plates.endedByHand', { name: visit.endedBy })
                    : `${formatTime(visit.leftAt, language)}${visit.minutes !== null
                      ? ` · ${t('v2.plates.minutes', { n: formatCount(visit.minutes, language) })}` : ''}`}
              </b>
              {!insideVisit && visit.inferred && <small className="pl1__est">{t('v2.plates.exitEst')}</small>}
            </span>
            <span className="pl1__inoutgate">{latest?.gateName}</span>
          </div>
          {isAdmin && insideVisit?.entryPassId && (
            <button
              type="button"
              className="pl1__smallbtn"
              title={t('v2.plates.goneT')}
              disabled={busy}
              onClick={() => void run(
                () => markVehicleGone(insideVisit.entryPassId!),
                (r) => (r.changed ? 'v2.plates.goneDone' : 'v2.plates.goneAlready'), 'v2.plates.goneFailed')}
            >
              {t(busy ? 'v2.plates.goneBusy' : 'v2.plates.gone')}
            </button>
          )}
        </div>
      ) : !seenToday ? (
        <div className="pl1__card pl1__muted">{t('v2.plates.notSeenToday')}</div>
      ) : null}

      <div className="pl1__card pl1__facts">
        {facts.map((f) => (
          <div key={f.k} className="pl1__fact">
            <span>{f.k}</span>
            <b style={{ color: f.red ? 'var(--rd)' : undefined }}>{f.v}</b>
          </div>
        ))}
        {!vehicle && (
          <div className="pl1__factnote">
            {registerFailed ? t('v2.plates.lookupFailed') : t('v2.plates.notOnRegister')}
          </div>
        )}
      </div>

      {isAdmin && !registerFailed && (
        <div className="pl1__acts">
          {!vehicle && (
            <>
              <button type="button" className="pl1__act pl1__act--fill" onClick={() => onRegister({ plate })}>
                {t('v2.plates.doAdd')}
              </button>
              <button type="button" className="pl1__act pl1__act--rd" onClick={() => onRegister({ plate, category: 'blacklist' })}>
                {t('v2.plates.blacklistIt')}
              </button>
            </>
          )}
          {vehicle?.expired && (
            <button type="button" className="pl1__act pl1__act--fill" onClick={() => onRegister({ plate, renew: true })}>
              {t('v2.plates.doRenew')}
            </button>
          )}
          {vehicle && (
            <button type="button" className="pl1__act" onClick={() => onRegister({ plate })}>
              {t('v2.plates.editInReg')}
            </button>
          )}
        </div>
      )}

      {latest && (
        <div>
          <div className="pl1__sech">
            <span>{t('v2.plates.reader')}</span>
            {isAdmin && !fixing && (
              <button type="button" className="v2-pl__linkbtn" title={t('v2.plates.fixTitle')} onClick={() => setFixing(true)}>
                {t('v2.plates.fix')}
              </button>
            )}
          </div>
          <div className="pl1__reader">
            <div><small>{t('v2.plates.readConf')}</small><b>{formatCount(Math.round(latest.confidence * 100), language)}%</b></div>
            <div>
              <small>{t('v2.plates.readVotes')}</small>
              <b>{votesNeeded > 0
                ? `${formatCount(latest.votes, language)}/${formatCount(votesNeeded, language)}`
                : formatCount(latest.votes, language)}</b>
            </div>
            <div title={t('v2.plates.widthNote')}>
              <small>{t('v2.plates.readWidth')}</small>
              <b>{latest.plateWidth === null ? '—'
                : t('v2.plates.widthV', { w: formatCount(latest.plateWidth, language) })}</b>
            </div>
          </div>
          {latest.needsReview && <div className="pl1__muted pl1__warn">{t('v2.plates.weak')}</div>}
          {latest.readPlateDisplay && (
            <div className="pl1__muted">{t('v2.plates.wasRead')}: <Plate display={latest.readPlateDisplay} compact /></div>
          )}
          {latest.correctedBy && (
            <div className="pl1__muted">{t('v2.plates.typedBy', { name: latest.correctedBy })}</div>
          )}
          {isAdmin && fixing && (
            <div className="v2-pl__fix">
              <div className="v2-pl__fix-title">{t('v2.plates.fixTitle')}</div>
              <VehiclePlateFix
                plate={latest.plate}
                busy={busy}
                onCancel={() => setFixing(false)}
                onSave={(fixed) => void run(
                  () => correctVehiclePlate(latest.id, fixed), 'v2.plates.fixed', 'v2.plates.plateNotSaved',
                  (pass) => { setFixing(false); onPlateChanged(pass.plate, pass.plateDisplay); })}
              />
            </div>
          )}
        </div>
      )}

      <div>
        <div className="pl1__sech"><span>{t('v2.plates.visits')}</span></div>
        <div className="pl1__week">
          {week.slice(0, WEEK_SHOWN).map((read) => (
            <div key={read.id}>
              <b>{formatEventTime(read.at, language)}</b>
              <span>{read.gateName} · {t(isExit(read.direction) ? 'v2.plates.outLbl' : 'v2.plates.inLbl')}</span>
            </div>
          ))}
          {week.length > WEEK_SHOWN && (
            <div className="pl1__muted">{t('v2.plates.visitsMore', { n: formatCount(week.length - WEEK_SHOWN, language) })}</div>
          )}
          {week.length === 0 && <div className="pl1__muted">{t('v2.plates.noVisitsWeek')}</div>}
        </div>
      </div>

      {problem && <div role="alert" className="v2-pl__problem">{problem}</div>}

      {isAdmin && latest && !confirming && (
        <button type="button" className="pl1__faint" title={t('v2.plates.removePassT')} onClick={() => setConfirming(true)}>
          {t('v2.plates.removePass')}
        </button>
      )}
      {isAdmin && latest && confirming && (
        <div className="v2-pl__confirm">
          {t('v2.plates.removeConfirm')}
          <div className="v2-pl__confirm-row">
            <button
              type="button"
              className="v2-pl__rdbtn"
              disabled={busy}
              onClick={() => void run(
                () => deleteVehiclePass(latest.id), 'v2.plates.passRemoved', 'v2.plates.rowNotRemoved',
                () => { setConfirming(false); onClose(); })}
            >
              {t(busy ? 'v2.plates.removing' : 'v2.plates.removeYes')}
            </button>
            <button type="button" className="v2-pl__linkbtn v2-pl__linkbtn--grey" onClick={() => setConfirming(false)}>
              {t('v2.plates.keep')}
            </button>
          </div>
        </div>
      )}
    </DetailPanel>
  );
}
