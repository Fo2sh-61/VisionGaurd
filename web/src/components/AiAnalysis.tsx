import { useState } from 'react';
import { Card, Empty, LoadError } from '@/components/ui';
import { analysisView, type RateRow } from '@/app/healthView';
import { useAccount } from '@/app/AuthContext';
import { settingId } from '@/app/settingsIndex';
import { useCameras } from '@/app/CameraContext';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { editCamera, getCameraSources, getSystemHealth } from '@/services/api';

/** Settings › AI analysis: how much the person detector is asked to do, and
 *  the rate each camera is analysed at (design, 23 Nov 2026). A rate change is
 *  a real edit of that camera, saved by the engine before it is shown. */
export function AiAnalysis() {
  const { language, t } = useLanguage();
  const toast = useToast();
  const admin = useAccount().role === 'admin';
  const { refresh: refreshRoster } = useCameras();
  const sources = useAsync(() => (admin ? getCameraSources() : Promise.resolve([])), [admin], [], 10_000);
  const health = useAsync(
    () => (admin ? getSystemHealth(language) : Promise.resolve(null)),
    [language, admin], null, 10_000);
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  if (!admin) {
    return <Card><Empty>{t('v2.health.sourcesAdminOnly')}</Empty></Card>;
  }

  const view = analysisView(t, health.data, sources.data);
  const n = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');

  async function setRate(row: { id: string; name: string }, fps: number) {
    if (busy) return;
    setBusy(row.id);
    setFailed(null);
    try {
      await editCamera(row.id, { fps });
      sources.reload();
      refreshRoster();
      toast.show(t('v2.health.rateSaved', { name: row.name, r: n(fps) }));
    } catch (error) {
      setFailed(t('v2.health.rateFailed', {
        reason: error instanceof Error ? error.message : t('common.engineRefused'),
      }));
    } finally {
      setBusy(null);
    }
  }

  const rateRow = (r: RateRow) => (
    <div key={r.id} className="st-row">
      <div className="st-row__text">
        <div className="st-row__l">{r.name}</div>
        {r.sub && <div className="st-row__s">{r.sub}</div>}
      </div>
      <div className="st-seg" role="group" aria-label={r.name}>
        {r.options.map((o) => (
          <button
            key={o}
            type="button"
            aria-pressed={r.fps === o}
            disabled={busy !== null}
            onClick={() => { if (r.fps !== o) void setRate(r, o); }}
          >
            {t('v2.health.rateOpt', { r: n(o) })}
          </button>
        ))}
      </div>
      <span className="st-frames">{r.counted ? t('v2.health.framesPerSec', { n: n(r.fps) }) : '—'}</span>
    </div>
  );

  return (
    <>
      <LoadError error={sources.error} onRetry={sources.reload} />
      {failed && <div role="alert" className="lk-notice">{failed}</div>}
      <div id={settingId('section-ai')}><Card>
        <div className="st-card__head" data-tone={view.tone}>
          <span className="st-card__t">{t('v2.health.aiCountT')}</span>
          <span className="hx-chip">{view.status}</span>
        </div>
        <div className="st-card__s" style={{ marginBottom: 14 }}>
          {view.capacity != null
            ? t('v2.health.aiLead', { c: n(view.capacity) })
            : t('v2.health.aiLeadUnmeasured')}
        </div>
        {view.people.length === 0 ? (
          <Empty>{t('v2.health.aiNone')}</Empty>
        ) : (
          <>
            <div className="st-load">
              <span>
                {view.capacity != null
                  ? t('v2.health.aiLoad', { l: n(view.load), c: n(view.capacity) })
                  : t('v2.health.aiAsked', { l: n(view.load) })}
              </span>
              <span>{view.percent != null ? `${n(view.percent)}%` : ''}</span>
            </div>
            {view.percent != null && (
              <div className="st-load__track" data-tone={view.tone}>
                <div className="st-load__fill" style={{ width: `${Math.min(view.percent, 100)}%`, background: 'var(--hx-fg)' }} />
              </div>
            )}
            {view.suggest && (
              <div className="st-sug">
                <div>
                  <div style={{ fontWeight: 700, fontSize: 14 }}>
                    {t('v2.health.aiSugT', { name: view.suggest.name, r: n(view.suggest.to) })}
                  </div>
                  <div style={{ fontSize: 13, color: 'var(--tx2)' }}>{t('v2.health.aiSugS')}</div>
                </div>
                <button
                  type="button"
                  className="st-primary"
                  disabled={busy !== null}
                  onClick={() => view.suggest && void setRate(view.suggest, view.suggest.to)}
                >
                  {t('v2.health.apply')}
                </button>
              </div>
            )}
            {view.people.map(rateRow)}
          </>
        )}
      </Card></div>
      {view.others.length > 0 && (
        <Card>
          <div className="st-card__t">{t('v2.health.aiOtherT')}</div>
          <div className="st-card__s">{t('v2.health.aiOtherS')}</div>
          {view.others.map(rateRow)}
        </Card>
      )}
    </>
  );
}
