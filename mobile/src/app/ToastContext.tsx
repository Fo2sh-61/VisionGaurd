import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from 'react';
import { Toast } from '@/components/ui';
import type { Tone } from '@/types';

/** The confirmation after a save, dismissal or acknowledgement (spec 022,
 *  FR-108). Console only. It is for success: a failure stays on the page as
 *  an inline notice, where the person can read the reason and retry. */

/** The design's flash(): 2.4 seconds. */
const SHOW_MS = 2400;

/** Spec 029: one optional action (Undo) and a longer stay, for a delete the
 *  person may want back. Everything else keeps the plain 2.4 seconds. */
export interface ToastOptions {
  action?: { label: string; onAction: () => void };
  ms?: number;
}

interface ToastValue {
  show: (text: string, tone?: Tone, options?: ToastOptions) => void;
}

const ToastContext = createContext<ToastValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<
    { id: number; text: string; tone: Tone; action?: ToastOptions['action'] } | null
  >(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const counter = useRef(0);

  const show = useCallback((text: string, tone: Tone = 'good', options?: ToastOptions) => {
    if (timer.current) clearTimeout(timer.current);
    counter.current += 1;
    setToast({ id: counter.current, text, tone, action: options?.action });
    timer.current = setTimeout(() => setToast(null), options?.ms ?? SHOW_MS);
  }, []);

  const dismiss = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    setToast(null);
  }, []);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const value = useMemo(() => ({ show }), [show]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      {toast && (
        <Toast
          key={toast.id}
          text={toast.text}
          tone={toast.tone}
          action={toast.action && {
            label: toast.action.label,
            // One press, once: the toast goes before the action runs.
            onClick: () => {
              const run = toast.action!.onAction;
              dismiss();
              run();
            },
          }}
        />
      )}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>');
  return ctx;
}
