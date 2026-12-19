import type { ReactNode } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { settingId, type SectionKey } from '@/app/settingsIndex';
import { Badge, LoadError } from '@/components/ui';
import { getRemoteLink } from '@/services/api';
import type { RemoteLink } from '@/services/wire';

/*  Parts of the Settings page that System health also draws now (the Remote
 *  access card moved there), kept in one place. */

/** One whole-width card with the design's title and lead. */
export function Section({ title, lead, children, id, anchor }: {
  title: string; lead?: string; children: ReactNode; id?: string; anchor?: SectionKey;
}) {
  return (
    <div id={id}>
      <section className="pcard set-card" id={anchor && settingId(anchor)}>
        <div className="set-title">{title}</div>
        {lead && <div className="set-lead">{lead}</div>}
        {children}
      </section>
    </div>
  );
}

/** Settings > Remote access (spec 020): the two links that open this site from
 *  outside, through the relay, and the site's fingerprint. Says plainly why
 *  when there is nothing to show; never invents a link. */
export function RemoteAccessCard() {
  const { t } = useLanguage();
  const toast = useToast();
  const link = useAsync<RemoteLink | null>(() => getRemoteLink(), [], null);

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast.show(t('v2.remote.copied'));
    } catch {
      toast.show(t('v2.remote.copyFailed'));
    }
  }

  const data = link.data;
  const row = (label: string, value: string | null) => (
    <div className="set-line set-line--stack">
      <div className="set-line__text">
        <div className="set-name">{label}</div>
        <div className="set-sub ns-mono" dir="ltr">{value}</div>
      </div>
      {value && (
        <button type="button" className="chip-btn chip-btn--off ns-copy" onClick={() => void copy(value)}>
          {t('v2.remote.copy')}
        </button>
      )}
    </div>
  );

  return (
    <section className="pcard set-card" id={settingId('section-remote')}>
      <div className="set-title">{t('v2.remote.cardTitle')}</div>
      <div className="set-lead">{t('v2.remote.cardLead')}</div>
      <LoadError error={link.error} onRetry={link.reload} />
      {link.loading && !data && !link.error && (
        <div className="set-sub">{t('v2.remote.loading')}</div>
      )}
      {data && !data.configured && (
        <div className="ns-why">
          <Badge tone="warn" glyph="!">{t('v2.remote.notSetUp')}</Badge>
          <span>{data.reason ?? t('v2.remote.noReason')}</span>
        </div>
      )}
      {data && data.configured && (
        <>
          {row(t('v2.remote.phoneLink'), data.phone)}
          {row(t('v2.remote.consoleLink'), data.console)}
          <div className="set-line set-line--stack">
            <div className="set-line__text">
              <div className="set-name">{t('v2.remote.fingerprint')}</div>
              <div className="set-sub ns-mono" dir="ltr">{data.fingerprint}</div>
              <div className="set-sub">{t('v2.remote.fingerprintNote')}</div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
