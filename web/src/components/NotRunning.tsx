import { useLanguage } from '@/app/LanguageContext';
import { PageHead } from '@/components/v2/PageHead';

/** A page of the nursery console whose part is not built yet (spec 038).
 *
 *  It says so plainly and draws nothing else: no numbers, no sample rows, no
 *  button that does nothing (AGENTS.md rule 4). The title and the one-line lead
 *  are the design's; the card is the design's "feature not running" card. */

export type NotRunningPage = 'rooms' | 'incidents' | 'pickup' | 'insights';

export function NotRunning({ page }: { page: NotRunningPage }) {
  const { t } = useLanguage();
  const title = {
    rooms: t('v2.nursery.rooms.title'),
    incidents: t('v2.nursery.incidents.title'),
    pickup: t('v2.nursery.pickup.title'),
    insights: t('v2.nursery.insights.title'),
  }[page];
  const lead = {
    rooms: t('v2.nursery.rooms.lead'),
    incidents: t('v2.nursery.incidents.lead'),
    pickup: t('v2.nursery.pickup.lead'),
    insights: t('v2.nursery.insights.lead'),
  }[page];
  const message = {
    rooms: t('v2.nursery.rooms.notRunning'),
    incidents: t('v2.nursery.incidents.notRunning'),
    pickup: t('v2.nursery.pickup.notRunning'),
    insights: t('v2.nursery.insights.notRunning'),
  }[page];
  // Only Pickup log has a reason of its own; the others say just the one line.
  const reason = page === 'pickup' ? t('v2.nursery.pickup.reason') : null;

  return (
    <div className="page" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHead title={title} lead={lead} />
      <div
        role="status"
        style={{
          background: 'var(--card)', borderRadius: 14, boxShadow: 'var(--sh)',
          padding: '40px 24px', textAlign: 'center', fontSize: 15, color: 'var(--tx2)',
          display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8,
        }}
      >
        <div style={{ maxWidth: 460, fontWeight: 600, color: 'var(--tx)' }}>{message}</div>
        {reason && <div style={{ maxWidth: 460, fontSize: 13.5 }}>{reason}</div>}
      </div>
    </div>
  );
}
