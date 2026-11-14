import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { VehicleLive } from '@/components/VehicleLive';
import { VehicleMovementsTab } from '@/components/VehicleMovements';
import { type RegisterPrefill, VehicleRegisterTab } from '@/components/VehicleRegister';
import { DataNotice, LoadError } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { dismissVehicleAlert, getVehicleSummary } from '@/services/api';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { canonicalPlate } from '@/services/format';
import { useAsync } from '@/app/useAsync';

/** The tiles change as cars pass, not as fast as the frames do. */
const SUMMARY_REFRESH_MS = 3_000;

type Tab = 'live' | 'movements' | 'register';

export function VehicleGate() {
  const t = useT();
  const toast = useToast();
  const capability = useCapability('vehicles');
  // Ask lands here with the question resolved. See Attendance for why
  // reading these matters: a link nothing reads is decoration.
  const [params] = useSearchParams();
  const askedTab = params.get('tab');
  const askedPlate = params.get('plate');
  const [tab, setTab] = useState<Tab>(
    askedTab === 'movements' || askedTab === 'register' ? askedTab : 'live');
  // An interface hint only. The server decides, and refuses a write from a
  // guard whatever this page draws.
  const isAdmin = useAccount().role === 'admin';
  // Set when somebody acts on a car: an alert's Add or Renew, or a read's
  // Add to blacklist. The register form opens with the plate filled in, and
  // `passId` (alerts only) is the alert to clear **once the form has saved**.
  // Seeded from the URL when Ask sent us here to look a plate up.
  const [prefill, setPrefill] = useState<RegisterPrefill | null>(
    askedPlate && askedTab === 'register'
      ? { plate: canonicalPlate(askedPlate) } : null);

  const { data: summary, error: summaryError } = useAsync(
    () => getVehicleSummary(), [], null, SUMMARY_REFRESH_MS);

  function register(next: RegisterPrefill) {
    setPrefill(next);
    setTab('register');
  }

  /** The register saved, so the alert that sent the guard here is dealt with.
   *  Not before: closing the form must leave the alert waiting. A dismissal
   *  that raced another screen comes back 409, which is not an error here. */
  async function saved(passId: string | undefined) {
    toast.show(t('v2.plates.regSaved'));
    if (!passId) return;
    try {
      await dismissVehicleAlert(passId, true);
    } catch {
      // Already cleared elsewhere, or the engine refused: the alerts strip
      // shows what is actually still waiting when the Live tab is next open.
    }
  }

  return (
    <div className="v2-pl">
      <PageHead title={t('v2.plates.title')} lead={t('v2.plates.lead')} />

      <div style={{ alignSelf: 'flex-start' }}>
        <Segmented<Tab>
          tabs
          label={t('v2.plates.title')}
          value={tab}
          onChange={setTab}
          options={[
            { value: 'live', label: t('v2.plates.tabLive') },
            { value: 'movements', label: t('v2.plates.tabMoves') },
            { value: 'register', label: t('v2.plates.tabRegister') },
          ]}
        />
      </div>

      {/* Why plates are not being read, in the engine's own words. A summary
          request that threw must not leave dashes on screen: a dash means
          "the engine declined to claim a number", and a failed fetch means
          "we do not know whether it would have". */}
      <DataNotice capability={capability} />
      <LoadError error={summaryError} />

      {tab === 'live' && (
        <VehicleLive
          isAdmin={isAdmin}
          // The notice above already says why in the engine's words; the
          // same sentence again under the tiles would only repeat it.
          summary={summary && capability?.state !== 'live' && capability?.reason === summary.reason
            ? { ...summary, reason: null }
            : summary}
          onRegister={register}
        />
      )}

      {tab === 'register' && (
        <VehicleRegisterTab
          isAdmin={isAdmin}
          prefill={prefill}
          onPrefillUsed={() => setPrefill(null)}
          onSaved={(passId) => { void saved(passId); }}
        />
      )}

      {tab === 'movements' && (
        <VehicleMovementsTab isAdmin={isAdmin} summary={summary} />
      )}
    </div>
  );
}
