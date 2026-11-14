import { createContext, useContext, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useT } from '@/app/LanguageContext';

/** The docked right-hand panel of the design: a fixed `--detailW` column on
 *  the panel colour, a start-side border, its own scroll, and an optional
 *  close x. The page keeps its place beside it.
 *
 *    head      what sits at the top, to the left of the close button (a name,
 *              an avatar and a name, a title and a sub-line)
 *    onClose   draws the 30px close x; leave out for a panel that cannot close
 *    gap       spacing between its blocks, 18 (default) or 16
 *    label     accessible name of the panel
 *
 *  It draws itself into the shell's detail slot (`AppShell`), so it sits next
 *  to the scrolling page and not inside it. Outside the shell it simply renders
 *  in place. Render it only while something is selected; no panel, no column. */
export const DetailSlotContext = createContext<HTMLElement | null>(null);

export function DetailPanel({ head, onClose, gap = 18, label, children }: {
  head?: ReactNode;
  onClose?: () => void;
  gap?: 16 | 18;
  label?: string;
  children: ReactNode;
}) {
  const t = useT();
  const slot = useContext(DetailSlotContext);

  const panel = (
    <aside className={`v2-detail v2-detail--gap${gap}`} aria-label={label}>
      {(head || onClose) && (
        <div className="v2-detail__head">
          <div className="v2-detail__headtext">{head}</div>
          {onClose && (
            <button
              type="button"
              className="v2-detail__close"
              title={t('v2.shell.close')}
              aria-label={t('v2.shell.close')}
              onClick={onClose}
            >
              ×
            </button>
          )}
        </div>
      )}
      {children}
    </aside>
  );

  return slot ? createPortal(panel, slot) : panel;
}
