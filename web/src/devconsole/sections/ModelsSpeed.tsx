import { useEffect, useState } from 'react';
import { box } from '../api';
import type { ModelsView } from '../types';
import { Problem, Section, Toast, useAction, whenText } from '../ui';
import { useLoad } from '../useLoad';

/** How each model runs, tuning, load per camera, the camera-limit
 *  measurement, and Ask. Each control says when it takes effect. */
export function ModelsSpeed({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const loaded = useLoad(() => api.models(), [boxId]);
  const action = useAction();
  const [view, setView] = useState<ModelsView | null>(null);
  const [tune, setTune] = useState<Record<string, number>>({});
  const [fps, setFps] = useState<Record<string, number>>({});
  const [device, setDevice] = useState<'gpu' | 'cpu'>('gpu');
  const [tokens, setTokens] = useState('');

  function adopt(v: ModelsView) {
    setView(v);
    setTune(Object.fromEntries(v.tuning.map((t) => [t.id, t.value])));
    setFps(Object.fromEntries(v.cameras.map((c) => [c.id, c.fps])));
    setDevice(v.ask.device);
    setTokens(String(v.ask.dailyTokens));
  }
  useEffect(() => {
    if (loaded.data) adopt(loaded.data);
  }, [loaded.data]);

  // A rebuild or a measurement runs for minutes: look again every 10 seconds.
  const busy = !!view?.job;
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => loaded.reload(), 10_000);
    return () => window.clearInterval(timer);
  }, [busy, loaded.reload]);

  if (loaded.error && !view) return <Problem text={loaded.error} />;
  if (!view) return <div className="dc-muted">Loading…</div>;
  const tuneChanged = view.tuning.some((t) => Math.abs((tune[t.id] ?? t.value) - t.value) > 1e-9);

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}
      {view.job && <Toast text={`Running: ${view.job.kind} (${view.job.detail}) since ${whenText(new Date(view.job.started * 1000).toISOString())}.`} />}
      {!view.job && view.lastJob && (
        <Toast bad={String(view.lastJob.outcome).startsWith('failed')} text={`Last ${view.lastJob.kind} (${view.lastJob.detail}): ${view.lastJob.outcome}.`} />
      )}

      <Section title="Models" lead="How each one runs on this box. A rebuild takes 4 to 11 minutes; the running engine keeps the old build until it restarts." style={{ gap: 0 }}>
        <div style={{ overflowX: 'auto' }}>
          <div style={{ minWidth: 640 }}>
            {view.models.map((m) => (
              <div key={m.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.1fr) minmax(0,1.6fr) 90px 120px', gap: 14, alignItems: 'center', padding: '10px 0', borderTop: '1px solid var(--dc-line)', fontSize: 14 }}>
                <span style={{ fontWeight: 600 }}>{m.name}</span>
                <span className="dc-muted">{m.present ? m.form : 'Model file missing on this box'}</span>
                <span className="dc-muted" style={{ fontVariantNumeric: 'tabular-nums' }}>{m.sizeMb === null ? '—' : `${m.sizeMb} MB`}</span>
                {m.canRebuild ? (
                  <button
                    type="button"
                    className="dc-btn dc-btn--small"
                    disabled={busy || action.busy !== null}
                    onClick={() => action.run('rebuild', async () => {
                      const msg = (await api.rebuild(m.id)).data.message;
                      loaded.reload();
                      return msg;
                    })}
                  >
                    Rebuild
                  </button>
                ) : (
                  <span className="dc-faint">{m.why ?? '—'}</span>
                )}
              </div>
            ))}
          </div>
        </div>
      </Section>

      <Section title="Detection tuning" lead="Higher means fewer false alarms and more missed ones. Shipped values in brackets. Face match applies at once; person and plate at the next engine restart.">
        {view.tuning.map((t) => (
          <label key={t.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) minmax(0,1.4fr) 64px', gap: 14, alignItems: 'center' }}>
            <span><span style={{ fontWeight: 600 }}>{t.label}</span> <span className="dc-faint">({t.shipped.toFixed(2)})</span></span>
            <input type="range" min={5} max={95} value={Math.round((tune[t.id] ?? t.value) * 100)} onChange={(e) => setTune({ ...tune, [t.id]: Number(e.target.value) / 100 })} style={{ accentColor: 'var(--dc-green)' }} />
            <span style={{ fontVariantNumeric: 'tabular-nums', fontWeight: 600, textAlign: 'end' }}>{(tune[t.id] ?? t.value).toFixed(2)}</span>
          </label>
        ))}
        <div>
          <button
            type="button"
            className="dc-btn dc-btn--small"
            disabled={!tuneChanged || action.busy !== null}
            onClick={() => action.run('tune', async () => {
              adopt((await api.tuning(tune)).data);
              return 'Saved. Face match is live; person and plate apply at the next engine restart (Machine > Restart engine).';
            })}
          >
            Save tuning
          </button>
        </div>
      </Section>

      <Section title="Load per camera" lead={`Pictures checked each second; applies at once. Camera limit for this box: ${view.cameraLimit ? `${view.cameraLimit.limit} cameras, measured ${whenText(view.cameraLimit.measured_at)}` : 'not measured yet. Run a measurement before raising it'}.`} style={{ gap: 0 }}>
        {view.cameras.length === 0 && <div className="dc-muted" style={{ padding: '10px 0' }}>This box has no cameras yet.</div>}
        {view.cameras.map((c) => (
          <label key={c.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) minmax(0,1.4fr) 140px', gap: 14, alignItems: 'center', padding: '10px 0', borderTop: '1px solid var(--dc-line)' }}>
            <span style={{ fontWeight: 600 }}>{c.name}{!c.enabled && <span className="dc-faint"> (switched off)</span>}</span>
            <input
              type="range"
              min={1}
              max={15}
              value={fps[c.id] ?? c.fps}
              aria-label={`${c.name} pictures a second`}
              style={{ accentColor: 'var(--dc-green)' }}
              onChange={(e) => setFps({ ...fps, [c.id]: Number(e.target.value) })}
              onMouseUp={() => (fps[c.id] ?? c.fps) !== c.fps && action.run('fps', async () => {
                adopt((await api.fps(c.id, fps[c.id])).data);
                return `${c.name}: ${fps[c.id]} pictures a second.`;
              })}
              onKeyUp={() => (fps[c.id] ?? c.fps) !== c.fps && action.run('fps', async () => {
                adopt((await api.fps(c.id, fps[c.id])).data);
                return `${c.name}: ${fps[c.id]} pictures a second.`;
              })}
            />
            <span style={{ fontVariantNumeric: 'tabular-nums', textAlign: 'end' }}>{fps[c.id] ?? c.fps} pictures/s</span>
          </label>
        ))}
        {view.cameraLimit && <div className="dc-faint" style={{ paddingTop: 8 }}>{view.cameraLimit.basis}</div>}
        <div style={{ paddingTop: 10 }}>
          <button
            type="button"
            className="dc-btn dc-btn--small"
            disabled={busy || action.busy !== null}
            onClick={() => action.run('measure', async () => {
              const msg = (await api.measure()).data.message;
              loaded.reload();
              return msg;
            })}
          >
            Measure this box's camera limit (10 minutes)
          </button>
        </div>
      </Section>

      {view.ask.provider === 'local' && (
        <Section title="Ask model" lead="Gemma 4 E2B, offline. On the graphics chip it answers in about half a second and holds about 4 GB; on the processor it frees that memory and takes several seconds.">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: 16, alignItems: 'end' }}>
            <label className="dc-field">
              <span>Runs on (now: {view.ask.running === 'gpu' ? 'graphics chip' : 'processor'})</span>
              <select value={device} onChange={(e) => setDevice(e.target.value as 'gpu' | 'cpu')} style={{ height: 44, border: '1px solid var(--dc-line)', borderRadius: 10, padding: '0 12px', background: '#fff' }}>
                <option value="gpu">Graphics chip</option>
                <option value="cpu">Processor</option>
              </select>
            </label>
            <label className="dc-field">
              <span>Free daily allowance (tokens)</span>
              <input type="number" step={1000} min={1000} value={tokens} onChange={(e) => setTokens(e.target.value)} />
            </label>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="dc-btn"
                disabled={action.busy !== null || (device === view.ask.device && Number(tokens) === view.ask.dailyTokens)}
                onClick={() => action.run('ask', async () => {
                  adopt((await api.saveAsk(device, Number(tokens))).data);
                  return device !== view.ask.running
                    ? 'Saved. The allowance applies now; the new device at the next engine restart.'
                    : 'Saved. The allowance applies now.';
                })}
              >
                Save
              </button>
              <button type="button" className="dc-btn" disabled={action.busy !== null} onClick={() => action.run('askRestart', async () => (await api.restartAsk()).data.message)}>
                Restart Ask model
              </button>
            </div>
          </div>
          <div className="dc-faint">{Number(tokens || 0).toLocaleString('en-US')} tokens is about {Math.round(Number(tokens || 0) / 3960)} questions a day.</div>
        </Section>
      )}
    </>
  );
}
