import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useSiteLink } from '@/app/useConnection';
import { formatTime } from '@/services/format';

/** Said at the top of every signed-in page while the site cannot be reached
 *  (spec 020, T039; P10-FR-112, -122). It appears after five seconds with no
 *  answer and goes with the next one. The time is the last answer's, in the
 *  site's own clock; with no answer ever, or no site clock yet, no time is
 *  given rather than a guess. An identity mismatch has its own sentence and is
 *  never called "offline": something answered, just not the site. */
export function SiteLinkBanner() {
  const { language, t } = useLanguage();
  const { site } = useSite();
  const link = useSiteLink();
  if (link.state === 'ok') return null;

  let text: string;
  let note: string | null = null;
  if (link.state === 'mismatch') {
    text = t('v2.remote.mismatch');
  } else {
    note = t('v2.remote.offlineNote');
    text = link.lastAnswerAt && site
      ? t('v2.remote.offlineSince', {
          time: formatTime({ utc: link.lastAnswerAt, tzOffsetMinutes: site.tzOffsetMinutes }, language),
        })
      : t('v2.remote.offlineNoTime');
  }

  return (
    <div
      role="status"
      style={{
        padding: '10px 14px', background: 'var(--rd-bg)', color: 'var(--rd)',
        fontSize: 13.5, lineHeight: 1.45, fontWeight: 600,
      }}
    >
      {text}
      {note && <span style={{ fontWeight: 400 }}>{` · ${note}`}</span>}
    </div>
  );
}
