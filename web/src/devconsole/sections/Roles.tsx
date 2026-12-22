import type { ReactNode } from 'react';
import { box } from '../api';
import { useLoad } from '../useLoad';

/** What each role can do. Manager and Teacher are what the box enforces today. */
export function Roles({ boxId }: { boxId: string }) {
  const roles = useLoad(() => box(boxId).roles(), [boxId]);
  if (roles.error) return <div className="dc-alert" role="alert">{roles.error}</div>;
  if (!roles.data) return <div className="dc-muted">Loading...</div>;
  const yes = (v: boolean) => <span className={v ? 'dc-yes' : 'dc-no'}>{v ? 'Yes' : 'No'}</span>;
  return (
    <div className="dc-card" style={{ padding: '22px 24px' }}>
      <div
        className="dc-table"
        style={{ gridTemplateColumns: 'minmax(0,2fr) minmax(0,.6fr) minmax(0,.6fr) minmax(0,.8fr)' }}
      >
        <span className="dc-th">WHAT</span>
        <span className="dc-th">MANAGER</span>
        <span className="dc-th">TEACHER</span>
        <span className="dc-th dc-devhead">DEVELOPER</span>
        {roles.data.map((row) => (
          <RoleLine key={row.label} label={row.label} admin={yes(row.admin)} it={yes(row.it)} dev={yes(row.developer)} />
        ))}
      </div>
      <div className="dc-faint">
        The site's Accounts page shows only Manager and Teacher. A developer is not an account on the box: commands
        come from this PC, signed with its key file.
      </div>
    </div>
  );
}

function RoleLine({ label, admin, it, dev }: { label: string; admin: ReactNode; it: ReactNode; dev: ReactNode }) {
  return (
    <>
      <span className="dc-td">{label}</span>
      <span className="dc-td">{admin}</span>
      <span className="dc-td">{it}</span>
      <span className="dc-td dc-devcol">{dev}</span>
    </>
  );
}
