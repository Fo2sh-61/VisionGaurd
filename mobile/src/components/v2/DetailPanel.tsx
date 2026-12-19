import { useEffect, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useT } from '@/app/LanguageContext';
import { Icon } from '@/components/Icon';
import '@/styles/nursery/shell.css';

/** The console's docked right-hand panel, as the phone draws it (spec 039):
 *  a sub-screen of its own. It covers the whole app, tab bar included, with a
 *  back header on top; Back (or Escape) closes it and returns to the page it
 *  was opened from, exactly where that page was.
 *
 *  Same props as the console's `DetailPanel`, so a console page that opens one
 *  ports unchanged:
 *    head      what the panel is about (a name, an avatar and a name)
 *    onClose   Back; leave out for a panel that cannot close
 *    gap       spacing between its blocks, 18 (default) or 16
 *    label     the back header's title, and the accessible name
 *
 *  Render it only while something is selected; no panel, no screen. */
export function DetailPanel({ head, onClose, gap = 18, label, children }: {
  head?: ReactNode;
  onClose?: () => void;
  gap?: 16 | 18;
  label?: string;
  children: ReactNode;
}) {
  const t = useT();

  useEffect(() => {
    if (!onClose) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      const tag = (e.target as HTMLElement | null)?.tagName ?? '';
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return createPortal(
    <div className="pdetail" role="dialog" aria-label={label}>
      <header className="screenhead">
        {onClose && (
          <button type="button" className="iconbtn" aria-label={t('phone.back')} onClick={onClose}>
            <Icon name="back" size={22} strokeWidth={2} mirror />
          </button>
        )}
        <h1 className="screenhead__title">{label}</h1>
      </header>
      <div className="pdetail__scroll">
        <div className={`pdetail__body pdetail__body--gap${gap}`}>
          {head && <div className="pdetail__head">{head}</div>}
          {children}
        </div>
      </div>
    </div>,
    document.body,
  );
}
