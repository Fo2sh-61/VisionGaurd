import { useEffect, useState } from 'react';
import { box } from '../api';
import type { CloudSettings, CloudState, CloudView } from '../types';
import { Problem, Section, Toast, useAction, whenText } from '../ui';
import { useLoad } from '../useLoad';

/** The free cloud trial (spec 037). Developer only: the site never sees that
 *  an outside AI service exists. Saving applies at once, no restart. */

const STATE_TEXT: Record<CloudState, string> = {
  off: 'Switched off',
  waiting_for_limits: 'Waiting: nothing is sent',
  on: 'On',
  paused_quota: 'Paused: free quota used',
  cloud_unreachable: 'Cloud unreachable',
};

const REASON_TEXT: Record<string, string> = {
  camera_offline: 'camera offline: not described',
  named_person: 'dropped: it named an enrolled person',
  no_answer: 'the AI said nothing about this room',
  bad_answer: 'dropped: not a description',
  refused: 'the AI service refused',
  failed: 'the AI service failed three times',
};

export function CloudTrial({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const loaded = useLoad(() => api.cloud(), [boxId]);
  const action = useAction();
  const [view, setView] = useState<CloudView | null>(null);
  const [form, setForm] = useState<CloudSettings | null>(null);

  function adopt(v: CloudView) {
    setView(v);
    setForm(structuredClone(v.settings));
  }
  useEffect(() => {
    if (loaded.data) adopt(loaded.data);
  }, [loaded.data]);

  // While it runs, look again every 30 seconds so a new description shows.
  const running = view?.status.state === 'on' || view?.status.state === 'cloud_unreachable';
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => loaded.reload(), 30_000);
    return () => window.clearInterval(timer);
  }, [running, loaded.reload]);

  if (loaded.error && !view) return <Problem text={loaded.error} />;
  if (!view || !form) return <div className="dc-muted">Loading…</div>;
  const s = view.status;
  const cameraName = (id: string) => view.cameras.find((c) => c.id === id)?.name ?? id;
  const models = [form.model, form.second_model, form.overflow_model].filter(Boolean);
  const limit = (model: string, key: 'per_day' | 'per_minute' | 'tokens_per_minute') =>
    form.limits[model]?.[key] ?? '';
  const setLimit = (model: string, key: 'per_day' | 'per_minute' | 'tokens_per_minute', value: string) => {
    const next = { ...(form.limits[model] ?? { per_day: 0 }) };
    if (value === '') delete next[key];
    else next[key] = Number(value);
    setForm({ ...form, limits: { ...form.limits, [model]: next as CloudSettings['limits'][string] } });
  };
  const toggleCamera = (id: string) =>
    setForm({ ...form, cameras: form.cameras.includes(id) ? form.cameras.filter((c) => c !== id) : [...form.cameras, id] });

  function save(next: CloudSettings, said: string) {
    // Only models still named keep their limits; a limit row with no daily
    // number is not a limit.
    const named = [next.model, next.second_model, next.overflow_model].filter(Boolean);
    const limits = Object.fromEntries(
      Object.entries(next.limits).filter(([m, l]) => named.includes(m) && l.per_day > 0),
    );
    return action.run('save', async () => {
      adopt((await api.saveCloud({ ...next, limits })).data);
      return said;
    });
  }

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}
      {s.problem && <Problem text={s.problem} />}

      <Section title="State" lead="Never shown to the site. Edge alerts work the same whatever this says.">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(200px, 100%), 1fr))', gap: 14, fontSize: 14 }}>
          <div><div className="dc-faint">State</div><div style={{ fontWeight: 600 }}>{STATE_TEXT[s.state]}</div></div>
          <div><div className="dc-faint">Used today ({form.model})</div><div style={{ fontWeight: 600 }}>{s.usedToday === null ? '—' : `${s.usedToday} of ${s.limitToday ?? '?'}`}</div></div>
          <div><div className="dc-faint">Allowance comes back</div><div style={{ fontWeight: 600 }}>{s.resetsAt ? whenText(s.resetsAt) : '—'}</div></div>
          <div><div className="dc-faint">Sweep</div><div style={{ fontWeight: 600 }}>{s.everyMin ? `every ${s.everyMin} min${s.reduced ? ' (reduced to fit)' : ''}` : '—'}</div></div>
          <div><div className="dc-faint">Alert frames waiting</div><div style={{ fontWeight: 600 }}>{s.waitingAlerts}</div></div>
          <div><div className="dc-faint">GEMINI_API_KEY on this box</div><div style={{ fontWeight: 600 }}>{view.keySet ? 'Set' : 'Not set'}</div></div>
        </div>
        <div className="dc-muted" style={{ fontSize: 14 }}>
          {s.reason}
          {s.since && ` Since ${whenText(s.since)}.`}
        </div>
        <div>
          <button
            type="button"
            className={form.enabled ? 'dc-btn dc-btn--small' : 'dc-btn'}
            disabled={action.busy !== null}
            onClick={() => save({ ...form, enabled: !view.settings.enabled }, view.settings.enabled ? 'Switched off.' : 'Switched on.')}
          >
            {view.settings.enabled ? 'Switch off' : 'Switch on'}
          </button>
        </div>
        <div className="dc-alert">
          Pictures leave the site unblurred, and the free service may use them and let people read them (owner decision, 8 Dec 2026). Switch on only with the site&apos;s written consent.
        </div>
      </Section>

      <Section title="Cameras" lead="None ticked means every switched-on camera.">
        {view.cameras.length === 0 && <div className="dc-muted">This box has no cameras yet.</div>}
        {view.cameras.map((c) => (
          <label key={c.id} style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 14 }}>
            <input type="checkbox" checked={form.cameras.includes(c.id)} onChange={() => toggleCamera(c.id)} />
            <span style={{ fontWeight: 600 }}>{c.name}</span>
            <span className="dc-faint">{c.id}{!c.enabled && ' (switched off)'}</span>
          </label>
        ))}
      </Section>

      <Section title="Hours and models" lead="Site time. Nothing is sent outside these hours.">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: 16 }}>
          <label className="dc-field"><span>From</span><input type="time" value={form.hours.from} onChange={(e) => setForm({ ...form, hours: { ...form.hours, from: e.target.value } })} /></label>
          <label className="dc-field"><span>To</span><input type="time" value={form.hours.to} onChange={(e) => setForm({ ...form, hours: { ...form.hours, to: e.target.value } })} /></label>
          <label className="dc-field"><span>Sweep every (minutes)</span><input type="number" min={1} max={1440} value={form.sweep_every_min} onChange={(e) => setForm({ ...form, sweep_every_min: Number(e.target.value) })} /></label>
          <label className="dc-field"><span>Requests kept for alerts</span><input type="number" min={0} value={form.alert_reserve} onChange={(e) => setForm({ ...form, alert_reserve: Number(e.target.value) })} /></label>
          <label className="dc-field"><span>Main model (sweeps and alerts)</span><input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} /></label>
          <label className="dc-field"><span>Second pool (sweeps and alerts)</span><input value={form.second_model} placeholder="none" onChange={(e) => setForm({ ...form, second_model: e.target.value })} /></label>
          <label className="dc-field"><span>Last overflow (sweeps only)</span><input value={form.overflow_model} placeholder="none" onChange={(e) => setForm({ ...form, overflow_model: e.target.value })} /></label>
        </div>
      </Section>

      <Section title="Free limits" lead="The real numbers from AI Studio for our own project. With no daily number for the main model, nothing is sent." style={{ gap: 0 }}>
        {models.map((m) => (
          <div key={m} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.4fr) repeat(3, minmax(0,1fr))', gap: 12, alignItems: 'end', padding: '10px 0', borderTop: '1px solid var(--dc-line)' }}>
            <span style={{ fontWeight: 600, fontSize: 14, paddingBottom: 12 }}>{m}</span>
            <label className="dc-field"><span>Per day</span><input type="number" min={0} value={limit(m, 'per_day')} onChange={(e) => setLimit(m, 'per_day', e.target.value)} /></label>
            <label className="dc-field"><span>Per minute</span><input type="number" min={0} value={limit(m, 'per_minute')} onChange={(e) => setLimit(m, 'per_minute', e.target.value)} /></label>
            <label className="dc-field"><span>Tokens a minute</span><input type="number" min={0} value={limit(m, 'tokens_per_minute')} onChange={(e) => setLimit(m, 'tokens_per_minute', e.target.value)} /></label>
          </div>
        ))}
      </Section>

      <div>
        <button type="button" className="dc-btn" disabled={action.busy !== null} onClick={() => save(form, 'Saved and applied.')}>
          Save
        </button>
      </div>

      <Section title="Latest descriptions" lead="AI description, may be wrong. Newest first.">
        {view.notes.length === 0 && <div className="dc-muted">No description yet.</div>}
        {view.notes.map((n, i) => (
          <div key={i} style={{ display: 'grid', gridTemplateColumns: '120px minmax(0,1fr) minmax(0,3fr)', gap: 12, fontSize: 14, padding: '8px 0', borderTop: '1px solid var(--dc-line)' }}>
            <span className="dc-faint">{whenText(n.at)}</span>
            <span style={{ fontWeight: 600 }}>{cameraName(n.camera)}{n.source === 'alert' && ' · alert'}</span>
            <span>
              {n.text ?? <span className="dc-muted">{REASON_TEXT[n.reason ?? ''] ?? n.reason}</span>}
              {n.model && <span className="dc-faint"> ({n.model})</span>}
            </span>
          </div>
        ))}
      </Section>
    </>
  );
}
