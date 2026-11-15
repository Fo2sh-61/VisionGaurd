import { createContext, useContext, useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useT } from '@/app/LanguageContext';

/** A view laid over the PAGE column only: the docked right-hand panel
 *  (`DetailPanel`) stays where it is and stays usable. Mohamed asked for this
 *  on Work stations and Restricted zones (15 Nov 2026): clicking a camera
 *  opens it large without hiding the details beside it.
 *
 *    title     what is shown (the station or zone name)
 *    sub       the line under it (the camera name)
 *    onClose   the x, and Escape
 *
 *  It draws itself into the shell's cover slot (`AppShell`), which sits over
 *  the scrolling page and not over the detail column. Outside the shell it
 *  covers the window instead. */
export const PageCoverContext = createContext<HTMLElement | null>(null);

export function PageCover({ title, sub, onClose, actions, escape = true, children }: {
  title: ReactNode;
  sub?: ReactNode;
  onClose: () => void;
  /** Buttons drawn before the x (Car plates: Record, Full screen). */
  actions?: ReactNode;
  /** Escape closes it. Off while something laid over it (a full-screen
   *  camera) has Escape of its own, so one key press closes one thing. */
  escape?: boolean;
  children: ReactNode;
}) {
  const t = useT();
  const slot = useContext(PageCoverContext);
  const close = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!escape || e.key !== 'Escape') return;
      // Escape in a field clears or leaves the field; it is not "close".
      const tag = (e.target as HTMLElement | null)?.tagName ?? '';
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, escape]);

  // Keyboard users land on the way out, the same as the camera modal.
  useEffect(() => {
    close.current?.focus();
  }, []);

  const cover = (
    <div className={`v2-cover${slot ? '' : ' v2-cover--window'}`} role="dialog"
      aria-label={typeof title === 'string' ? title : undefined}>
      <div className="v2-cover__head">
        <div className="v2-cover__text">
          <div className="v2-cover__title">{title}</div>
          {sub && <div className="v2-cover__sub">{sub}</div>}
        </div>
        {actions && <div className="v2-cover__actions">{actions}</div>}
        <button
          ref={close}
          type="button"
          className="v2-detail__close"
          title={t('v2.shell.close')}
          aria-label={t('v2.shell.close')}
          onClick={onClose}
        >
          ×
        </button>
      </div>
      <div className="v2-cover__body">{children}</div>
    </div>
  );

  return slot ? createPortal(cover, slot) : cover;
}
