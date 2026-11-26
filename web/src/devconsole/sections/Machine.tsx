import { useEffect, useState } from 'react';
import { box } from '../api';
import type { Reading } from '../types';
import { Confirm, Problem, Section, Toast, fmtGb, outcomeText, useAction, whenText } from '../ui';
import { useLoad } from '../useLoad';

const TILES: { key: 'memory' | 'gpu' | 'temperature' | 'disk'; label: string }[] = [
  { key: 'memory', label: 'Memory' },
  { key: 'gpu', label: 'Graphics chip' },
  { key: 'temperature', label: 'Temperature' },
  { key: 'disk', label: 'Disk' },
];

function tileValue(r: Reading): string {
  if (r.value === null) return 'Not available';
  if (r.unit === 'GB' && r.total) return `${r.value.toFixed(1)} / ${r.total.toFixed(1)} GB`;
  if (r.unit === '%') return `${Math.round(r.value)} %`;
  if (r.unit === '°C') return `${Math.round(r.value)} °C`;
  return `${r.value} ${r.unit}`;
}

/** Live readings from the box, its log, the support bundle, and restarts. */
export function Machine({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const machine = useLoad(() => api.machine(), [boxId]);
  const [errorsOnly, setErrorsOnly] = useState(false);
  const log = useLoad(() => api.engineLog(errorsOnly), [boxId, errorsOnly]);
  const [confirm, setConfirm] = useState<'engine' | 'box' | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const action = useAction();

  // Readings are live: refresh every 5 seconds while the section is open.
  useEffect(() => {
    const timer = window.setInterval(() => machine.reload(), 5000);
    return () => window.clearInterval(timer);
  }, [machine.reload]);

  if (machine.error && !machine.data) return <Problem text={machine.error} />;
  const m = machine.data;
  const b = m?.breakdown;
  const pct = (v: number | null | undefined) => (b?.total && v ? `${Math.max(0, (v / b.total) * 100)}%` : '0%');

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(200px, 100%), 1fr))', gap: 12 }}>
        {TILES.map(({ key, label }) => {
          const r = m?.tiles[key];
          return (
            <div key={key} className="dc-card" style={{ padding: '16px 18px', gap: 2 }}>
              <div style={{ fontSize: 12.5, color: 'var(--dc-muted)', fontWeight: 600 }}>{label}</div>
              <div style={{ fontSize: 24, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>{r ? tileValue(r) : '…'}</div>
              <div style={{ fontSize: 12.5, color: r?.tight ? 'var(--dc-amber)' : 'var(--dc-faint)' }}>
                {r ? (r.value === null ? r.reason : key === 'disk' ? `${r.note} · ${m?.tiles.uptime.note ?? ''}` : r.note) : ''}
              </div>
            </div>
          );
        })}
      </div>

      <Section
        title="What is using the memory"
        lead={b?.total ? `${b.total.toFixed(1)} GB shared by the processor and the graphics chip.` : undefined}
      >
        {b?.reason ? (
          <div className="dc-muted">{b.reason}</div>
        ) : (
          <>
            <div style={{ display: 'flex', height: 14, borderRadius: 999, overflow: 'hidden', background: 'var(--dc-line)' }} aria-hidden="true">
              <span style={{ width: pct(b?.ask), background: '#33705b' }} />
              <span style={{ width: pct(b?.engine), background: '#5cae91' }} />
              <span style={{ width: pct(b?.system), background: '#8a968e' }} />
            </div>
            <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', fontSize: 13, color: 'var(--dc-muted)' }}>
              <span><b style={{ color: 'var(--dc-ink)' }}>{fmtGb(b?.ask)}</b> Ask model</span>
              <span><b style={{ color: 'var(--dc-ink)' }}>{fmtGb(b?.engine)}</b> engine and cameras</span>
              <span><b style={{ color: 'var(--dc-ink)' }}>{fmtGb(b?.system)}</b> system and desktop</span>
              <span><b style={{ color: 'var(--dc-ink)' }}>{fmtGb(b?.free)}</b> free</span>
            </div>
          </>
        )}
      </Section>

      <Section>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
          <h2>Engine log</h2>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className="dc-btn dc-btn--small" aria-pressed={errorsOnly} onClick={() => setErrorsOnly((v) => !v)}>
              {errorsOnly ? 'Show everything' : 'Errors only'}
            </button>
            <button
              type="button"
              className="dc-btn dc-btn--small"
              disabled={action.busy !== null}
              onClick={() =>
                action.run('bundle', async () => {
                  setProgress('Making the bundle on the box…');
                  try {
                    const offer = (await api.bundle()).data;
                    await api.download(offer, (d, t) => setProgress(`Downloading part ${d} of ${t}…`));
                    return `Support bundle downloaded (${Math.ceil(offer.size / 1024)} KB): logs, versions and settings. No passwords or faces.`;
                  } finally {
                    setProgress(null);
                  }
                })
              }
            >
              {progress ?? 'Download support bundle'}
            </button>
          </div>
        </div>
        {log.error ? (
          <Problem text={log.error} />
        ) : log.data?.reason ? (
          <div className="dc-muted">{log.data.reason}</div>
        ) : (
          <pre
            style={{ margin: 0, background: '#1b2420', color: '#c9d3cd', borderRadius: 10, padding: '14px 16px', fontFamily: 'var(--dc-mono)', fontSize: 12.5, lineHeight: 1.7, whiteSpace: 'pre-wrap', overflowX: 'auto', maxHeight: 420, overflowY: 'auto' }}
          >
            {(log.data?.lines ?? []).length ? log.data!.lines.join('\n') : errorsOnly ? 'No errors in the recent log.' : 'The log is empty.'}
          </pre>
        )}
      </Section>

      <div className="dc-card" style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap' }}>
        <div style={{ flex: 1, minWidth: 260 }}>
          <h2>Restart</h2>
          <div className="dc-muted" style={{ fontSize: 13 }}>
            {m?.canRestart.ok === false
              ? m.canRestart.reason
              : 'Cameras stop for about 20 seconds (engine) or 2 minutes (box). Written to the log first.'}
          </div>
          {m?.lastAction && (
            <div className="dc-faint" style={{ marginTop: 4 }}>
              Last: {m.lastAction.action}, {outcomeText(m.lastAction.outcome).toLowerCase()} {whenText(m.lastAction.finished ?? m.lastAction.started)} — {m.lastAction.detail}
            </div>
          )}
        </div>
        <button type="button" className="dc-btn" disabled={!m?.canRestart.ok || action.busy !== null} onClick={() => setConfirm('engine')}>
          Restart engine
        </button>
        <button type="button" className="dc-btn dc-btn--danger" disabled={!m?.canRestart.ok || action.busy !== null} onClick={() => setConfirm('box')}>
          Reboot box
        </button>
      </div>

      {confirm && (
        <Confirm
          title={confirm === 'engine' ? 'Restart the engine?' : 'Reboot the box?'}
          body={confirm === 'engine' ? 'Cameras stop for about 20 seconds.' : 'Everything stops for about 2 minutes, then starts on its own.'}
          action={confirm === 'engine' ? 'Restart engine' : 'Reboot box'}
          onCancel={() => setConfirm(null)}
          onConfirm={() => {
            const target = confirm;
            setConfirm(null);
            void action.run('restart', async () => (await api.restart(target)).data.message);
          }}
        />
      )}
    </>
  );
}
