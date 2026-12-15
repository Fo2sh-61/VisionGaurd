import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCameras } from '@/app/CameraContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { pathFor } from '@/app/navigation';
import { useSite, useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { type AlertFeed, useAlertFeed } from '@/app/useAlertFeed';
import { useAsync } from '@/app/useAsync';
import { useAttention } from '@/app/useAttention';
import { useCameraBoard } from '@/app/useCameraBoard';
import { overlayFor } from '@/components/cameras/CameraView';
import { tileFeature } from '@/components/cameras/board';
import { AskPanel } from '@/components/v2/AskPanel';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { getBreaches, getSchoolProfile, getZoneCards } from '@/services/api';
import { formatCount, lateCutoffPassed } from '@/services/format';
import { insideSince } from '@/app/zonesView';
import { getAttendanceToday } from '@/services/homeSummary';
import type { MessageKey } from '@/i18n';
import type { Camera } from '@/types';

/** Good morning until noon, afternoon until 6pm, evening after. */
function greetingKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.greetingMorning';
  if (hour < 18) return 'v2.home.greetingAfternoon';
  return 'v2.home.greetingEvening';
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
  const { site, error: siteError } = useSite();
  // The wire role stays 'admin' / 'it'; the nursery calls them Manager and Teacher.
  const isManager = account.role === 'admin';
  const firstName = account.name.split(' ')[0];
  const hour = new Date().getHours();
  // One feed for both "Needs your attention" and Ask's brief, so the two can
  // never disagree and the engine is polled once.
  const alerts = useAlertFeed(false);
  // Ask is switched on and off only from the developer app.
  const { askOn } = useLicence();
  const nurseryName = site?.name?.trim() ?? '';

  return (
    <div className="hm">
      {siteError && (
        <div className="hm__down" role="status">
          <i aria-hidden="true" />
          {t('v2.home.down')}
        </div>
      )}

      <div>
        <h1 className="hm__title">{t(greetingKey(hour), { name: firstName })}</h1>
        <div className="hm__lead">
          {nurseryName ? t('v2.home.leadNursery', { name: nurseryName }) : t('v2.home.leadNoName')}
        </div>
      </div>

      <QualityStrip isManager={isManager} />
      <RoomsToday />

      <div className="hm__cards">
        {isManager ? <StaffCard /> : <DangerCard />}
        <NoticeCard name={t('v2.home.roomsCard')} />
        <NoticeCard name={t('v2.home.pickupCard')} />
      </div>

      <CameraStrip />
      <Attention alerts={alerts} />

      {askOn && (
        <AskPanel
          brief={alerts.items}
          briefReady={alerts.feed === 'ready'}
          briefLine={alerts.line.title}
        />
      )}
    </div>
  );
}

function CardHead({ name, open = true }: { name: string; open?: boolean }) {
  const t = useT();
  return (
    <div className="hm__cardhead">
      <span>{name}</span>
      {open && <span>{t('v2.home.open')}</span>}
    </div>
  );
}

/** The five measures. Only "Staff on time" has a source today (the staff
 *  register); the others say so plainly rather than show a number. A Teacher
 *  cannot read the register, so that tile makes no call for them. */
function QualityStrip({ isManager }: { isManager: boolean }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const today = useToday();
  const { site } = useSite();
  const profile = useAsync(
    async () => (isManager ? getSchoolProfile() : null), [isManager], null);
  const staff = useAsync(
    async () => (isManager ? getAttendanceToday(today, 'Staff') : null),
    [today, isManager], null, 15_000);
  const data = staff.data;
  const cutoff = profile.data?.lateCutoff ?? '';
  const cutoffPassed = lateCutoffPassed(cutoff, site?.tzOffsetMinutes ?? 0);

  let staffNumber = '—';
  let staffSub = t('v2.home.loading');
  if (!isManager) {
    staffSub = t('v2.home.qosManagerOnly');
  } else if (data !== null && data.kind === 'unavailable') {
    staffSub = t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody');
  } else if (data !== null && !cutoffPassed) {
    // Before the late cut-off nobody can be late yet; 0% would read as a failure.
    staffSub = cutoffPassed === false
      ? t('v2.home.qosStaffBefore', { time: cutoff })
      : t(profile.error ? 'home.card.unavailable' : 'v2.home.loading');
  } else if (data !== null) {
    const onTime = data.present - data.late;
    staffNumber = `${formatCount(Math.round((onTime / data.expected) * 100), language)}%`;
    staffSub = t('v2.home.qosStaffSub', {
      onTime: formatCount(onTime, language), expected: formatCount(data.expected, language),
    });
  } else if (staff.error) {
    staffSub = t('home.card.unavailable');
  }

  const tiles: { key: string; label: string; number: string; sub: string; tip?: string; open?: () => void }[] = [
    { key: 'sup', label: t('v2.home.qosSup'), number: '—', sub: t('v2.home.qosNeedsRooms') },
    { key: 'alone', label: t('v2.home.qosAlone'), number: '—', sub: t('v2.home.qosNeedsRooms') },
    {
      key: 'staff', label: t('v2.home.qosStaff'), number: staffNumber, sub: staffSub,
      tip: t('v2.home.qosStaffTip'),
      open: isManager ? () => navigate(pathFor('attendance')) : undefined,
    },
    { key: 'pick', label: t('v2.home.qosPickups'), number: '—', sub: t('v2.home.qosNeedsPickup') },
    { key: 'unk', label: t('v2.home.qosUnknown'), number: '—', sub: t('v2.home.qosNeedsPickup') },
  ];

  return (
    <div className="hm__qos">
      <div className="hm__qoshead">
        <b>{t('v2.home.qosTitle')}</b>
        <span>{t('v2.home.qosSub')}</span>
      </div>
      <div className="hm__qosgrid">
        {tiles.map((k) => {
          const inner = (
            <>
              <span className="hm__qoslabel">{k.label}</span>
              <span className="hm__qosnum">{k.number}</span>
              <span className="hm__qossub">{k.sub}</span>
            </>
          );
          return k.open ? (
            <button type="button" key={k.key} className="hm__kpi hm__kpi--link" title={k.tip} onClick={k.open}>
              {inner}
            </button>
          ) : (
            <div key={k.key} className="hm__kpi" title={k.tip}>{inner}</div>
          );
        })}
      </div>
    </div>
  );
}

/** Today across rooms. Room watching is not built yet, so this is the card
 *  and one plain notice: no rows, no take line, no legend. */
function RoomsToday() {
  const t = useT();
  return (
    <div className="hm__rooms">
      <div className="hm__roomshead">
        <b>{t('v2.home.roomsTitle')}</b>
      </div>
      <div className="hm__empty hm__empty--warn">{t('v2.home.roomsNone')}</div>
    </div>
  );
}

/** A card for a part that is not built yet: its name, and that it is not
 *  running. No number, no "of 6", no last pickup. */
function NoticeCard({ name }: { name: string }) {
  const t = useT();
  return (
    <div className="hm__card hm__card--static">
      <CardHead name={name} open={false} />
      <div className="hm__sub">{t('v2.home.notRunning')}</div>
    </div>
  );
}

/** Each card asks for itself and fails alone: one call failing prints
 *  "Unavailable right now" on that card, never a 0 or an empty value. */
function StaffCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const today = useToday();
  const day = useAsync(() => getAttendanceToday(today, 'Staff'), [today], null, 15_000);
  const data = day.data;
  const pct = (n: number, of: number) => `${(n / of) * 100}%`;

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('attendance'))}>
      <CardHead name={t('v2.home.staffToday')} />
      {data === null ? (
        <div className="hm__sub">{day.error ? t('home.card.unavailable') : t('v2.home.loading')}</div>
      ) : data.kind === 'unavailable' ? (
        <div className="hm__sub">
          {t(data.why === 'notRecorded' ? 'v2.home.attNotRecorded' : 'v2.home.attNobody')}
        </div>
      ) : (
        <>
          <div className="hm__big">
            <b>{formatCount(data.present - data.late, language)}</b>
            <span>{t('v2.home.staffOnTime', { expected: formatCount(data.expected, language) })}</span>
          </div>
          <div className="hm__bar" aria-hidden="true">
            <i style={{ width: pct(data.present - data.late, data.expected) }} />
            <i className="hm__bar--late" style={{ width: pct(data.late, data.expected) }} />
            <i className="hm__bar--absent" style={{ width: pct(data.absent, data.expected) }} />
            <i className="hm__bar--excused" style={{ width: pct(data.excused, data.expected) }} />
          </div>
          <div className="hm__facts">
            <span className="hm__amber">
              {t('v2.home.late', { count: formatCount(data.late, language) })}
            </span>
            <span className="hm__red">
              {t('v2.home.staffNotArrived', { count: formatCount(data.absent, language) })}
            </span>
            <span className="hm__grey">
              {t('v2.home.staffExcused', { count: formatCount(data.excused, language) })}
            </span>
          </div>
        </>
      )}
    </button>
  );
}

/** People inside a danger area right now, from the zones' own status. A zone
 *  whose camera or detector is not answering is not counted as empty: the
 *  card says how many could not be checked. */
function DangerCard() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const zones = useAsync(() => getZoneCards(language), [language], null, 15_000);
  const data = zones.data;
  const watched = (data ?? []).filter((z) => !z.deleted && (z.status === 'personInZone' || z.status === 'clear'));
  const blind = (data ?? []).filter((z) => !z.deleted && (z.status === 'cameraOffline' || z.status === 'detectorStopped'));
  const inside = watched.filter((z) => z.status === 'personInZone');
  const breaches = useAsync(() => getBreaches('today', language), [language], null, 15_000);
  const since = inside.length > 0 ? insideSince(inside[0], breaches.data ?? []) : null;
  const people = inside.reduce((sum, z) => sum + (z.inZoneNow ?? 0), 0);

  return (
    <button type="button" className="hm__card" onClick={() => navigate(pathFor('intrusion'))}>
      <CardHead name={t('v2.home.dangerTitle')} />
      {data === null ? (
        <div className="hm__sub">{zones.error ? t('home.card.unavailable') : t('v2.home.loading')}</div>
      ) : watched.length === 0 ? (
        <div className="hm__sub">{t('v2.home.dangerNone')}</div>
      ) : (
        <>
          <div className="hm__big">
            <b className={people > 0 ? 'hm__red' : undefined}>{formatCount(people, language)}</b>
            <span>{t('v2.home.dangerInside')}</span>
          </div>
          {inside.length > 0 && (
            <div className="hm__facts">
              <span className="hm__red">{since
                ? t('v2.home.dangerInSince', { area: inside[0].name, at: since })
                : t('v2.home.dangerIn', { area: inside[0].name })}</span>
            </div>
          )}
        </>
      )}
      {data !== null && blind.length > 0 && (
        <div className="hm__sub">{t('v2.home.dangerBlind', { count: formatCount(blind.length, language) })}</div>
      )}
    </button>
  );
}

/** Four cameras as live tiles. A camera that watches a zone shows the zone
 *  and the entry animation (CameraTile decides). Tiles open the full-screen
 *  camera; "All cameras" opens the Cameras page. */
function CameraStrip() {
  const t = useT();
  const { cameras } = useCameras();
  // Home has no feature of its own, so each tile draws its camera's main
  // feature's boxes, exactly as the Cameras page would (rule 3). No names.
  const board = useCameraBoard();
  const admin = useAccount().role === 'admin';
  const overlayOf = (camera: Camera) => {
    const entry = board.entries.find((e) => e.id === camera.id);
    return overlayFor(entry ? tileFeature(entry, 'all') : null, admin) ?? undefined;
  };
  return <LiveStrip cameras={stripOrder(cameras)} overlayOf={overlayOf} title={t('v2.home.liveCameras')} />;
}

/** The feed, only when it can be vouched for. An empty list from a feed that
 *  is not running is not an all-clear, so in every other state this says what
 *  it cannot know (the same rule as the sidebar and the bell). */
function Attention({ alerts }: { alerts: AlertFeed }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  // One list: the feed that decides "ready" also supplies the items. An item
  // acknowledged here leaves at once, so the count and the all-clear follow
  // the list rather than the next poll.
  const { feed, line, items: feedItems } = alerts;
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
