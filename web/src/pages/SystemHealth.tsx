import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { PageHead } from '@/components/v2/PageHead';
import { Badge, Card, Empty, LoadError } from '@/components/ui';
import { relayRow } from '@/app/relayHealth';
import { getCameraSources, getCameraWall, getSystemHealth } from '@/services/api';
import type { SystemHealth as SystemHealthData } from '@/types';
import {
  cameraSince, downCameras, healthBoard, overLimitText, supportReport, uptimeText,
  type BoardAction, type BoardSource, type BoardTone,
} from '@/app/healthView';
import { useAccount } from '@/app/AuthContext';
import { settingId } from '@/app/settingsIndex';
import { useCameras } from '@/app/CameraContext';
import { useLicence } from '@/app/LicenceContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { LINKED_STYLE, useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useFocusLanding } from '@/app/useFocusLanding';
import { AiAnalysis } from '@/components/AiAnalysis';
import { CameraSources } from '@/components/CameraSources';
import { RemoteAccessCard } from '@/components/RemoteAccessCard';
import { WebsiteLinkCard } from '@/components/WebsiteLinkCard';

const GLYPH: Record<BoardTone, string> = { good: '✓', warn: '!', bad: '✕', neutral: '–' };

/** System health: is everything running, and if not, what to do about it.
 *  Status only. How things are set up lives in Settings, and every problem
 *  listed here carries one action that goes there (design, 23 Nov 2026). */
export function SystemHealth() {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const admin = useAccount().role === 'admin';
  // A dark-camera alert lands here on that camera: `?camera=` is its id. The
  // dark cameras open, and its tile is outlined and brought into view.
  const linked = useLinkedItem('camera');
  const { cameras: roster, loading: rosterLoading } = useCameras();
  const linkedMissing = linked.id !== null && !rosterLoading
    && !roster.some((c) => c.id === linked.id);
  const [showDown, setShowDown] = useState(false);
  useEffect(() => { if (linked.id) setShowDown(true); }, [linked.id]);
  const [report, setReport] = useState<string | null>(null);
  // Cameras & recorders, AI analysis, Remote access and the website link moved
  // here from Settings. `?focus=` (Ctrl K) and `?source=` (a wrong password)
  // land on them.
  const [params] = useSearchParams();
  const { key: visit } = useLocation();

  // Every three seconds: this page says how things are RIGHT NOW.
  const { data: health, error, loading, reload } = useAsync<SystemHealthData | null>(
    () => getSystemHealth(language), [language], null, 3000);
  const [checkedAt, setCheckedAt] = useState<Date | null>(null);
  useEffect(() => { if (health) setCheckedAt(new Date()); }, [health]);
  // The Settings list carries the wrong-password state. An IT account may not
  // read it, and then the health payload's own connected / not is used.
  const { data: sources } = useAsync<BoardSource[] | null>(
    () => (admin ? getCameraSources().then((list) => list.map((s) => ({
      id: s.id, name: s.name, status: s.status, enabled: s.enabled,
    }))) : Promise.resolve(null)),
    [admin], null, 10_000);

  // Cameras beyond the licence's places are recorded but not analysed (spec
  // 029): name them here, from the engine's own wall, never hide them.
  const { licence } = useLicence();
  const overCount = licence?.placesOver ?? 0;
  const { data: wall } = useAsync(
    () => (overCount > 0 ? getCameraWall() : Promise.resolve(null)),
    [overCount], null, 30_000);
  const overNames = (wall?.cameras ?? []).filter((c) => c.overLimit).map((c) => c.name);
  const overText = overLimitText(t, language, licence, overNames);

  const board = useMemo(
    () => (health ? healthBoard(t, language, health, sources) : null),
    [health, sources, t, language]);

  useFocusLanding(params.get('focus'), !!health, visit);

  // The page that exists to report faults must never sit there "loading"
  // after a failed request: it says the engine is silent, and offers a retry.
  if (!health || !board) {
    return (
      <div className="v2-hpage">
        <PageHead title={t('health.title')} lead={t('v2.health.nLead')} />
        <LoadError error={error} onRetry={reload} what="load.systemHealth" />
        <Card>
          <Empty>{loading ? t('health.checking') : t('health.engineSilent')}</Empty>
        </Card>
      </div>
    );
  }

  const down = board.down;
  const relay = relayRow(t, language, health.remote);
  const checked = checkedAt
    ? t('v2.health.checked', {
      time: checkedAt.toLocaleTimeString(language === 'ar' ? 'ar-EG' : 'en-GB',
        { hour: 'numeric', minute: '2-digit' }),
    })
    : '';
  const up = uptimeText(t, language, health.uptimeSeconds);
  const fmt = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');
  // Cameras with no picture, by name, for the line under the big count.
  const dark = downCameras(health);
  const darkNames = dark.map((c) => c.name).join(language === 'ar' ? '، ' : ', ');
  const camsLine = health.camerasTotal === 0
    ? t('v2.health.camsNone')
    : t('health.camerasOnline', { online: fmt(health.camerasOnline), total: fmt(health.camerasTotal) });
  const camsSub = dark.length === 0 ? ''
    : t(dark.length === 1 ? 'v2.health.camsOfflineOne' : 'v2.health.camsOffline',
      { n: fmt(dark.length), names: darkNames });
  // "Engine up" is the engine's own uptime; unknown is a dash, never 0.
  const upValue = up.replace(/^[^\d]*(?=\d)/, '') || t('v2.health.statUnknown');
  const capRows = health.capacity?.rows ?? [];
  const about = [
    licence?.serial ? t('v2.health.aboutSerial', { serial: licence.serial }) : t('v2.health.aboutDevice'),
    up,
  ].filter(Boolean).join(' · ');

  async function copyReport() {
    const text = supportReport(health as SystemHealthData, licence?.serial);
    try {
      await navigator.clipboard.writeText(text);
      setReport(null);
      toast.show(t('v2.health.reportCopied'));
    } catch {
      // Some browsers refuse the clipboard outside a secure page. The report
      // is then shown to copy by hand, rather than a toast claiming it worked.
      setReport(text);
      toast.show(t('v2.health.copyFailed'));
    }
  }

  return (
    <div className="v2-hpage" style={{ gap: 18 }}>
      <PageHead title={t('health.title')} lead={t('v2.health.nLead')} />
      <LoadError error={error} onRetry={reload} what="load.latestSystemHealth" />
      {linkedMissing && (
        <div className="linked-missing" role="status">{t('health.linkedCameraMissing')}</div>
      )}

      {/* the verdict */}
      <div className="hx-verdict" data-tone={board.verdict.tone} role="status">
        <span className="hx-glyph" aria-hidden="true">{GLYPH[board.verdict.tone]}</span>
        <div className="hx-verdict__body">
          <div className="hx-verdict__t">{board.verdict.title}</div>
          <div className="hx-verdict__s">{board.verdict.sub}</div>
        </div>
        {checked && <span className="hx-verdict__when">{checked}</span>}
      </div>

      {/* how many cameras answer, and for how long the engine has been up */}
      <div className="hx-card hx-card--pad">
        <div style={{ fontSize: 21, fontWeight: 700 }}>{camsLine}</div>
        {camsSub && <div className="hx-bar__s">{camsSub}</div>}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 10, marginTop: 12 }}>
          {([
            [t('v2.health.statOnline'), fmt(health.camerasOnline)],
            [t('v2.health.statOffline'), fmt(dark.length)],
            [t('v2.health.statUp'), upValue],
          ] as const).map(([label, value]) => (
            <div key={label} style={{ background: 'var(--bg)', borderRadius: 10, padding: '10px 12px' }}>
              <div className="hx-bar__s">{label}</div>
              <div style={{ fontSize: 17, fontWeight: 700 }}>{value}</div>
            </div>
          ))}
        </div>
      </div>

      {/* cameras, cameras & recorders, AI analysis, server load */}
      <div className="hx-tiles">
        {board.tiles.map((k) => (
          k.to.startsWith('#') ? (
            <a key={k.key} className="hx-tile" data-tone={k.tone} href={k.to}>
              <TileBody label={k.label} value={k.value} sub={k.sub} />
            </a>
          ) : (
            <Link key={k.key} className="hx-tile" data-tone={k.tone} to={k.to}>
              <TileBody label={k.label} value={k.value} sub={k.sub} />
            </Link>
          )
        ))}
      </div>

      {/* what needs attention: one plain line each, one action each */}
      {board.issues.length > 0 && (
        <div className="hx-card">
          <div className="hx-card__t">{t('v2.health.needsAttention')}</div>
          {board.issues.map((i) => (
            <div key={i.key} className="hx-issue" data-tone={i.tone}>
              <span className="hx-glyph" aria-hidden="true">{GLYPH[i.tone]}</span>
              <div className="hx-issue__body">
                <div className="hx-issue__t">{i.title}</div>
                <div className="hx-issue__s">{i.sub}</div>
                {i.key === 'down' && showDown && (
                  <div className="v2-downgrid">
                    {down.map((cam) => (
                      <DownTile
                        key={cam.id}
                        cam={cam}
                        linked={cam.id === linked.id}
                        linkedRef={linked.ref}
                        since={cameraSince(t, cam.lastPictureUtc, language)}
                      />
                    ))}
                  </div>
                )}
              </div>
              {i.action && (
                <IssueAction
                  action={i.action}
                  open={showDown}
                  onToggle={() => setShowDown((v) => !v)}
                  hide={t('v2.health.hide')}
                />
              )}
            </div>
          ))}
        </div>
      )}

      {overText && <div className="lk-notice" role="status">{overText}</div>}

      {/* the AI analysis, in plain words, and how busy the server is */}
      <div className="hx-two">
        <div className="hx-card">
          <div className="hx-card__t">{t('health.pipeline')}</div>
          {board.stages.length === 0 && (
            <div className="hx-stage"><div className="hx-stage__s">{t('health.noStages')}</div></div>
          )}
          {board.stages.map((s) => (
            <div key={s.name} className="hx-stage" data-tone={s.tone}>
              <div className="hx-stage__body">
                <div className="hx-stage__n">{s.name}</div>
                <div className="hx-stage__s">{s.sub}</div>
              </div>
              <span className="hx-chip">{s.status}</span>
            </div>
          ))}
        </div>
        <div className="hx-card hx-card--pad" id="load">
          <div className="hx-card__head" data-tone={board.load.tone}>
            <span>{t('v2.health.capTitle')}</span>
            <span className="hx-chip">{board.load.label}</span>
          </div>
          <div className="hx-bar__s">{t('v2.health.capNote')}</div>
          {board.load.bars.map((b) => (
            <div key={b.label} className="hx-bar">
              <div className="hx-bar__top">
                <span>{b.label}</span>
                <span>{b.percent == null ? t('v2.health.unread') : `${b.percent}%`}</span>
              </div>
              <div
                className="hx-bar__track"
                role="img"
                aria-label={`${b.label}: ${b.percent == null ? t('v2.health.unread') : `${b.percent}%`}`}
              >
                <div className="hx-bar__fill" style={{ width: `${b.share}%`, background: b.colour }} />
              </div>
              <div className="hx-bar__s">{b.sub}</div>
            </div>
          ))}
          {capRows.length > 0 && (
            <>
              <div className="hx-card__t">{t('health.capacityRows')}</div>
              {capRows.map((r) => (
                <div key={r.name} className="hx-stage">
                  <div className="hx-stage__body">
                    <div className="hx-stage__n">{r.name}</div>
                    <div className="hx-stage__s">
                      {t(r.cameras === 1 ? 'health.capacityRowOne' : 'health.capacityRow', {
                        cameras: fmt(r.cameras), hz: fmt(Math.round(r.analysedPerSecond * 10) / 10),
                        ms: fmt(Math.round(r.msPerFrame)),
                      })}
                    </div>
                    <div className="hx-stage__s">
                      {t('health.capacityBusyNow', { ms: fmt(Math.round(r.busyMsPerSecond)) })}
                      {r.framesPerSecond != null && r.msPerSecond != null && (
                        <> · {t('health.capacityAsks', {
                          hz: fmt(Math.round(r.framesPerSecond * 10) / 10),
                          ms: fmt(Math.round(r.msPerSecond)),
                        })}</>
                      )}
                    </div>
                  </div>
                  <span className="hx-chip" data-tone={r.measured ? 'good' : 'neutral'}>
                    {t(r.measured ? 'health.capacityMeasured' : 'health.capacityEstimate')}
                  </span>
                </div>
              ))}
              {capRows.some((r) => !r.measured) && (
                <div className="hx-bar__s">{t('health.capacityEstimateNote')}</div>
              )}
            </>
          )}
        </div>
      </div>

      {/* How the system is wired: the cards that used to sit in Settings, as they were. */}
      {admin && (
        <div id="sources" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div id={settingId('section-cameras')}>
            <CameraSources openId={params.get('source')} />
          </div>
          <AiAnalysis />
          <RemoteAccessCard />
          <WebsiteLinkCard />
        </div>
      )}

      {/* Remote access through the relay: nothing at all when the engine did
          not say (an older engine), never a row of zeros. */}
      {relay && (
        <div className="hx-card hx-card--pad" id="remote">
          <div className="hx-card__head" data-tone={relay.tone}>
            <span>{t('v2.remote.healthTitle')}</span>
            <Badge tone={relay.tone}>{relay.state}</Badge>
          </div>
          {relay.reason && <div className="hx-bar__s">{relay.reason}</div>}
          {relay.checked && <div className="hx-bar__s">{relay.checked}</div>}
          {relay.traffic && <div className="hx-bar__s">{relay.traffic}</div>}
        </div>
      )}

      {/* this device, and a report for support */}
      <div className="hx-about">
        <span>{about}</span>
        <button type="button" className="hx-btn" onClick={() => void copyReport()}>
          {t('v2.health.copyReport')}
        </button>
      </div>
      {report && (
        <textarea className="hx-report" readOnly value={report} onFocus={(e) => e.currentTarget.select()} />
      )}
    </div>
  );
}

function TileBody({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <>
      <span className="hx-tile__label"><span className="hx-dot" />{label}</span>
      <span className="hx-tile__v">{value}</span>
      <span className="hx-tile__s">{sub}</span>
    </>
  );
}

function IssueAction({ action, open, onToggle, hide }: {
  action: BoardAction;
  open: boolean;
  onToggle: () => void;
  hide: string;
}) {
  if ('toggle' in action) {
    return (
      <button type="button" className="hx-btn" aria-expanded={open} onClick={onToggle}>
        {open ? hide : action.label}
      </button>
    );
  }
  return <Link className="hx-btn" to={action.to}>{action.label}</Link>;
}

/** One camera that is not answering: NO SIGNAL over whatever last frame the
 *  engine still holds. Opens the camera full-screen on the Cameras page. */
function DownTile({ cam, since, linked, linkedRef }: {
  cam: SystemHealthData['cameras'][number];
  since: string;
  linked: boolean;
  linkedRef: (element: HTMLElement | null) => void;
}) {
  const t = useT();
  const style: CSSProperties | undefined = linked ? LINKED_STYLE : undefined;
  return (
    <Link
      to={`/cameras?camera=${encodeURIComponent(cam.id)}`}
      className="v2-down"
      style={style}
      ref={linked ? linkedRef : undefined}
    >
      <div className="v2-down__pic">
        {cam.snapshotUrl && (
          <img
            src={cam.snapshotUrl}
            alt=""
            onError={(e) => { e.currentTarget.style.display = 'none'; }}
          />
        )}
        <div className="v2-down__veil">
          <span className="v2-down__sig">{t('v2.health.noSignal')}</span>
          {since && <span className="v2-down__since">{since}</span>}
        </div>
      </div>
      <div className="v2-down__foot">
        <div className="v2-down__name">{cam.name}</div>
        <div className="v2-down__st">{t('v2.health.offline')}</div>
      </div>
    </Link>
  );
}
