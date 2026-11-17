import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import type { AttentionItem, Tone } from '@/types';

/** The tag pill's modifier: good has none, anything unknown reads neutral. */
function tagClass(tone: Tone): string {
  if (tone === 'good') return 'ptag';
  if (tone === 'warn') return 'ptag ptag--warn';
  if (tone === 'bad') return 'ptag ptag--bad';
  return 'ptag ptag--neutral';
}

/** The console's bell, as a screen of its own (spec 015, P13-FR-045;
 *  spec 030, P14-FR-937: alerts only).
 *
 *  Being on this screen is what "opening the bell" means on the phone: while
 *  it is mounted, every open item counts as seen, and anything that arrives is
 *  seen as it arrives - the same rule, from the same hook, as the console's
 *  dropdown. So the number on either app's bell clears the same way.
 *
 *  Each item opens the exact thing it is about. Acknowledging stays on Home
 *  and on the pages, where it is audited - as on the console, this list only
 *  lists and opens.
 *
 *  The "Messages sent" delivery log used to sit here. It moved to
 *  Settings > What was sent; this screen lists alerts and nothing else. */
export function Alerts() {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const { feed, line, capability, items, newGroup, seenGroup } = useAlertFeed(true);

  function go(item: AttentionItem) {
    navigate(item.link, { state: { autoRun: true } });
  }

  return (
    <>
      {/* The feed's own state, only when it is not simply a list: checking,
          off, failed or engine down - never an all-clear - and demo data. */}
      {(feed !== 'ready' || capability?.state === 'demo') && (
      <div className="card stack" role="status" style={{ gap: 6 }}>
        <div className="hstack" style={{ color: line.color, fontWeight: 700 }}>
          {line.glyph && <span className="glyph" style={{ background: line.color }}>{line.glyph}</span>}
          {line.title}
        </div>
        {feed === 'off' && (
          <>
            <div className="note">{t('bell.offLead')}</div>
            {/* The engine's own reason, in full: a list that is not running
                must say why. */}
            {capability?.reason && <div className="note">{capability.reason}</div>}
          </>
        )}
        {feed === 'ready' && capability?.state === 'demo' && (
          <div className="note" style={{ color: 'var(--am)' }}>{t('state.demoData')}</div>
        )}
      </div>
      )}

      {feed === 'ready' && items.length === 0 && (
        <div className="pnone">{t('v2.phone.noAlerts')}</div>
      )}

      {items.length > 0 && newGroup.length > 0 && (
        <Group label={t('bell.groupNew')} items={newGroup} seen={false} onOpen={go} />
      )}
      {items.length > 0 && seenGroup.length > 0 && (
        <Group label={t('bell.groupSeen')} items={seenGroup} seen onOpen={go} />
      )}
    </>
  );
}

function Group({ label, items, seen, onOpen }: {
  label: string;
  items: AttentionItem[];
  seen: boolean;
  onOpen: (item: AttentionItem) => void;
}) {
  return (
    <section className="stack" role="group" aria-label={label}>
      <div className="sechead">
        <span className="sechead__title" aria-hidden="true">{label}</span>
      </div>
      {items.map((item) => {
        // `said` is what happened without the time; `sub` carries the time
        // too, so it is used only when the time is not shown beside the tag.
        const sub = item.time ? item.said : (item.said || item.sub);
        return (
          <button
            key={item.id}
            type="button"
            className={seen ? 'palert palert--seen' : 'palert'}
            onClick={() => onOpen(item)}
          >
            <span className="palert__top">
              <span className={tagClass(item.tone)}>{item.kind}</span>
              {item.time && <span className="palert__time">{item.time}</span>}
            </span>
            <span className="palert__title">{item.title}</span>
            {sub && <span className="palert__sub">{sub}</span>}
          </button>
        );
      })}
    </section>
  );
}
