/** "Needs action": one card per gate alert, only while something is waiting.
 *
 *  Clicking a card opens that car's profile beside the page. Dismissing is
 *  the one write under /vehicles a guard may make, and it is recorded under
 *  their name; adding or renewing opens the register form, and the alert is
 *  cleared only once that form has saved (the page does that, not this). */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { Plate } from '@/components/Plate';
import { dismissVehicleAlert } from '@/services/api';
import { formatCount, formatTime } from '@/services/format';
import type * as W from '@/services/wire';

const TONE: Record<W.GateAlert['kind'], string> = {
  blacklist: 'var(--rd)', unknown: 'var(--am)', expired: 'var(--am)',
};

export function NeedsAction({ alerts, isAdmin, onOpen, onRegister, onChanged }: {
  alerts: W.GateAlert[];
  isAdmin: boolean;
  onOpen: (alert: W.GateAlert) => void;
  onRegister: (alert: W.GateAlert) => void;
  onChanged: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);

  if (alerts.length === 0) return null;

  async function dismiss(alert: W.GateAlert) {
    setBusy(alert.passId);
    try {
      await dismissVehicleAlert(alert.passId, false);
      toast.show(t('v2.plates.cleared'));
    } catch (err) {
      toast.show(err instanceof Error && err.message ? err.message : t('v2.plates.notSaved'));
    } finally {
      // Either way: a dismissal that raced another screen comes back 409, and
      // the honest answer is to show what is actually still waiting.
      setBusy(null);
      onChanged();
    }
  }

  return (
    <div className="pl1__needs">
      <div className="pl1__h">
        {t('v2.plates.needsAction')}{' '}
        <span>· {formatCount(alerts.length, language)}</span>
      </div>
      <div className="pl1__alerts">
        {alerts.map((alert) => {
          const fg = TONE[alert.kind];
          const title = t(
            alert.kind === 'blacklist' ? 'v2.plates.aBlack'
              : alert.kind === 'expired' ? 'v2.plates.aExpired' : 'v2.plates.aUnknown',
            { gate: alert.gateName });
          // A near match is the engine's own fact, phrased as a question.
          const near = alert.kind === 'unknown' && alert.nearMatchDisplay
            ? alert.nearMatchOwner
              ? t('v2.plates.nearMatchOwner', { plate: alert.nearMatchDisplay, owner: alert.nearMatchOwner })
              : t('v2.plates.nearMatch', { plate: alert.nearMatchDisplay })
            : '';
          return (
            <div key={alert.passId} className="pl1__alert" style={{ borderInlineStartColor: fg }}>
              <button type="button" className="pl1__alertopen" onClick={() => onOpen(alert)} title={t('v2.plates.alertOpen')}>
                <Plate display={alert.plateDisplay} compact />
                <span className="pl1__alerttext">
                  <b style={{ color: fg }}>{title}</b>
                  <span>{[formatTime(alert.at, language), near].filter(Boolean).join(' · ')}</span>
                </span>
              </button>
              <div className="pl1__alertacts">
                {/* A blacklisted car has the dismissal and nothing else: it has
                    already driven in, and a button implying otherwise would be
                    a dead control. Writing the register stays admin-only. */}
                {alert.kind !== 'blacklist' && isAdmin && (
                  <button
                    type="button"
                    className="pl1__alertact"
                    style={{ background: fg }}
                    disabled={busy === alert.passId}
                    onClick={() => onRegister(alert)}
                  >
                    {t(alert.kind === 'expired' ? 'v2.plates.doRenew' : 'v2.plates.doAdd')}
                  </button>
                )}
                <button
                  type="button"
                  className="pl1__alertdismiss"
                  disabled={busy === alert.passId}
                  onClick={() => void dismiss(alert)}
                >
                  {busy === alert.passId ? t('v2.plates.clearing')
                    : t(alert.kind === 'blacklist' ? 'v2.plates.dDealt'
                      : alert.kind === 'expired' ? 'v2.plates.dLeave' : 'v2.plates.dOneOff')}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
