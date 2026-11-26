import { box } from '../api';
import { useLoad } from '../useLoad';

export function formatWhen(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso;
  return at.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

/** Every developer command and every refusal, newest first. The site never sees it. */
export function DevLog({ boxId }: { boxId: string }) {
  const log = useLoad(() => box(boxId).log(200), [boxId]);
  if (log.error) return <div className="dc-alert" role="alert">{log.error}</div>;
  if (!log.data) return <div className="dc-muted">Loading...</div>;
  if (log.data.length === 0) {
    return (
      <div className="dc-card">
        <h2>Nothing yet</h2>
        <div className="dc-muted">No developer command has changed anything on this box, and none was refused.</div>
      </div>
    );
  }
  return (
    <div className="dc-card" style={{ padding: '6px 24px 14px', gap: 0 }}>
      {log.data.map((e, i) => (
        <div key={`${e.at}-${i}`} className="dc-log-row">
          <span className="dc-faint" style={{ fontSize: 14 }}>{formatWhen(e.at)}</span>
          <span>
            <b>{e.action === 'refused' ? 'Refused' : e.action}</b>
            {e.detail ? ` — ${e.detail}` : ''}
            {e.outcome ? <span className="dc-muted"> ({e.outcome})</span> : null}
            <span className="dc-faint" style={{ display: 'block' }}>{e.via}</span>
          </span>
        </div>
      ))}
    </div>
  );
}
