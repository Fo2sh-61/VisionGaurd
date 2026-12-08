import { useState } from 'react';
import { box as boxApi } from './api';
import { CloudTrial } from './sections/CloudTrial';
import { DataAccounts } from './sections/DataAccounts';
import { DevLog } from './sections/DevLog';
import { Machine } from './sections/Machine';
import { ModelsSpeed } from './sections/ModelsSpeed';
import { PlanFeatures } from './sections/PlanFeatures';
import { SiteSetup } from './sections/SiteSetup';
import { Version } from './sections/Version';
import { Roles } from './sections/Roles';
import type { Box } from './types';
import { useLoad } from './useLoad';

type SectionId = 'plan' | 'machine' | 'version' | 'models' | 'cloud' | 'data' | 'setup' | 'roles' | 'log';

/** The design's eight sections, plus the cloud trial (spec 037). `built: false` ones are listed so the shape is
 *  honest about what is coming, and cannot be opened (spec 032 build order). */
const SECTIONS: { id: SectionId; label: string; lead: string; built: boolean }[] = [
  { id: 'plan', label: 'Plan & features', lead: 'Plan, features per box and per camera, and what IT may see.', built: true },
  { id: 'machine', label: 'Machine', lead: 'Live readings from this box, its log, and restarts.', built: true },
  { id: 'version', label: 'Version', lead: 'What is installed, updates and rolling back.', built: true },
  { id: 'models', label: 'Models & speed', lead: 'How each model runs, tuning, load per camera, and Ask.', built: true },
  { id: 'cloud', label: 'Cloud trial', lead: 'Room descriptions from the free AI service. Never shown to the site.', built: true },
  { id: 'data', label: 'Data & accounts', lead: 'Passwords, backups, storage and clearing test data.', built: true },
  { id: 'setup', label: 'Site setup', lead: 'Site basics and the email alert sender.', built: true },
  { id: 'roles', label: 'Roles', lead: 'What each role can do. Only a developer sees the Developer column.', built: true },
  { id: 'log', label: 'Developer log', lead: 'Every developer command, written before it takes effect. Never shown to the site.', built: true },
];

export function Shell({ box, onBack }: { box: Box; onBack: () => void }) {
  const [section, setSection] = useState<SectionId>('plan');
  const who = useLoad(() => boxApi(box.id).whoami(), [box.id]);
  const current = SECTIONS.find((s) => s.id === section)!;

  return (
    <div className="dc-shell">
      <nav className="dc-nav" aria-label="Developer sections">
        <div className="dc-nav-head">
          <span>Developer</span>
          <span className="dc-chip dc-chip--dark">SIGNED</span>
        </div>
        {SECTIONS.map((s) => (
          <button
            key={s.id}
            type="button"
            className="dc-nav-item"
            aria-current={section === s.id ? 'page' : undefined}
            disabled={!s.built}
            title={s.built ? undefined : 'Not built yet'}
            onClick={() => setSection(s.id)}
          >
            <span>{s.label}</span>
            {!s.built && <span className="dc-nav-later">not built yet</span>}
          </button>
        ))}
        <div className="dc-nav-box">
          <b style={{ color: 'var(--dc-ink)' }}>{box.name}</b>
          <br />
          Box <span className="dc-mono" style={{ color: 'var(--dc-ink)' }}>{box.serial}</span>
          <br />
          {who.loading && 'Asking the box...'}
          {who.error && <span style={{ color: 'var(--dc-red)' }}>Not answering: {who.error}</span>}
          {who.data && !who.error && (
            <>
              Reached {who.via === 'relay' ? 'through the relay' : 'on its local network'}
              <br />
              {who.data.developerProblem ? (
                <span style={{ color: 'var(--dc-red)' }}>{who.data.developerProblem}</span>
              ) : (
                'Not shown to the site.'
              )}
            </>
          )}
        </div>
        <button type="button" className="dc-btn dc-btn--small" style={{ marginTop: 8 }} onClick={onBack}>
          All boxes
        </button>
      </nav>
      <main className="dc-main">
        <div className="dc-main-inner">
          <div>
            <h1>{current.label}</h1>
            <div className="dc-muted">{current.lead}</div>
          </div>
          {who.data?.serial && who.data.serial !== box.serial && (
            <div className="dc-alert" role="alert">
              This address now answers as box {who.data.serial}, not {box.serial}. Check the box's addresses.
            </div>
          )}
          {section === 'plan' && <PlanFeatures boxId={box.id} />}
          {section === 'machine' && <Machine boxId={box.id} />}
          {section === 'version' && <Version boxId={box.id} />}
          {section === 'models' && <ModelsSpeed boxId={box.id} />}
          {section === 'cloud' && <CloudTrial boxId={box.id} />}
          {section === 'data' && <DataAccounts boxId={box.id} />}
          {section === 'setup' && <SiteSetup boxId={box.id} />}
          {section === 'roles' && <Roles boxId={box.id} />}
          {section === 'log' && <DevLog boxId={box.id} />}
        </div>
      </main>
    </div>
  );
}
