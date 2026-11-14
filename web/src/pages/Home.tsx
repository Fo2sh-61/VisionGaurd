import { useState, type KeyboardEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCameras } from '@/app/CameraContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { NAV, pathFor } from '@/app/navigation';
import { usePlaces } from '@/app/useOptions';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { useAsync } from '@/app/useAsync';
import { useAttention } from '@/app/useAttention';
import { useCameraBoard } from '@/app/useCameraBoard';
import { overlayFor } from '@/components/cameras/CameraView';
import { tileFeature } from '@/components/cameras/board';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { Plate } from '@/components/Plate';
import { ask } from '@/services/ask';
import { SUGGESTED_QUESTIONS } from '@/services/content';
import { formatCount, formatEventTime } from '@/services/format';
import { getAttendanceToday, getGatesToday, getPopulationNow } from '@/services/homeSummary';
import type { MessageKey } from '@/i18n';
import type { Camera } from '@/types';

/** Good morning until noon, afternoon until 6pm, evening after. */
function greetingKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.greetingMorning';
  if (hour < 18) return 'v2.home.greetingAfternoon';
  return 'v2.home.greetingEvening';
}

/** The name of the screen a route opens, for the "Opened X" toast. */
function screenName(to: string): MessageKey | null {
  const path = to.split(/[?#]/)[0];
  const entry = NAV.find((n) => path === n.path || path.startsWith(`${n.path}/`));
  return entry ? (`nav.${entry.id}.label` as MessageKey) : null;
}

/** Cameras that watch a zone first (they carry the entry animation), then the
 *  rest that are up, then the ones that are down. The strip draws the first
 *  four; its "up of total" counts them all. */
function stripOrder(cameras: Camera[]): Camera[] {
  const rank = (c: Camera) => (c.offline ? 2 : c.zone ? 0 : 1);
  return [...cameras].sort((a, b) => rank(a) - rank(b));
}

export function Home() {
  const t = useT();
  const account = useAccount();
  const navigate = useNavigate();
  const toast = useToast();
  const [question, setQuestion] = useState('');
  const [note, setNote] = useState('');
  const isAdmin = account.role === 'admin';
  const firstName = account.name.split(' ')[0];

  async function submit(text: string) {
    // An empty box does nothing, as in the design.
    if (!text.trim()) return;
    setNote(t('ask.asking'));
    const outcome = await ask(text, account.role);
    if (outcome.kind === 'route') {
      setNote('');
      const screen = screenName(outcome.to);
      if (screen) toast.show(t('v2.home.opened', { screen: t(screen) }));
      // The whole path, parameters included, so the page opens with the
      // question already answered.
      navigate(outcome.to, { state: { autoRun: true } });
    } else if (outcome.kind === 'note') {
      // The engine's own reason (administrators only, nothing matched, engine
      // unreachable) stays on the page where it can be read in full.
      // The design flashes it as a toast; the sentence also stays here,
      // where it can be read after the toast has gone.
      const sentence = t(outcome.message, outcome.args);
      setNote(sentence);
      toast.show(sentence, 'warn');
    } else {
      setNote('');
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') void submit(question);
  }

  return (
    <div className="hm">
      <div className="hm__ask">
        <div>
          <h1 className="hm__title">
            {t(greetingKey(new Date().getHours()), { name: firstName })}
          </h1>
          <div className="hm__lead">{t('v2.home.lead')}</div>
        </div>
        <div className="hm__row">
          <input
            className="hm__input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder={t('home.askPlaceholder')}
            aria-label={t('home.askLabel')}
          />
          <button type="button" className="hm__go" onClick={() => void submit(question)}>
            {t('home.ask')}
          </button>
        </div>
        {note && <div className="hm__note" role="status">{note}</div>}
        <div className="hm__chips">
          {SUGGESTED_QUESTIONS.filter((q) => q !== 'ask.q.absent' || isAdmin).map((q) => (
            <button
              type="button"
              className="hm__chip"
              key={q}
              onClick={() => {
                // The list holds keys; the ask bar takes words.
                setQuestion(t(q));
                void submit(t(q));
              }}
            >
              {t(q)}
            </button>
          ))}
        </div>
      </div>

      <div className="hm__cards">
        {isAdmin && <AttendanceCard />}
        <PopulationCard />
        <PlatesCard />
      </div>

      <CameraStrip />
      <Attention />
    </div>
  );
}

function CardHead({ name }: { name: string }) {
  const t = useT();
  return (
    <div className="hm__cardhead">
      <span>{name}</span>
      <span>{t('v2.home.open')}</span>
    </div>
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
        <div className="hm__sub">{day.error ? t('home.card.unavailable') : t('v2.home.loading')}</div>
      ) : data.kind === 'unavailable' ? (
        <div className="hm__sub">
          {t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody')}
        </div>
      ) : (
        <>
          <div className="hm__big">
            <b>{formatCount(data.present, language)}</b>
            <span>{t('v2.home.inToday', { expected: formatCount(data.expected, language) })}</span>
          </div>
          <div className="hm__bar" aria-hidden="true">
            <i style={{ width: `${((data.present - data.late) / data.expected) * 100}%` }} />
            <i style={{ width: `${(data.late / data.expected) * 100}%` }} />
          </div>
          <div className="hm__facts">
            <span className="hm__red">
              {t('v2.home.notArrived', { count: formatCount(data.absent, language) })}
            </span>
            <span className="hm__amber">
              {t('v2.home.late', { count: formatCount(data.late, language) })}
            </span>
          </div>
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
        <div className="hm__sub">{now.error ? t('home.card.unavailable') : t('v2.home.loading')}</div>
      ) : data.kind === 'unavailable' ? (
        <div className="hm__sub">{t('v2.home.noCounting')}</div>
      ) : (
        <>
          <div className="hm__big">
            <b>{formatCount(data.total, language)}</b>
            <span>{t('v2.home.onSite')}</span>
          </div>
          {data.hours.length >= 2 && <Sparkline values={data.hours} />}
          {data.busiest && (
            <div className="hm__facts">
              <span className="hm__amber">
                {data.busiest.pct !== null
                  ? t('v2.home.busiestPct', {
                    area: data.busiest.name, pct: formatCount(data.busiest.pct, language),
                  })
                  : t('v2.home.busiestCount', {
                    area: data.busiest.name, count: formatCount(data.busiest.count, language),
                  })}
              </span>
            </div>
          )}
          {/* Added across cameras, and rooms nobody counts are left out:
              the total says so rather than pass as a site total. */}
          <div className="hm__sub">{t('home.card.populationSub')}</div>
          {data.notCounted.length > 0 && (
            <div className="hm__sub">
              {t('v2.home.notCounted', { areas: data.notCounted.join(', ') })}
            </div>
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
        <div className="hm__sub">{gates.error ? t('home.card.unavailable') : t('v2.home.loading')}</div>
      ) : (
        <>
          {data.entered !== null ? (
            <div className="hm__big">
              <b>{formatCount(data.entered, language)}</b>
              <span>{t('v2.home.carsToday')}</span>
            </div>
          ) : (
            // Absent, never zero: the engine says why it is not counting.
            <div className="hm__sub">{data.reason ?? t('v2.home.noPlates')}</div>
          )}
          {data.last ? (
            <div className="hm__plate">
              <Plate display={data.last.plateDisplay} compact />
              {t('v2.home.lastRead', { time: formatEventTime(data.last.at, language) })}
            </div>
          ) : (
            <div className="hm__sub">{t('home.card.noPlate')}</div>
          )}
          {data.entered !== null && data.unknown !== null && data.blacklist !== null && (
            <div className="hm__facts">
              <span className="hm__amber">
                {t('v2.home.unknownPlates', { count: formatCount(data.unknown, language) })}
              </span>
              <span className="hm__red">
                {t('v2.home.blacklisted', { count: formatCount(data.blacklist, language) })}
              </span>
            </div>
          )}
        </>
      )}
    </button>
  );
}

/** Four cameras as live tiles. A camera that watches a zone shows the zone
 *  and the entry animation (CameraTile decides). Tiles open the full-screen
 *  camera; "All cameras" opens the Cameras page. */
function CameraStrip() {
  const { cameras } = useCameras();
  // Home has no feature of its own, so each tile draws its camera's main
  // feature's boxes, exactly as the Cameras page would (rule 3). No names.
  const board = useCameraBoard();
  const admin = useAccount().role === 'admin';
  const overlayOf = (camera: Camera) => {
    const entry = board.entries.find((e) => e.id === camera.id);
    return overlayFor(entry ? tileFeature(entry, 'all') : null, admin) ?? undefined;
  };
  return <LiveStrip cameras={stripOrder(cameras)} overlayOf={overlayOf} />;
}

/** The feed, only when it can be vouched for. An empty list from a feed that
 *  is not running is not an all-clear, so in every other state this says what
 *  it cannot know (the same rule as the sidebar and the bell). */
function Attention() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  // One list: the feed that decides "ready" also supplies the items. An item
  // acknowledged here leaves at once, so the count and the all-clear follow
  // the list rather than the next poll.
  const { feed, line, items: feedItems } = useAlertFeed(false);
  const { acknowledge } = useAttention();
  const [gone, setGone] = useState<string[]>([]);
  const items = feedItems.filter((i) => !gone.includes(i.id));
  const ready = feed === 'ready';

  return (
    <div className="hm__attn">
      <div className="hm__attnhead">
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
        <div className={`hm__empty${feed === 'down' ? ' hm__empty--bad' : feed === 'checking' ? '' : ' hm__empty--warn'}`}>
          {line.title}
        </div>
      ) : items.length === 0 ? (
        <div className="hm__empty">✓ {t('v2.home.attnNone')}</div>
      ) : (
        <div className="hm__alerts">
          {items.map((item) => (
            <div className="hm__alert" key={item.id}>
              {/* The item itself, not just its page: the same link the alert
                  bell opens. */}
              <button
                type="button"
                className="hm__open"
                onClick={() => navigate(item.link, { state: { autoRun: true } })}
              >
                <span className="hm__tagrow">
                  <span className={`hm__tag hm__tag--${item.tone}`}>{item.kind}</span>
                  {item.time && <span className="hm__time">{item.time}</span>}
                </span>
                <span className="hm__atitle">{item.title}</span>
                {item.said && <span className="hm__asub">{item.said}</span>}
              </button>
              <span className="hm__actions">
                <button
                  type="button"
                  onClick={() => navigate(item.link, { state: { autoRun: true } })}
                >
                  {item.action}{' '}
                  <span className="mirror-rtl" aria-hidden="true">→</span>
                </button>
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
    </div>
  );
}
