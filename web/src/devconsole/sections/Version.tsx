import { useEffect, useState } from 'react';
import { box } from '../api';
import { Confirm, Problem, Section, Toast, outcomeText, useAction, whenText } from '../ui';
import { useLoad } from '../useLoad';

/** What is installed, installing a signed update, and rolling back. */
export function Version({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const version = useLoad(() => api.version(), [boxId]);
  const action = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [confirm, setConfirm] = useState<'install' | 'rollback' | null>(null);
  const [progress, setProgress] = useState<string | null>(null);

  // While an install or rollback runs, look again every 5 seconds.
  const running = version.data?.lastAction?.outcome === 'running';
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => version.reload(), 5000);
    return () => window.clearInterval(timer);
  }, [running, version.reload]);

  if (version.error && !version.data) return <Problem text={version.error} />;
  const v = version.data;
  if (!v) return <div className="dc-muted">Loading…</div>;
  const can = v.canInstall.ok;
  const rows: [string, string, boolean][] = [
    ['Installed', v.installed.sha ? `${v.installed.sha}${v.installed.date ? `, ${whenText(v.installed.date)}` : ''}` : 'Not recorded on this machine', true],
    ['Line', v.installed.line || 'Not recorded', true],
    ['Version before', v.previous ? `${v.previous.sha} (kept for rollback)` : 'None kept yet', true],
    ['System', v.system || 'Not available', false],
  ];

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}
      <Section style={{ padding: '6px 24px 14px', gap: 0 }}>
        {rows.map(([k, value, mono], i) => (
          <div key={k} style={{ display: 'grid', gridTemplateColumns: '200px minmax(0,1fr)', gap: 16, padding: '12px 0', borderTop: i ? '1px solid var(--dc-line)' : 'none' }}>
            <span className="dc-muted">{k}</span>
            <span style={{ fontWeight: 600, fontFamily: mono ? 'var(--dc-mono)' : 'inherit' }}>{value}</span>
          </div>
        ))}
      </Section>

      {v.lastAction && (
        <Toast
          bad={v.lastAction.outcome === 'failed'}
          text={`Last ${v.lastAction.action}: ${outcomeText(v.lastAction.outcome).toLowerCase()}${v.lastAction.finished ? `, ${whenText(v.lastAction.finished)}` : ''}. ${v.lastAction.detail}`}
        />
      )}

      <Section title="Install an update" lead="An update file made on your PC (make_developer_key.py package-update) and signed with your developer key. The box keeps the version before, so a failed start rolls back by itself.">
        {!can && <div className="dc-note">{v.canInstall.reason}</div>}
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <label className="dc-btn" style={{ display: 'inline-flex', alignItems: 'center', border: '1.5px dashed var(--dc-line-strong)', color: 'var(--dc-muted)', cursor: can ? 'pointer' : 'not-allowed', opacity: can ? 1 : 0.6 }}>
            {file ? file.name : 'Choose update file'}
            <input type="file" accept=".zip" disabled={!can || action.busy !== null} style={{ display: 'none' }} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setConfirm(e.target.files?.[0] ? 'install' : null); }} />
          </label>
          <button type="button" className="dc-btn" disabled={!can || !v.previous || action.busy !== null || running} onClick={() => setConfirm('rollback')}>
            Roll back to the version before
          </button>
        </div>
        {progress && <div className="dc-muted">{progress}</div>}
      </Section>

      {confirm === 'install' && file && (
        <Confirm
          title={`Install ${file.name}?`}
          body="Cameras stop for about a minute. If the new version does not start within 2 minutes, the version before comes back by itself."
          action="Install"
          onCancel={() => { setConfirm(null); setFile(null); }}
          onConfirm={() => {
            setConfirm(null);
            const chosen = file;
            void action.run('install', async () => {
              try {
                const id = await api.upload(chosen, 'update', (d, t) => setProgress(`Sending part ${d} of ${t}…`));
                setProgress('Checking the signature on the box…');
                const msg = (await api.installUpdate(id)).data.message;
                version.reload();
                return msg;
              } finally {
                setProgress(null);
                setFile(null);
              }
            });
          }}
        />
      )}
      {confirm === 'rollback' && (
        <Confirm
          title="Roll back to the version before?"
          body={`Goes back to ${v.previous?.sha}. Cameras stop for about a minute.`}
          action="Roll back"
          onCancel={() => setConfirm(null)}
          onConfirm={() => {
            setConfirm(null);
            void action.run('rollback', async () => {
              const msg = (await api.rollback()).data.message;
              version.reload();
              return msg;
            });
          }}
        />
      )}
    </>
  );
}
