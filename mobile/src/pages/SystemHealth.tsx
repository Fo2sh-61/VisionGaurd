import { useState } from 'react';
import { Link } from 'react-router-dom';
import '@/styles/health.css';
import { CameraSources } from '@/components/CameraSources';
import { Badge, Card, CardHeader, Empty, LoadError, Stats, toneGlyph } from '@/components/ui';
import { getCameraWall, getSystemHealth } from '@/services/api';
import {
  formatCapacityAsks, formatCapacityRow, formatEngineBusy,
  formatWorkerQueue, formatWorkerThroughput,
} from '@/services/format';
import type { SystemHealth as SystemHealthData } from '@/types';
import { useCameras } from '@/app/CameraContext';
import { useLicence } from '@/app/LicenceContext';
import { useAsync } from '@/app/useAsync';
import { LINKED_STYLE, useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import {
  cameraSince, capacityBarView, downCameras, healthSub, overLimitText, stageLabel,
} from '@/app/healthView';

/*  System health on a phone (spec 030, slice 3).
 *
 *  The console's page with phone markup. What is true and what the words say
 *  - the summary sentence, a stage's badge, how long a camera has been dark,
 *  the licence notice, the bar readings - comes from `app/healthView.ts`,
 *  shared with the console. The same three-second poll, the same checking /
 *  engine-silent / error-over-stale states, and every figure the console
 *  shows: nothing invented. Per-stage workers sit behind a Show/Hide button so
 *  a dozen stages do not open as a wall of numbers.
 *
 *  Cameras that are not answering are plain tiles over the last picture the
 *  engine still holds - an image, never a live frame, so no name is drawn on
 *  them. CameraSources, the editor for cameras, stays the console's own
 *  component inside `.legacy` and does its own administrator check. */
export function SystemHealth() {
  const { language } = useLanguage();
  const t = useT();
  // A dark-camera alert lands here on that camera: `?camera=` is its id, and
  // its tile below is outlined and brought into view.
  const linked = useLinkedItem('camera');
  const { cameras: roster, loading: rosterLoading } = useCameras();
  const linkedMissing = linked.id !== null && !rosterLoading
    && !roster.some((c) => c.id === linked.id);
  // Every three seconds: this page says how full the machine is RIGHT NOW,
  // and a reading with no refresh is a snapshot pretending to be a gauge.
  const { data: health, error, loading, reload } = useAsync<SystemHealthData | null>(
    () => getSystemHealth(language),
    [language],
    null,
    3000,
  );
  // Cameras beyond the licence's places are recorded but not analysed: name
  // them from the engine's own wall, never hide them.
  const { licence } = useLicence();
  const overCount = licence?.placesOver ?? 0;
  const { data: wall } = useAsync(
    () => (overCount > 0 ? getCameraWall() : Promise.resolve(null)),
    [overCount], null, 30_000);
  const overNames = (wall?.cameras ?? []).filter((c) => c.overLimit).map((c) => c.name);
  const overText = overLimitText(t, language, licence, overNames);

  // Which stages have their workers open. Closed by default: a stage's name,
  // detail and status are what a guard opens this page to check.
  const [openStages, setOpenStages] = useState<Record<string, boolean>>({});

  // The page an operator opens when something is wrong must never fail
  // quietly: a failed request leaves `health` null, and it must not sit on
  // "checking" for ever with no error and no retry.
  if (!health) {
    return (
      <div className="hl">
        <p className="plead">{t('health.lead')}</p>
        <LoadError error={error} onRetry={reload} what="load.systemHealth" />
        <Card>
          {loading ? (
            <Empty>{t('health.checking')}</Empty>
          ) : (
            <Empty>{t('health.engineSilent')}</Empty>
          )}
        </Card>
      </div>
    );
  }

  const down = downCameras(health);

  return (
    <div className="hl">
      <p className="plead">{t('health.lead')}</p>
      <LoadError error={error} onRetry={reload} what="load.latestSystemHealth" />
      {linkedMissing && (
        <div className="linked-missing" role="status">{t('health.linkedCameraMissing')}</div>
      )}

      <div className="hl__cols">
        <Card>
          <CardHeader
            title={t('health.camerasOnline', {
              online: health.camerasOnline, total: health.camerasTotal,
            })}
            sub={healthSub(t, health)}
          />
          <Stats items={health.stats} columns={2} />

          <div className="hl__head">{t('health.pipeline')}</div>
          {health.pipeline.length === 0 && <Empty>{t('health.noStages')}</Empty>}
          {health.pipeline.map((p) => {
            const open = !!openStages[p.name];
            return (
              <div key={p.name} className="hl-stage">
                <div className="hl-stage__head">
                  <span className="hl-stage__name">{p.name}</span>
                  {/* The engine rates every stage; the tone is its call. */}
                  <Badge tone={p.tone} glyph={toneGlyph[p.tone]}>{stageLabel(t, p.tone)}</Badge>
                </div>
                <span className="hl-stage__detail">{p.detail}</span>

                {/* Per-worker load. `behind` is the engine's call - full queue
                    AND dropping - not a threshold invented here. */}
                {p.workers?.length ? (
                  <>
                    <button
                      type="button"
                      className="hl-toggle"
                      aria-expanded={open}
                      onClick={() => setOpenStages((c) => ({ ...c, [p.name]: !open }))}
                    >
                      {open
                        ? t('phone.workers.hide')
                        : t('phone.workers.show', { count: p.workers.length })}
                    </button>
                    {open && (
                      <div className="hl-workers">
                        {p.workers.map((w) => (
                          <div key={w.name} className="hl-worker">
                            <div className="hl-worker__top">
                              <span className="hl-worker__name">{w.name}</span>
                              {w.behind ? (
                                <Badge tone="warn" glyph={toneGlyph.warn}>{t('health.behind')}</Badge>
                              ) : (
                                <span className="hl-muted">{t('health.keepingUp')}</span>
                              )}
                            </div>
                            <span className="hl-muted">
                              {formatWorkerThroughput(w, language)} · {formatWorkerQueue(w, language)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                ) : null}
              </div>
            );
          })}
        </Card>

        {/* How full the machine is. The bars are READINGS: the driver's own
            figure for the graphics card and the OS's for the processor, whole
            device, refreshed every three seconds. Under each bar: how much is
            this engine, and - kept apart and labelled - what the
            configuration asks for. A bar is a claim about now; only a
            measurement gets to make it. The whole card is absent when no
            worker runs: zeros would read as a machine with room to spare. */}
        {health.capacity && (
          <Card>
            <CardHeader
              title={t('health.capacity')}
              sub={t('health.capacityNote', {
                cores: health.capacity.cores,
                window: Math.round(health.capacity.windowSeconds),
              })}
            />

            <CapacityBar
              label={t('health.capacityGpu')}
              percent={health.capacity.gpuPercent}
              unreadable={t('health.capacityUnreadable')}
              shown={health.capacity.gpuPercent != null
                ? t('health.capacityPercent', { percent: Math.round(health.capacity.gpuPercent) })
                : null}
            />
            <div className="hl-muted hl-note">
              {formatEngineBusy('gpu', health.capacity.gpuBusyMsPerSecond,
                                health.capacity.gpuBudgetMs, language)}
              {' · '}
              {t('health.capacityAsksTotal', { ms: Math.round(health.capacity.gpuMsPerSecond) })}
              {health.capacity.gpuMemoryUsedMb != null && health.capacity.gpuMemoryTotalMb != null && (
                <>
                  {' · '}
                  {t('health.capacityGpuMemory', {
                    used: Math.round(health.capacity.gpuMemoryUsedMb).toLocaleString(),
                    total: Math.round(health.capacity.gpuMemoryTotalMb).toLocaleString(),
                  })}
                </>
              )}
            </div>

            <CapacityBar
              label={t('health.capacityCpu', { cores: health.capacity.cores })}
              percent={health.capacity.cpuMachinePercent}
              unreadable={t('health.capacityUnreadable')}
              shown={health.capacity.cpuMachinePercent != null
                ? t('health.capacityPercent', { percent: Math.round(health.capacity.cpuMachinePercent) })
                : null}
            />
            <div className="hl-muted hl-note">
              {formatEngineBusy('cpu', health.capacity.cpuBusyMsPerSecond,
                                health.capacity.cpuBudgetMs, language)}
              {health.capacity.cpuEnginePercent != null && (
                <>
                  {' · '}
                  {t('health.capacityCpuEngine', {
                    percent: Math.round(health.capacity.cpuEnginePercent),
                  })}
                </>
              )}
              {' · '}
              {t('health.capacityAsksTotal', { ms: Math.round(health.capacity.cpuMsPerSecond) })}
            </div>

            <div className="hl__head">{t('health.capacityRows')}</div>
            {health.capacity.rows.map((r) => (
              <div key={r.name} className="hl-cap-row">
                <span className="hl-cap-row__name">{r.name}</span>
                {/* The reading: what it did, over the window. */}
                <span className="hl-muted">
                  {r.onDemand && r.analysedPerSecond === 0
                    ? t('health.capacityOnDemand')
                    : formatCapacityRow(r, language)}
                  {r.shared && ` · ${t('v2.health.shared')}`}
                </span>
                <span className="hl-muted">
                  {t('health.capacityBusyNow', { ms: Math.round(r.busyMsPerSecond) })}
                </span>
                {/* The projection, kept apart and badged for where its cost
                    came from. An em dash, never a zero, for a worker whose
                    rate nothing fixes. */}
                <div className="hl-cap-row__ask">
                  <span className="hl-muted">
                    {r.msPerSecond == null ? '—' : formatCapacityAsks(r, language)}
                  </span>
                  <Badge tone={r.measured ? 'good' : 'neutral'}>
                    {t(r.measured ? 'health.capacityMeasured' : 'health.capacityEstimate')}
                  </Badge>
                </div>
              </div>
            ))}

            {!health.capacity.allMeasured && (
              <div className="hl-muted hl-note hl-note--gap">{t('health.capacityEstimateNote')}</div>
            )}
            {health.capacity.unplacedMsPerSecond > 0 && (
              <div className="hl-muted hl-note">
                {t('health.capacityUnplaced', {
                  ms: Math.round(health.capacity.unplacedMsPerSecond),
                })}
              </div>
            )}
          </Card>
        )}
      </div>

      {overText && <div className="lk-notice" role="status">{overText}</div>}

      {/* The editor for cameras: the console's own component, which does its
          own administrator check. Wrapped so its wide rows and native inputs
          fold to the phone. */}
      <div className="legacy">
        <CameraSources />
      </div>

      <div>
        <div className="hl__head hl__head--first">{t('health.camerasNeedingAttention')}</div>
        <div className="hl-muted hl-note">{t('health.camerasNeedingAttentionNote')}</div>
        {down.length === 0 ? (
          <div className="hl-muted hl-note hl-note--gap">{t('v2.health.allAnswering')}</div>
        ) : (
          <div className="hl-grid">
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
    </div>
  );
}

/** One camera that is not answering: a small dark tile with NO SIGNAL over
 *  whatever last picture the engine still holds. A plain image, never a live
 *  frame, so no name is drawn on it. Opens that camera. */
function DownTile({ cam, since, linked, linkedRef }: {
  cam: SystemHealthData['cameras'][number];
  since: string;
  linked: boolean;
  linkedRef: (element: HTMLElement | null) => void;
}) {
  const t = useT();
  return (
    <Link
      to={`/cameras/${encodeURIComponent(cam.id)}`}
      className="hl-down"
      style={linked ? LINKED_STYLE : undefined}
      ref={linked ? linkedRef : undefined}
    >
      <div className="hl-down__pic">
        {cam.snapshotUrl && (
          <img
            src={cam.snapshotUrl}
            alt=""
            onError={(e) => { e.currentTarget.style.display = 'none'; }}
          />
        )}
        <div className="hl-down__veil">
          <span className="hl-down__sig">{t('v2.health.noSignal')}</span>
          {since && <span className="hl-down__since">{since}</span>}
        </div>
      </div>
      <div className="hl-down__foot">
        <div className="hl-down__name">{cam.name}</div>
        <div className="hl-down__st">{t('v2.health.offline')}</div>
      </div>
    </Link>
  );
}

/** One reading, drawn as a bar. Absent means "could not be asked", and the bar
 *  says so rather than drawing an empty track that would read as idle. */
function CapacityBar({ label, percent, shown, unreadable }: {
  label: string;
  percent: number | undefined;
  /** The percentage in words, or null when there is no reading. */
  shown: string | null;
  unreadable: string;
}) {
  const { known, share, colour } = capacityBarView(percent);
  return (
    <div className="hl-bar">
      <div className="hl-bar__top">
        <span className="hl-bar__label">{label}</span>
        <span className="hl-muted">{known ? shown : unreadable}</span>
      </div>
      <div
        className="hl-bar__track"
        role="img"
        aria-label={`${label}: ${known ? `${share}%` : unreadable}`}
      >
        <div className="hl-bar__fill" style={{ width: `${share}%`, background: colour }} />
      </div>
    </div>
  );
}
