import { useState } from 'react';
import { local } from './api';
import type { Box } from './types';
import { useLoad } from './useLoad';

/** The owner's boxes: open one, add a new one, or take one off the list. */
export function Boxes({ onOpen, onAccounts }: { onOpen: (box: Box) => void; onAccounts: () => void }) {
  const boxes = useLoad(() => local.boxes(), []);
  const key = useLoad(() => local.key(), []);
  const [adding, setAdding] = useState(false);

  return (
    <div className="dc-home">
      <div>
        <h1>Developer console</h1>
        <div className="dc-muted">Your VisionGuard boxes. Only this PC can open them.</div>
      </div>

      {key.data && !key.data.present && (
        <div className="dc-alert" role="alert">
          There is no developer key file at <span className="dc-mono">{key.data.path}</span>, so no
          box can be opened. Make it once with{' '}
          <span className="dc-mono">python engine\tools\make_developer_key.py new-signing-key</span>.
        </div>
      )}
      {key.data?.present && !key.data.matchesThisCheckout && (
        <div className="dc-note" role="status">
          This PC's key file does not match the public key in this checkout, so boxes built from here
          will refuse it.
        </div>
      )}

      {boxes.error && <div className="dc-alert" role="alert">{boxes.error}</div>}

      <div className="dc-boxes">
        {(boxes.data ?? []).map((box) => (
          <button key={box.id} type="button" className="dc-box" onClick={() => onOpen(box)}>
            <strong>{box.name}</strong>
            <span className="dc-mono">{box.serial}</span>
            <span className="dc-faint">
              {[box.local && `Local ${box.local}`, box.relay && `Relay ${box.relay}`]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </button>
        ))}
        {boxes.data && boxes.data.length === 0 && !adding && (
          <div className="dc-card">
            <h2>No boxes yet</h2>
            <div className="dc-muted">Add the first one by its relay address or its address on the site's network.</div>
          </div>
        )}
      </div>

      {adding ? (
        <AddBox
          onDone={() => {
            setAdding(false);
            boxes.reload();
          }}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button type="button" className="dc-btn dc-btn--primary" onClick={() => setAdding(true)}>
            Add box
          </button>
          <button type="button" className="dc-btn" onClick={onAccounts}>
            Accounts and sites
          </button>
        </div>
      )}
    </div>
  );
}

function AddBox({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [name, setName] = useState('');
  const [localAddress, setLocal] = useState('');
  const [relay, setRelay] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const empty = !localAddress.trim() && !relay.trim();

  async function add() {
    setBusy(true);
    setError(null);
    try {
      await local.addBox(name, localAddress, relay);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dc-card">
      <h2>Add a box</h2>
      <div className="dc-lead">
        Give either address, or both. The console asks the box for its serial and keeps it.
      </div>
      <div className="dc-grid2">
        <label className="dc-field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="IBCC" />
        </label>
        <label className="dc-field">
          <span>Relay address</span>
          <input value={relay} onChange={(e) => setRelay(e.target.value)} placeholder="https://name.shares.zrok.io" />
        </label>
        <label className="dc-field">
          <span>Address on the site's network</span>
          <input value={localAddress} onChange={(e) => setLocal(e.target.value)} placeholder="http://192.168.1.12:8000" />
        </label>
      </div>
      {error && <div className="dc-alert" role="alert">{error}</div>}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <button type="button" className="dc-btn dc-btn--primary" disabled={busy || empty} onClick={add}>
          {busy ? 'Asking the box...' : 'Add box'}
        </button>
        <button type="button" className="dc-btn" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </div>
  );
}
