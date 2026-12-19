import type { ReactNode } from 'react';

/** The title row every screen opens with, from the design: the page title and
 *  its one-line lead on the left, the page's actions on the right of the same
 *  row (bottom-aligned with the lead).
 *
 *    title    the page name, the only <h1> on the screen
 *    lead     one sentence under it; leave out when the page has none
 *    actions  buttons or a notice, drawn at the row's far end
 */
export function PageHead({ title, lead, actions }: {
  title: ReactNode;
  lead?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="v2-pagehead">
      <div className="v2-pagehead__text">
        <h1 className="v2-pagehead__title">{title}</h1>
        {lead && <div className="v2-pagehead__lead">{lead}</div>}
      </div>
      {actions && <div className="v2-pagehead__actions">{actions}</div>}
    </div>
  );
}
