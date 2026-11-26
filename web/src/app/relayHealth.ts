/** The relay row on System Health (spec 020, T038): words only, from what the
 *  engine said. Returns null when it said nothing (an older engine), so the
 *  page draws nothing rather than a zero. The traffic line always carries its
 *  units and is left out when the site has not set remote access up. */

import type { Language } from '@/i18n';
import type { Translate } from '@/app/LanguageContext';
import { formatTime } from '@/services/format';
import type { RemoteHealth } from '@/types';

export interface RelayRow {
  tone: 'good' | 'bad' | 'neutral';
  state: string;
  /** Why it is not connected; null when it is, or when it is not set up. */
  reason: string | null;
  checked: string | null;
  traffic: string | null;
}

// Decimal units: the budget is set in MB of 1,000,000 bytes (engine.yaml),
// and zrok counts its 5 GB the same way.
const GB = 1_000_000_000;
const MB = 1_000_000;

/** "120 MB" under a gigabyte, "1.2 GB" from there. */
function size(t: Translate, language: Language, bytes: number): string {
  const locale = language === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB';
  if (bytes >= GB) {
    return t('v2.remote.gb', { n: (bytes / GB).toLocaleString(locale, { maximumFractionDigits: 1 }) });
  }
  return t('v2.remote.mb', { n: Math.round(bytes / MB).toLocaleString(locale) });
}

export function relayRow(
  t: Translate, language: Language, remote: RemoteHealth | undefined | null,
): RelayRow | null {
  if (!remote) return null;
  const tone = remote.state === 'connected' ? 'good' : remote.state === 'not_connected' ? 'bad' : 'neutral';
  const state = t(
    remote.state === 'connected' ? 'v2.remote.stateConnected'
      : remote.state === 'not_connected' ? 'v2.remote.stateNotConnected'
        : 'v2.remote.stateNotSetUp',
  );
  const reason = remote.state === 'not_connected' ? remote.reason ?? t('v2.remote.noReason') : null;
  const checked = remote.checkedAt && remote.state !== 'not_set_up'
    ? t('v2.remote.checkedAt', { time: formatTime(remote.checkedAt, language) })
    : null;
  let traffic: string | null = null;
  if (remote.state !== 'not_set_up' && Number.isFinite(remote.bytesToday) && remote.bytesToday >= 0) {
    traffic = Number.isFinite(remote.budgetBytes) && remote.budgetBytes > 0
      ? t('v2.remote.trafficToday', {
          used: size(t, language, remote.bytesToday), budget: size(t, language, remote.budgetBytes),
        })
      : t('v2.remote.trafficUsedToday', { used: size(t, language, remote.bytesToday) });
  }
  return { tone, state, reason, checked, traffic };
}
