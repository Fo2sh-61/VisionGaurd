import { useToast } from '@/app/ToastContext';
import { useLanguage } from '@/app/LanguageContext';
import { useAsync } from '@/app/useAsync';
import { settingId } from '@/app/settingsIndex';
import { Badge, Card, LoadError } from '@/components/ui';
import { getRemoteLink } from '@/services/api';
import type { RemoteLink } from '@/services/wire';

/** Settings > Remote access (administrators, spec 020): the two links that open
 *  this site from outside, through the relay, and the site's fingerprint.
 *  Says plainly why when there is nothing to show; never invents a link. */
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
    <div className="st-row">
      <div className="st-row__text" style={{ minWidth: 0 }}>
        <div className="st-row__l">{label}</div>
        <div className="st-row__s" dir="ltr" style={{ wordBreak: 'break-all', userSelect: 'all' }}>{value}</div>
      </div>
      {value && (
        <button type="button" className="chip-btn chip-btn--off" onClick={() => void copy(value)}>
          {t('v2.remote.copy')}
        </button>
      )}
    </div>
  );

  return (
    <div id={settingId('section-remote')}><Card>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{t('v2.remote.cardTitle')}</div>
      <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 6px' }}>{t('v2.remote.cardLead')}</div>
      <LoadError error={link.error} onRetry={link.reload} />
      {link.loading && !data && !link.error && (
        <div style={{ fontSize: 13, color: 'var(--tx3)' }}>{t('v2.remote.loading')}</div>
      )}
      {data && !data.configured && (
        <div style={{ display: 'flex', gap: 10, alignItems: 'baseline', flexWrap: 'wrap', paddingTop: 6 }}>
          <Badge tone="warn" glyph="!">{t('v2.remote.notSetUp')}</Badge>
          <span style={{ fontSize: 13.5 }}>{data.reason ?? t('v2.remote.noReason')}</span>
        </div>
      )}
      {data && data.configured && (
        <>
          {row(t('v2.remote.phoneLink'), data.phone)}
          {row(t('v2.remote.consoleLink'), data.console)}
          <div className="st-row">
            <div className="st-row__text">
              <div className="st-row__l">{t('v2.remote.fingerprint')}</div>
              <div className="st-row__s" dir="ltr" style={{ fontFamily: 'ui-monospace, Consolas, monospace', wordBreak: 'break-all' }}>
                {data.fingerprint}
              </div>
              <div className="st-row__s">{t('v2.remote.fingerprintNote')}</div>
            </div>
          </div>
        </>
      )}
    </Card></div>
  );
}
