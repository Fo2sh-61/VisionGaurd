import { useState, type ReactNode } from 'react';

/** The design's confirm card, for anything that stops cameras or replaces data. */
export function Confirm({
  title,
  body,
  action,
  onCancel,
  onConfirm,
}: {
  title: string;
  body: string;
  action: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <div
      role="alertdialog"
      aria-label={title}
      className="dc-card"
      style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', boxShadow: '0 14px 36px rgba(20,30,25,.16)', border: '1px solid var(--dc-line)' }}
    >
      <div style={{ flex: 1, minWidth: 240 }}>
        <div style={{ fontWeight: 700 }}>{title}</div>
        <div className="dc-muted" style={{ fontSize: 13 }}>{body}</div>
      </div>
      <button type="button" className="dc-btn" onClick={onCancel}>Cancel</button>
      <button type="button" className="dc-btn" style={{ border: 'none', background: 'var(--dc-red)', color: '#fff', fontWeight: 700 }} onClick={onConfirm}>
        {action}
      </button>
    </div>
  );
}

/** A one-line status: what just happened, or why it could not. */
export function Toast({ text, bad }: { text: string; bad?: boolean }) {
  return (
    <div role="status" className="dc-card" style={{ flexDirection: 'row', alignItems: 'center', padding: '11px 16px' }}>
      <span style={{ width: 8, height: 8, borderRadius: '50%', background: bad ? 'var(--dc-red)' : 'var(--dc-green)', flex: 'none' }} />
      <span style={{ flex: 1, fontSize: 14 }}>{text}</span>
    </div>
  );
}

export function Problem({ text }: { text: string }) {
  return <div className="dc-alert" role="alert">{text}</div>;
}

/** Run one async action at a time, keeping its outcome as a sentence. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [toast, setToast] = useState<{ text: string; bad: boolean } | null>(null);
  async function run(label: string, work: () => Promise<string | void>) {
    setBusy(label);
    setToast(null);
    try {
      const said = await work();
      if (said) setToast({ text: said, bad: false });
    } catch (err) {
      setToast({ text: err instanceof Error ? err.message : String(err), bad: true });
    } finally {
      setBusy(null);
    }
  }
  return { busy, toast, run, setToast };
}

export function Section({ title, lead, children, style }: { title?: string; lead?: ReactNode; children?: ReactNode; style?: React.CSSProperties }) {
  return (
    <div className="dc-card" style={style}>
      {title && <h2>{title}</h2>}
      {lead && <div className="dc-lead">{lead}</div>}
      {children}
    </div>
  );
}

export function fmtGb(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(1)} GB`;
}

export function whenText(iso: string | null | undefined): string {
  if (!iso) return '';
  const at = new Date(iso);
  return Number.isNaN(at.getTime())
    ? iso
    : at.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export function outcomeText(outcome: string): string {
  return { running: 'Running', done: 'Done', rolled_back: 'Rolled back', failed: 'Failed' }[outcome] ?? outcome;
}
