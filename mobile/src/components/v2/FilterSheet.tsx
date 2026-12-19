import { useState, type ReactNode } from 'react';
import { usePhoneWords } from '@/app/phoneWords';
import { Icon } from '@/components/Icon';
import { Sheet } from '@/components/Sheet';
import '@/styles/nursery/shell.css';

/** The phone's "Search and filter" (spec 039): the console puts a page's
 *  search box and filter chips in a row above its table; the phone puts one
 *  button there and the same controls in a bottom sheet.
 *
 *    active    how many filters are on now (drawn as a count on the button;
 *              0 or undefined draws none)
 *    summary   optional short text beside the button (e.g. "3 of 14 shown")
 *    children  the page's own search box and filter controls, unchanged */
export function FilterSheet({ active, summary, children }: {
  active?: number;
  summary?: ReactNode;
  children: ReactNode;
}) {
  const w = usePhoneWords();
  const [open, setOpen] = useState(false);
  return (
    <div className="pfilter">
      <button type="button" className="pfilter__btn" onClick={() => setOpen(true)}>
        <Icon name="search" size={16} strokeWidth={2} />
        <span>{w('filter.title')}</span>
        {active ? <span className="pfilter__count">{active}</span> : null}
      </button>
      {summary && <span className="pfilter__summary">{summary}</span>}
      <Sheet open={open} title={w('filter.title')} onClose={() => setOpen(false)}>
        <div className="pfilter__body">{children}</div>
      </Sheet>
    </div>
  );
}
