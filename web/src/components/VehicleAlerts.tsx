import { useState } from 'react';
import { Plate } from '@/components/Plate';
import { LoadError } from '@/components/ui';
import { dismissVehicleAlert, getVehicleAlerts } from '@/services/api';
import { formatClock } from '@/services/format';
import type * as W from '@/services/wire';
import { useAsync } from '@/app/useAsync';
import { LINKED_STYLE, useLinkedItem } from '@/app/useLinkedItem';
import { useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';

/** Alerts change when a car passes, not frame by frame. */
const REFRESH_MS = 4_000;

const NONE: W.GateAlert[] = [];

const TONE: Record<W.GateAlert['kind'], 'rd' | 'am'> = {
  blacklist: 'rd',
  unknown: 'am',
  expired: 'am',
};

function AlertRow({ alert, isAdmin, onOpen, onResolve, onDismiss, linkedRef }: {
  alert: W.GateAlert;
  isAdmin: boolean;
  onOpen: (alert: W.GateAlert) => void;
  onResolve: (alert: W.GateAlert) => void;
  onDismiss: (alert: W.GateAlert) => Promise<void>;
  /** Set on the one row an alert elsewhere linked to. */
  linkedRef?: (element: HTMLElement | null) => void;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const kind = alert.kind;

  // The design's one short sentence. A near match is the engine's own fact and
  // is phrased as a question, never as a claim the two are the same car.
  const base = t(
    kind === 'blacklist' ? 'v2.plates.aBlack'
      : kind === 'expired' ? 'v2.plates.aExpired' : 'v2.plates.aUnknown',
    { gate: alert.gateName });
  const near = kind === 'unknown' && alert.nearMatchDisplay
    ? ` ${alert.nearMatchOwner
      ? t('v2.plates.nearMatchOwner', {
        plate: alert.nearMatchDisplay, owner: alert.nearMatchOwner,
      })
      : t('v2.plates.nearMatch', { plate: alert.nearMatchDisplay })}`
    : '';

  return (
    <div
      ref={linkedRef}
      aria-current={linkedRef ? true : undefined}
      className={`v2-pl__alert v2-pl__alert--${TONE[kind]}`}
      style={linkedRef ? LINKED_STYLE : undefined}
    >
      <Plate display={alert.plateDisplay} compact />

      <button
        type="button"
        className="v2-pl__alert-msg"
        title={t('v2.plates.alertOpen')}
        onClick={() => onOpen(alert)}
      >
        {base}{near}
      </button>

      <span className="v2-pl__alert-time">{formatClock(alert.at)}</span>

      {/* A blacklisted car has the dismissal and nothing else: there is
          nothing the console can do about a car that has already driven in,
          and a button that implied otherwise would be a dead control. Acting
          on the other two means writing the register, which stays
          admin-only — the server refuses it regardless of what this draws. */}
      {kind !== 'blacklist' && isAdmin && (
        <button
          type="button"
          className="v2-pl__alert-act"
          disabled={busy}
          // Only opens the register form. The alert stays until the form
          // has actually saved: dismissing here recorded "acted on" for
          // somebody who then closed the form and did nothing.
          onClick={() => onResolve(alert)}
        >
          {t(kind === 'expired' ? 'v2.plates.doRenew' : 'v2.plates.doAdd')}
        </button>
      )}

      {/* Dismissing is the one write under /vehicles a guard may make — the
          person standing at the gate is a guard, and an alert only an admin
          can clear piles up all shift until nobody reads it. */}
      <button
        type="button"
        className="v2-pl__alert-dismiss"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          void onDismiss(alert).finally(() => setBusy(false));
        }}
      >
        {busy ? t('v2.plates.clearing')
          : t(kind === 'blacklist' ? 'v2.plates.dDealt'
            : kind === 'expired' ? 'v2.plates.dLeave' : 'v2.plates.dOneOff')}
      </button>
    </div>
  );
}

/** The alerts strip at the top of the Live tab: compact rows, no card around
 *  them.
 *
 *  **Every one of these waits for a person, and clearing one is recorded
 *  under their name.** That is the promise the page makes, so the dismissal
 *  is a database row and an audit entry, not a filter this component
 *  remembers — a reload must not resurrect work somebody has already done,
 *  and a colleague on another screen must see it disappear too.
 *
 *  A dismissal applies to the *pass*, never to the car. The same vehicle
 *  passing again raises a fresh alert, which is deliberate: silencing a car
 *  would be a filter somebody set at 8am and then stopped seeing a
 *  blacklisted vehicle for the rest of the day. */
export function VehicleAlerts({ isAdmin, onOpen, onRegister }: {
  isAdmin: boolean;
  /** The message was pressed: show that read in the docked panel. */
  onOpen: (alert: W.GateAlert) => void;
  onRegister: (alert: W.GateAlert) => void;
}) {
  const t = useT();
  const toast = useToast();
  const { data: alerts, error, loading, reload } = useAsync(
    () => getVehicleAlerts(), [], NONE, REFRESH_MS);
  // The alert bell and Home land here on one pass: `?pass=` is its id.
  const linked = useLinkedItem('pass');
  // This list is what is waiting, so a pass missing from a list that loaded
  // is a pass nobody is waiting on any more. A list that failed says nothing.
  const linkedMissing = linked.id !== null && !loading && !error
    && !alerts.some((a) => a.passId === linked.id);

  async function clear(alert: W.GateAlert, actionTaken: boolean) {
    try {
      await dismissVehicleAlert(alert.passId, actionTaken);
      toast.show(t('v2.plates.cleared'));
    } catch (err) {
      toast.show(err instanceof Error && err.message ? err.message : t('v2.plates.notSaved'));
    } finally {
      // Reload either way. A dismissal that raced another screen comes back
      // 409, and the honest response to that is to show what is actually
      // outstanding now rather than to report an error at this operator.
      reload();
    }
  }

  return (
    <>
      <LoadError error={error} onRetry={reload} />
      {linkedMissing && (
        <div className="linked-missing" role="status">
          {t('v2.plates.linkedNotWaiting')}
        </div>
      )}
      {alerts.length > 0 && (
        <div className="v2-pl__stack">
          {alerts.map((alert) => (
            <AlertRow
              key={alert.passId}
              alert={alert}
              isAdmin={isAdmin}
              onOpen={onOpen}
              onResolve={onRegister}
              onDismiss={(a) => clear(a, false)}
              linkedRef={alert.passId === linked.id ? linked.ref : undefined}
            />
          ))}
        </div>
      )}
    </>
  );
}
