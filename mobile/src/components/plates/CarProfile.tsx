/** The car profile, full screen on a phone (the console's
 *  `web/src/components/plates/CarProfile.tsx`, same props; the shell's Back
 *  replaces its close button).
 *
 *  Keyed on the PLATE, not on one read: what the gate saw of this car today,
 *  the photograph of its latest read, what the register holds, what an
 *  administrator can do, what the reader made of it, and the week.
 *
 *  **No live picture here with names on it.** The photograph is the one the
 *  read was made from; the enlarge button opens that gate camera with plate
 *  boxes only. */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Plate } from '@/components/Plate';
import {
  correctVehiclePlate, deleteVehiclePass, getVehiclePasses, markVehicleGone,
  vehiclePassSnapshotUrl,
} from '@/services/api';
import {
  formatCount, formatEventTime, formatShortDate, formatTime, plateLatin,
} from '@/services/format';
import type * as W from '@/services/wire';
import { PlateFix } from './PlateFix';
import {
  BOX, CATEGORY_CHIP, CATEGORY_LABEL, type GateCam, KIND_CHIP, KIND_LABEL, carLine, isExit, kindOf,
} from './kit';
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
  /** The read it was about is gone: leave the profile. */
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
    <div className="plp-page plp-car">
      <div className="plp-car__head">
        <Plate display={shownDisplay} large />
        <span dir="ltr" className="plp-lat">{plateLatin(shownDisplay)}</span>
      </div>

      <div className="plp-chiprow">
        <span className={`plp-chip plp-chip--lg plp-chip--${KIND_CHIP[kind]}`}>{t(KIND_LABEL[kind])}</span>
        {vehicle && (
          <span className={`plp-chip plp-chip--lg plp-chip--${CATEGORY_CHIP[vehicle.category] ?? 'mute'}`}>
            {CATEGORY_LABEL[vehicle.category] ? t(CATEGORY_LABEL[vehicle.category]) : vehicle.category}
          </span>
        )}
      </div>

      {latest && (
        <div className="plp-snap" dir="ltr" style={{ boxShadow: `inset 0 0 0 2px ${BOX[kind]}` }}>
          {latest.hasSnapshot
            ? <img src={vehiclePassSnapshotUrl(latest.id)} alt="" loading="lazy" />
            : <span className="plp-snap__none" dir="auto">{t('v2.plates.snapNone')}</span>}
          <span className="plp-snap__tag" style={{ background: BOX[kind] }}>
            {t(KIND_LABEL[kind])} · {formatCount(Math.round(latest.confidence * 100), language)}%
          </span>
          {snapCam && (
            <button
              type="button"
              className="plp-round plp-snap__big"
              aria-label={`${t('v2.plates.enlarge')} · ${snapCam.camera.name}`}
              onClick={() => onEnlarge(snapCam.camera.id)}
            >
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" /></svg>
            </button>
          )}
        </div>
      )}
      {latest && (
        <div className="plp-muted" dir="auto">
          {snapCam
            ? t('v2.plates.snapAt', {
              gate: latest.gateName, camera: snapCam.camera.name, time: formatEventTime(latest.at, language),
            })
            : t('v2.plates.snapAtNoCam', { gate: latest.gateName, time: formatEventTime(latest.at, language) })}
        </div>
      )}

      {seenToday && visit ? (
        <div className="plp-card">
          <div className="plp-card__h">{t('v2.plates.todayVisit')}</div>
          <div className="plp-inout">
            <span><small>{t('v2.plates.inLbl')}</small><b>{formatTime(visit.entered, language)}</b></span>
            <span className="plp-inout__arrow mirror-rtl" aria-hidden="true">→</span>
            <span>
              <small>{t('v2.plates.outLbl')}</small>
              <b style={{ color: insideVisit ? 'var(--ac)' : undefined }}>
                {insideVisit ? t('v2.plates.stillInside')
                  : visit.endedBy ? t('v2.plates.endedByHand', { name: visit.endedBy })
                    : `${formatTime(visit.leftAt, language)}${visit.minutes !== null
                      ? ` · ${t('v2.plates.minutes', { n: formatCount(visit.minutes, language) })}` : ''}`}
              </b>
              {!insideVisit && visit.inferred && <small className="plp-est">{t('v2.plates.exitEst')}</small>}
            </span>
          </div>
          {latest?.gateName && <div className="plp-muted">{latest.gateName}</div>}
          {isAdmin && insideVisit?.entryPassId && (
            <>
              <button
                type="button"
                className="btn btn--soft"
                disabled={busy}
                onClick={() => void run(
                  () => markVehicleGone(insideVisit.entryPassId!),
                  (r) => (r.changed ? 'v2.plates.goneDone' : 'v2.plates.goneAlready'), 'v2.plates.goneFailed')}
              >
                {t(busy ? 'v2.plates.goneBusy' : 'v2.plates.gone')}
              </button>
              {/* The hover note of the console, said out loud: a phone has no hover. */}
              <div className="plp-muted">{t('v2.plates.goneT')}</div>
            </>
          )}
        </div>
      ) : !seenToday ? (
        <div className="plp-card plp-muted">{t('v2.plates.notSeenToday')}</div>
      ) : null}

      <div className="plp-card">
        {facts.map((f) => (
          <div key={f.k} className="plp-fact">
            <span>{f.k}</span>
            <b style={{ color: f.red ? 'var(--rd)' : undefined }}>{f.v}</b>
          </div>
        ))}
        {!vehicle && (
          <div className="plp-muted">
            {registerFailed ? t('v2.plates.lookupFailed') : t('v2.plates.notOnRegister')}
          </div>
        )}
      </div>

      {isAdmin && !registerFailed && (
        <div className="plp-acts">
          {!vehicle && (
            <>
              <button type="button" className="btn btn--block" onClick={() => onRegister({ plate })}>
                {t('v2.plates.doAdd')}
              </button>
              <button type="button" className="btn btn--block btn--danger-outline" onClick={() => onRegister({ plate, category: 'blacklist' })}>
                {t('v2.plates.blacklistIt')}
              </button>
            </>
          )}
          {vehicle?.expired && (
            <button type="button" className="btn btn--block" onClick={() => onRegister({ plate, renew: true })}>
              {t('v2.plates.doRenew')}
            </button>
          )}
          {vehicle && (
            <button type="button" className="btn btn--block btn--soft" onClick={() => onRegister({ plate })}>
              {t('v2.plates.editInReg')}
            </button>
          )}
        </div>
      )}

      {latest && (
        <section>
          <div className="plp-sech">
            <span>{t('v2.plates.reader')}</span>
            {isAdmin && !fixing && (
              <button type="button" className="linkbtn" onClick={() => setFixing(true)}>
                {t('v2.plates.fix')}
              </button>
            )}
          </div>
          <div className="plp-reader">
            <div><small>{t('v2.plates.readConf')}</small><b>{formatCount(Math.round(latest.confidence * 100), language)}%</b></div>
            <div>
              <small>{t('v2.plates.readVotes')}</small>
              <b>{votesNeeded > 0
                ? `${formatCount(latest.votes, language)}/${formatCount(votesNeeded, language)}`
                : formatCount(latest.votes, language)}</b>
            </div>
            <div>
              <small>{t('v2.plates.readWidth')}</small>
              <b>{latest.plateWidth === null ? '—'
                : t('v2.plates.widthV', { w: formatCount(latest.plateWidth, language) })}</b>
            </div>
          </div>
          {/* The console shows this only as a hover note; here it is a line. */}
          <div className="plp-muted">{t('v2.plates.widthNote')}</div>
          {latest.needsReview && <div className="plp-muted plp-warn">{t('v2.plates.weak')}</div>}
          {latest.readPlateDisplay && (
            <div className="plp-muted plp-was">{t('v2.plates.wasRead')}: <Plate display={latest.readPlateDisplay} compact /></div>
          )}
          {latest.correctedBy && (
            <div className="plp-muted">{t('v2.plates.typedBy', { name: latest.correctedBy })}</div>
          )}
          {isAdmin && fixing && (
            <div className="plp-fix">
              <div className="plp-fix__title">{t('v2.plates.fixTitle')}</div>
              <PlateFix
                plate={latest.plate}
                busy={busy}
                onCancel={() => setFixing(false)}
                onSave={(fixed) => void run(
                  () => correctVehiclePlate(latest.id, fixed), 'v2.plates.fixed', 'v2.plates.plateNotSaved',
                  (pass) => { setFixing(false); onPlateChanged(pass.plate, pass.plateDisplay); })}
              />
            </div>
          )}
        </section>
      )}

      <section>
        <div className="plp-sech"><span>{t('v2.plates.visits')}</span></div>
        <div className="plp-week">
          {week.slice(0, WEEK_SHOWN).map((read) => (
            <div key={read.id}>
              <b>{formatEventTime(read.at, language)}</b>
              <span>{read.gateName} · {t(isExit(read.direction) ? 'v2.plates.outLbl' : 'v2.plates.inLbl')}</span>
            </div>
          ))}
          {week.length > WEEK_SHOWN && (
            <div className="plp-muted">{t('v2.plates.visitsMore', { n: formatCount(week.length - WEEK_SHOWN, language) })}</div>
          )}
          {week.length === 0 && <div className="plp-muted">{t('v2.plates.noVisitsWeek')}</div>}
        </div>
      </section>

      {problem && <div role="alert" className="plp-problem">{problem}</div>}

      {isAdmin && latest && !confirming && (
        <>
          <button type="button" className="btn btn--block btn--danger-outline" onClick={() => setConfirming(true)}>
            {t('v2.plates.removePass')}
          </button>
          <div className="plp-muted">{t('v2.plates.removePassT')}</div>
        </>
      )}
      {isAdmin && latest && confirming && (
        <div className="plp-confirm">
          <span>{t('v2.plates.removeConfirm')}</span>
          <div className="btnrow">
            <button
              type="button"
              className="btn btn--danger"
              disabled={busy}
              onClick={() => void run(
                () => deleteVehiclePass(latest.id), 'v2.plates.passRemoved', 'v2.plates.rowNotRemoved',
                () => { setConfirming(false); onClose(); })}
            >
              {t(busy ? 'v2.plates.removing' : 'v2.plates.removeYes')}
            </button>
            <button type="button" className="btn btn--soft" onClick={() => setConfirming(false)}>
              {t('v2.plates.keep')}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
