import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { refreshUsage, useAskChat } from '@/app/askChat';
import { askMeter } from '@/app/askWords';
import { pathFor } from '@/app/navigation';
import { usePlaces } from '@/app/useOptions';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { type AlertFeed, useAlertFeed } from '@/app/useAlertFeed';
import { useAsync } from '@/app/useAsync';
import { useAttention } from '@/app/useAttention';
import { Plate } from '@/components/Plate';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { formatCount, formatEventTime } from '@/services/format';
import { NoCamerasYet, useNoCameras } from '@/components/NoCamerasYet';
import { getAttendanceToday, getGatesToday, getPopulationNow } from '@/services/homeSummary';
import type { MessageKey } from '@/i18n';

/** Home, in the phone design's order (spec 030, P14-FR-930..934): the
 *  greeting, the live cameras to swipe through, the card that opens Ask,
 *  today's figures, and what needs attention at the bottom. The owner chose
 *  this order on 16 Nov 2026; it replaces spec 015's attention-first Home.
 *
 *  What each part says is the console's Home (`web/src/pages/Home.tsx`): the
 *  same figures from the same calls (`services/homeSummary`, shared), the same
 *  attention feed, the same "unavailable, never zero" rules. The phone only
 *  arranges them for a thumb.
 *
 *  Honesty rules this screen keeps:
 *  - "Nothing needs attention" appears only when the feed answered and is
 *    empty. Checking, off, failed and engine-down each say so.
 *  - A card whose call failed says "Unavailable right now", never a 0.
 *  - A strip tile shows only what the engine read on that camera; a camera
 *    with no signal says how long ago its last picture came, and a reading
 *    the engine has not measured is left out. When the engine stops
 *    answering, the strip says so and the tiles claim no state at all. */

/** Good morning until noon, afternoon until 6pm, evening after. */
function greetingKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.greetingMorning';
  if (hour < 18) return 'v2.home.greetingAfternoon';
  return 'v2.home.greetingEvening';
}

/** "Here is the site this morning", with the same hours as the greeting. */
function leadKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.leadMorning';
  if (hour < 18) return 'v2.home.leadAfternoon';
  return 'v2.home.leadEvening';
}

export function Home() {
  const t = useT();
  const account = useAccount();
  const isAdmin = account.role === 'admin';
  const firstName = account.name.split(' ')[0];
  const hour = new Date().getHours();
  // One feed for "Needs your attention" and the bell, polled once.
  const alerts = useAlertFeed(false);
  // Car plates is a Pro feature: the card goes when the plan does not run it
  // (an unknown plan hides nothing). Ask goes when the owner switches it off.
  const { runs, askOn } = useLicence();
  const noCameras = useNoCameras();

  return (
    <div className="hm">
      <div>
        <h1 className="hm__title">{t(greetingKey(hour), { name: firstName })}</h1>
        <div className="hm__lead">{t(leadKey(hour))}</div>
      </div>

      {noCameras && <NoCamerasYet />}
      <LiveStrip />
      {askOn && <AskCard />}

      <div className="hm__cards">
        {isAdmin && <AttendanceCard />}
        <PopulationCard />
        {runs('vehicles') && <PlatesCard />}
      </div>

      <Attention alerts={alerts} />
    </div>
  );
}

/* --------------------------------------------------------------- Ask card */

/** A closed card that opens Ask full screen. It looks like a text box, so
 *  tapping it brings the keyboard up. Gold ring for an unlimited plan, plain
 *  for Free, and on Free the engine's allowance meter. */
function AskCard() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const chat = useAskChat();
  // The plan badge and the meter are the engine's: read them when Home opens.
  useEffect(() => { void refreshUsage(); }, []);
  const meter = askMeter(chat.usage);
  const fmt = (n: number) => formatCount(n, language);
  const leftLine = t('v2.home.askLeft', { n: fmt(meter.left), m: fmt(meter.allowance) });

  return (
    <button
      type="button"
      className={`paskcard vg-ask-ring${meter.plan === 'unlimited' ? ' paskcard--pro' : ''}`}
      onClick={() => navigate('/ask', { state: { focus: true } })}
    >
      <span className="paskcard__in">
        <span className="paskcard__head">
          <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 30, height: 30 }} />
          <span className="paskcard__title">{t('v2.home.askTitle')}</span>
          {meter.plan && (
            <span className={`askplan askplan--${meter.plan}`}>
              {t(meter.plan === 'limited' ? 'v2.home.askLimited' : 'v2.home.askPremium')}
            </span>
          )}
        </span>
        <span className="paskcard__box">
          <span className="paskcard__ph">{t('v2.home.askPh')}</span>
          <span className="paskcard__go" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
            </svg>
          </span>
        </span>
        {meter.limited && (
          <span className="pmeter">
            <span className="pmeter__line">
              <span>{t('v2.home.askAllowance')}</span>
              <span>{leftLine}</span>
            </span>
            <span className={meter.low ? 'pmeter__bar pmeter__bar--low' : 'pmeter__bar'} aria-hidden="true">
              <i style={{ width: `${Math.round(meter.share * 100)}%` }} />
            </span>
          </span>
        )}
      </span>
    </button>
  );
}

/* --------------------------------------------------------- today's cards */

function CardHead({ name }: { name: string }) {
  const t = useT();
  return (
    <span className="hm__cardhead">
      <span>{name}</span>
      <span>{t('v2.home.open')}</span>
    </span>
  );
}

/** Each card asks for itself and fails alone: one call failing prints
 *  "Unavailable right now" on that card, never a 0 or an empty value. */
function AttendanceCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const today = useToday();
  const day = useAsync(() => getAttendanceToday(today), [today], null, 15_000);
  const data = day.data;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('attendance'))}>
      <CardHead name={t('nav.attendance.label')} />
      {data === null ? (
        <span className="hm__sub">{day.error ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : data.kind === 'unavailable' ? (
        <span className="hm__sub">
          {t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody')}
        </span>
      ) : (
        <>
          <span className="hm__big">
            <b>{formatCount(data.present, language)}</b>
            <span>{t('v2.home.inToday', { expected: formatCount(data.expected, language) })}</span>
          </span>
          <span className="hm__bar" aria-hidden="true">
            <i style={{ width: `${((data.present - data.late) / data.expected) * 100}%` }} />
            <i style={{ width: `${(data.late / data.expected) * 100}%` }} />
          </span>
          <span className="hm__facts">
            <span className="hm__red">{t('v2.home.notArrived', { count: formatCount(data.absent, language) })}</span>
            <span className="hm__amber">{t('v2.home.late', { count: formatCount(data.late, language) })}</span>
          </span>
        </>
      )}
    </button>
  );
}

function PopulationCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  // The site's first place is the whole site ("All"); the engine owns the name.
  const allPlaces = usePlaces()[0];
  const now = useAsync(
    async () => (allPlaces ? getPopulationNow(allPlaces) : null),
    [allPlaces], null, 15_000);
  const data = now.data;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('counting'))}>
      <CardHead name={t('nav.counting.label')} />
      {data === null ? (
        <span className="hm__sub">{now.error ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : data.kind === 'unavailable' ? (
        <span className="hm__sub">{t('v2.home.noCounting')}</span>
      ) : (
        <>
          <span className="hm__big">
            <b>{formatCount(data.total, language)}</b>
            <span>{t('v2.home.onSite')}</span>
          </span>
          {data.hours.length >= 2 && <Sparkline values={data.hours} />}
          {data.busiest && (
            <span className="hm__facts">
              <span className="hm__amber">
                {data.busiest.pct !== null
                  ? t('v2.home.busiestPct', { area: data.busiest.name, pct: formatCount(data.busiest.pct, language) })
                  : t('v2.home.busiestCount', { area: data.busiest.name, count: formatCount(data.busiest.count, language) })}
              </span>
            </span>
          )}
          {/* Added across cameras, and rooms nobody counts are left out: the
              total says so rather than pass as a site total (rule 5). */}
          <span className="hm__sub">{t('home.card.populationSub')}</span>
          {data.notCounted.length > 0 && (
            <span className="hm__sub">{t('v2.home.notCounted', { areas: data.notCounted.join(', ') })}</span>
          )}
        </>
      )}
    </button>
  );
}

/** Today's count by hour as a line, scaled to its own tallest hour. */
function Sparkline({ values }: { values: number[] }) {
  const top = Math.max(1, ...values);
  const step = 200 / (values.length - 1);
  const points = values
    .map((v, i) => `${(i * step).toFixed(1)},${(22 - (v / top) * 20).toFixed(1)}`)
    .join(' ');
  return (
    <svg className="hm__spark" viewBox="0 0 200 24" preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points} />
    </svg>
  );
}

function PlatesCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const gates = useAsync(getGatesToday, [], null, 15_000);
  const data = gates.data;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('vehicles'))}>
      <CardHead name={t('nav.vehicles.label')} />
      {data === null ? (
        <span className="hm__sub">{gates.error ? t('home.card.unavailable') : t('v2.home.loading')}</span>
      ) : (
        <>
          {data.entered !== null ? (
            <span className="hm__big">
              <b>{formatCount(data.entered, language)}</b>
              <span>{t('v2.home.carsToday')}</span>
            </span>
          ) : (
            // Absent, never zero: the engine says why it is not counting.
            <span className="hm__sub">{data.reason ?? t('v2.home.noPlates')}</span>
          )}
          {data.last ? (
            <span className="hm__plate">
              <Plate display={data.last.plateDisplay} compact />
              {t('v2.home.lastRead', { time: formatEventTime(data.last.at, language) })}
            </span>
          ) : (
            <span className="hm__sub">{t('home.card.noPlate')}</span>
          )}
          {data.entered !== null && data.unknown !== null && data.blacklist !== null && (
            <span className="hm__facts">
              <span className="hm__amber">{t('v2.home.unknownPlates', { count: formatCount(data.unknown, language) })}</span>
              <span className="hm__red">{t('v2.home.blacklisted', { count: formatCount(data.blacklist, language) })}</span>
            </span>
          )}
        </>
      )}
    </button>
  );
}

/* ------------------------------------------------------ needs attention */

/** The feed, only when it can be vouched for. An empty list from a feed that
 *  is not running is not an all-clear, so in every other state this says what
 *  it cannot know (the same rule as the bell). */
function Attention({ alerts }: { alerts: AlertFeed }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  const { feed, line, items: feedItems } = alerts;
  const { acknowledge } = useAttention();
  const noCameras = useNoCameras();
  // An item acknowledged here leaves at once, so the count and the all-clear
  // follow the list rather than the next poll.
  const [gone, setGone] = useState<string[]>([]);
  const items = feedItems.filter((i) => !gone.includes(i.id));
  const ready = feed === 'ready';

  return (
    <section className="hm__attn" aria-labelledby="home-attention">
      <div className="hm__attnhead" id="home-attention">
        {t('v2.home.attention')}
        {ready && (
          <>
            {' '}
            <span>
              · {items.length === 1
                ? t('v2.home.attnCountOne')
                : t('v2.home.attnCount', { count: formatCount(items.length, language) })}
            </span>
          </>
        )}
      </div>
      {!ready ? (
        <div
          className={`hm__empty${feed === 'down' ? ' hm__empty--bad' : feed === 'checking' ? '' : ' hm__empty--warn'}`}
          role="status"
        >
          {line.title}
        </div>
      ) : items.length === 0 ? (
        noCameras
          ? <div className="hm__empty">{t('v2.setup.noCamTitle')}</div>
          : <div className="hm__empty">✓ {t('v2.home.attnNone')}</div>
      ) : (
        <div className="hm__alerts">
          {items.map((item) => (
            <div className="hm__alert" key={item.id}>
              {/* The item itself, not just its page: the link the bell opens. */}
              <button
                type="button"
                className="hm__open"
                onClick={() => navigate(item.link, { state: { autoRun: true } })}
              >
                <span className="hm__tagrow">
                  <span className={`ptag ptag--${item.tone === 'good' ? 'good' : item.tone}`}>{item.kind}</span>
                  {item.time && <span className="hm__time">{item.time}</span>}
                </span>
                <span className="hm__atitle">{item.title}</span>
                {item.said && <span className="hm__asub">{item.said}</span>}
              </button>
              <span className="hm__actions">
                {item.consoleOnly ? (
                  <span className="hm__asub">{item.action}</span>
                ) : (
                  <button type="button" onClick={() => navigate(item.link, { state: { autoRun: true } })}>
                    {item.action} <span className="mirror-rtl" aria-hidden="true">→</span>
                  </button>
                )}
                {/* Takes the item off Home under the signed-in name. It changes
                    nothing else: a knife still waits for its verdict. */}
                <button
                  type="button"
                  onClick={() => void acknowledge(item.id).then((done) => {
                    if (done) {
                      setGone((g) => [...g, item.id]);
                      toast.show(t('home.acknowledged'));
                    }
                  })}
                >
                  {t('attention.acknowledge')}
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
