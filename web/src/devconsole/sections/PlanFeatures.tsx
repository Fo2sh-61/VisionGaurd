import { useEffect, useState } from 'react';
import { box } from '../api';
import type { Mode, PlanView } from '../types';
import { Problem, Section, Toast, useAction } from '../ui';
import { useLoad } from '../useLoad';

type PlanChoice = 'keys' | 'free' | 'pro';

function Segment<T extends string>({ label, value, options, onPick }: {
  label: string; value: T; options: [T, string][]; onPick: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} style={{ display: 'inline-flex', padding: 3, borderRadius: 10, background: 'var(--dc-bg)', gap: 2 }}>
      {options.map(([v, text]) => {
        const on = v === value;
        return (
          <button
            key={v}
            type="button"
            aria-pressed={on}
            onClick={() => onPick(v)}
            style={{ border: 'none', height: 34, padding: '0 12px', borderRadius: 8, fontSize: 13, fontWeight: on ? 700 : 500, background: on ? '#fff' : 'transparent', color: on ? 'var(--dc-ink)' : 'var(--dc-muted)', boxShadow: on ? '0 1px 3px rgba(30,42,36,.12)' : 'none' }}
          >
            {text}
          </button>
        );
      })}
    </div>
  );
}

/** Plan, features per box and per camera, and what a Teacher may see. Nothing
 *  changes on the box until "Apply to this box". */
export function PlanFeatures({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const loaded = useLoad(() => api.plan(), [boxId]);
  const action = useAction();
  const [plan, setPlan] = useState<PlanChoice>('keys');
  const [until, setUntil] = useState('');
  const [limit, setLimit] = useState('');
  const [modes, setModes] = useState<Record<string, Mode>>({});
  const [cams, setCams] = useState<Record<string, string[]>>({});
  const [itVisible, setItVisible] = useState<Record<string, boolean>>({});

  function adopt(view: PlanView) {
    setPlan(view.overridden ? view.plan : 'keys');
    setUntil(view.until ?? '');
    setLimit(view.cameraLimit ? String(view.cameraLimit) : '');
    setModes(Object.fromEntries(view.features.map((f) => [f.id, f.mode])));
    setCams(Object.fromEntries(view.cameras.map((c) => [c.id, c.features])));
    setItVisible(Object.fromEntries(view.itPages.map((p) => [p.id, p.visible])));
  }
  useEffect(() => {
    if (loaded.data) adopt(loaded.data);
  }, [loaded.data]);

  if (loaded.error && !loaded.data) return <Problem text={loaded.error} />;
  const view = loaded.data;
  if (!view) return <div className="dc-muted">Loading…</div>;

  // What the plan would say with the choice on screen (before Apply).
  const proChosen = plan === 'pro' || (plan === 'keys' && view.keyPlan === 'pro');
  const inPlan = (id: string) => ['alerts', 'ask', 'attendance', 'counting', 'intrusion'].includes(id) || proChosen;
  const effective = (id: string) => {
    const mode = modes[id] ?? 'plan';
    return mode === 'plan' ? inPlan(id) : mode === 'on';
  };
  const cameraFeatures = view.features.filter((f) => f.perCamera);

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}

      <Section title="Plan">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(200px, 100%), 1fr))', gap: 16, alignItems: 'end' }}>
          <div className="dc-field">
            <span>Plan</span>
            <Segment<PlanChoice>
              label="Plan"
              value={plan}
              options={[['keys', `As keys (${view.keyPlan === 'pro' ? 'Pro' : 'Free'})`], ['free', 'Free'], ['pro', 'Pro']]}
              onPick={setPlan}
            />
          </div>
          <label className="dc-field">
            <span>Pro until</span>
            <input type="date" value={until} disabled={plan !== 'pro'} onChange={(e) => setUntil(e.target.value)} />
          </label>
          <label className="dc-field">
            <span>Camera limit</span>
            <input type="number" min={1} value={limit} placeholder={proChosen ? 'No limit' : '10 (Free)'} onChange={(e) => setLimit(e.target.value)} />
          </label>
        </div>
        <div className="dc-faint">
          Set here without a Pro key. The site sees the plan it is on, not how it was set.
          {view.keyPlan === 'pro' && view.keyUntil ? ` Its own key says Pro until ${view.keyUntil}.` : ''}
        </div>
      </Section>

      <Section title="Features on this box" lead={'"As plan" follows Free or Pro. "On" and "Off" override it for this box only.'} style={{ gap: 0 }}>
        {view.features.map((f) => {
          const on = effective(f.id);
          const override = (modes[f.id] ?? 'plan') !== 'plan';
          return (
            <div key={f.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.6fr) minmax(0,1fr) auto', gap: 16, alignItems: 'center', padding: '11px 0', borderTop: '1px solid var(--dc-line)' }}>
              <div>
                <div style={{ fontWeight: 600 }}>{f.label}</div>
                <div className="dc-faint">{inPlan(f.id) ? 'In' : 'Not in'} the {proChosen ? 'Pro' : 'Free'} plan</div>
                {f.id === 'ask' && <div className="dc-faint">Off hides Ask everywhere on this box, for every account. Only you switch it here.</div>}
              </div>
              <span className={`dc-chip ${on ? 'dc-chip--soft' : ''}`} style={{ justifySelf: 'start', fontSize: 12, padding: '3px 9px', color: on ? undefined : 'var(--dc-muted)', background: on ? undefined : '#eef2ef' }}>
                {on ? 'On' : 'Off'}{override ? ', override' : ''}
              </span>
              <Segment<Mode> label={f.label} value={modes[f.id] ?? 'plan'} options={[['plan', 'As plan'], ['on', 'On'], ['off', 'Off']]} onPick={(m) => setModes({ ...modes, [f.id]: m })} />
            </div>
          );
        })}
      </Section>

      <Section title="Features on each camera" lead={'Any camera feature on any camera, whatever the plan allows. "box off" means it will not run there until it is on for the box.'}>
        {view.camerasProblem && <Problem text={view.camerasProblem} />}
        {view.cameras.length === 0 && !view.camerasProblem ? (
          <div className="dc-muted">This box has no cameras yet.</div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <div className="dc-table" style={{ minWidth: 560, gridTemplateColumns: `minmax(140px,1.4fr) repeat(${cameraFeatures.length}, minmax(72px,1fr))`, fontSize: 13.5 }}>
              <span className="dc-th">CAMERA</span>
              {cameraFeatures.map((f) => <span key={f.id} className="dc-th" style={{ textAlign: 'center' }}>{f.label.toUpperCase()}</span>)}
              {view.cameras.map((c) => (
                <Row key={c.id} name={c.name} enabled={c.enabled}>
                  {cameraFeatures.map((f) => {
                    const on = (cams[c.id] ?? []).includes(f.id);
                    return (
                      <label key={f.id} className="dc-td" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, minHeight: 44, cursor: 'pointer' }}>
                        <input
                          type="checkbox"
                          checked={on}
                          aria-label={`${f.label} on ${c.name}`}
                          style={{ width: 18, height: 18, accentColor: 'var(--dc-green)' }}
                          onChange={() => setCams({ ...cams, [c.id]: on ? (cams[c.id] ?? []).filter((x) => x !== f.id) : [...(cams[c.id] ?? []), f.id] })}
                        />
                        {on && !effective(f.id) && <span style={{ fontSize: 10.5, fontWeight: 700, color: 'var(--dc-amber)' }}>box off</span>}
                      </label>
                    );
                  })}
                </Row>
              ))}
            </div>
          </div>
        )}
        <div className="dc-faint">Car plates on a camera also needs its gate and direction, set on the site's camera page.</div>
      </Section>

      <Section title="Pages a Teacher can see on this site" lead="A Manager always sees everything. A page turned off here is refused to a Teacher by the box." style={{ gap: 0 }}>
        {view.itPages.map((p) => (
          <label key={p.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, padding: '11px 0', borderTop: '1px solid var(--dc-line)', cursor: 'pointer' }}>
            <span><span style={{ fontWeight: 600 }}>{p.label}</span> <span className="dc-faint">{p.note}</span></span>
            <input type="checkbox" checked={itVisible[p.id] ?? true} style={{ width: 18, height: 18, accentColor: 'var(--dc-green)' }} onChange={(e) => setItVisible({ ...itVisible, [p.id]: e.target.checked })} />
          </label>
        ))}
      </Section>

      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <span className="dc-muted" style={{ flex: 1, minWidth: 240, fontSize: 13.5 }}>Nothing changes until you apply.</span>
        <button
          type="button"
          className="dc-btn dc-btn--primary"
          disabled={action.busy !== null || (plan === 'pro' && !until)}
          onClick={() =>
            action.run('apply', async () => {
              const result = (
                await api.applyPlan({
                  plan,
                  until: plan === 'pro' ? until : null,
                  cameraLimit: limit.trim() ? Number(limit) : null,
                  features: Object.entries(modes).map(([id, mode]) => ({ id, mode })),
                  cameras: Object.entries(cams).map(([id, features]) => ({ id, features })),
                  itPages: Object.entries(itVisible).map(([id, visible]) => ({ id, visible })),
                })
              ).data;
              adopt(result);
              return result.problems?.length
                ? `Applied, except: ${result.problems.join('; ')}`
                : 'Applied. The box now runs on these settings.';
            })
          }
        >
          {action.busy ? 'Applying…' : 'Apply to this box'}
        </button>
      </div>
    </>
  );
}

function Row({ name, enabled, children }: { name: string; enabled: boolean; children: React.ReactNode }) {
  return (
    <>
      <span className="dc-td" style={{ fontWeight: 600 }}>
        {name}
        {!enabled && <span className="dc-faint"> (switched off)</span>}
      </span>
      {children}
    </>
  );
}
