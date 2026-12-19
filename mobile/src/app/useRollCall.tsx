import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from 'react';
import {
  addToRollCall, endRollCall, getCurrentRollCall, getRollCall, markRollCall, startRollCall,
} from '@/services/api';
import { ApiError } from '@/services/http';
import type { RollCall } from '@/services/wire';

/** The emergency roll call, shared by the top bar button and the overlay
 *  (spec 038, slice 4; the phone's copy, spec 039). The engine keeps the one running call; every signed-in
 *  console asks for it every few seconds, so a call started on one screen
 *  shows on all of them. Nothing here decides who is out: the engine does,
 *  from a face at a door or a hand mark with a name on it. */

const POLL_MS = 2500;

interface RollCallValue {
  /** The call that is running now, or null. */
  call: RollCall | null;
  /** The call this console just ended: the summary stays until closed. */
  final: RollCall | null;
  /** Set when a call this console was showing ended on another screen and its
   *  final list could not be read (a Teacher may not read it). */
  endedElsewhere: boolean;
  /** False until the first answer. */
  known: boolean;
  /** Why the last refresh failed, or null. The list stays as it was. */
  pollError: string | null;
  /** True while a start, mark, add or end is in flight. */
  busy: boolean;
  /** Why the last action failed, or null. */
  actionError: string | null;
  /** Counts up each time something (the search) asks to open the start
   *  confirm. Asking never starts a call: a person still has to confirm. */
  startRequests: number;
  requestStart: () => void;
  start: () => Promise<boolean>;
  mark: (personId: string, out: boolean) => Promise<void>;
  add: (personId: string) => Promise<void>;
  end: () => Promise<void>;
  closeFinal: () => void;
  clearActionError: () => void;
}

const RollCallContext = createContext<RollCallValue | null>(null);

function why(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  return e instanceof Error ? e.message : String(e);
}

export function RollCallProvider({ children }: { children: ReactNode }) {
  const [call, setCall] = useState<RollCall | null>(null);
  const [final, setFinal] = useState<RollCall | null>(null);
  const [endedElsewhere, setEndedElsewhere] = useState(false);
  const [known, setKnown] = useState(false);
  const [pollError, setPollError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [startRequests, setStartRequests] = useState(0);
  const requestStart = useCallback(() => setStartRequests((n) => n + 1), []);
  const flying = useRef(false);
  // The call this console last showed, so a call that vanishes is noticed.
  const shownCall = useRef<RollCall | null>(null);
  // Bumped by every action, before and after it runs. A poll that began before
  // a bump carries an older answer and drops it, so it cannot undo a tap.
  const version = useRef(0);

  const refresh = useCallback(async () => {
    if (flying.current) return;
    flying.current = true;
    const started = version.current;
    try {
      const now = await getCurrentRollCall();
      if (version.current !== started) return;
      const before = shownCall.current;
      shownCall.current = now;
      setCall(now);
      setPollError(null);
      if (before && !now) {
        // Ended from another screen: say so instead of just going quiet. The
        // final list is the Manager's; a Teacher is told it ended, no more.
        try {
          const ended = await getRollCall(before.id);
          if (version.current !== started) return;
          if (ended.endedAt) setFinal(ended); else setEndedElsewhere(true);
        } catch {
          setEndedElsewhere(true);
        }
      } else if (now) {
        setEndedElsewhere(false);
      }
    } catch (e) {
      if (version.current === started) setPollError(why(e));
    } finally {
      flying.current = false;
      setKnown(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') void refresh();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  /** Run one write. The engine answers with the whole call, which replaces
   *  what is on screen at once instead of waiting for the next refresh. */
  const act = useCallback(async (run: () => Promise<RollCall>): Promise<RollCall | null> => {
    setBusy(true);
    setActionError(null);
    version.current += 1;
    let conflict = false;
    try {
      return await run();
    } catch (e) {
      // 409 on start: one is already running; asked for after the version bump
      // below, or that very answer would be dropped as older than the action.
      conflict = e instanceof ApiError && e.status === 409;
      setActionError(why(e));
      return null;
    } finally {
      version.current += 1;
      setBusy(false);
      if (conflict) setTimeout(() => void refresh(), 0);
    }
  }, [refresh]);

  const value = useMemo<RollCallValue>(() => ({
    call, final, endedElsewhere, known, pollError, busy, actionError, startRequests, requestStart,
    start: async () => {
      const next = await act(() => startRollCall());
      if (next) { setFinal(null); setEndedElsewhere(false); shownCall.current = next; setCall(next); }
      return next !== null;
    },
    mark: async (personId, out) => {
      if (!call) return;
      const next = await act(() => markRollCall(call.id, personId, out));
      if (next) setCall(next);
    },
    add: async (personId) => {
      if (!call) return;
      const next = await act(() => addToRollCall(call.id, personId));
      if (next) setCall(next);
    },
    end: async () => {
      if (!call) return;
      const next = await act(() => endRollCall(call.id));
      if (next) { shownCall.current = null; setCall(null); setFinal(next); }
    },
    closeFinal: () => { setFinal(null); setEndedElsewhere(false); },
    clearActionError: () => setActionError(null),
  }), [call, final, endedElsewhere, known, pollError, busy, actionError, startRequests, requestStart, act]);

  return <RollCallContext.Provider value={value}>{children}</RollCallContext.Provider>;
}

export function useRollCall(): RollCallValue {
  const ctx = useContext(RollCallContext);
  if (!ctx) throw new Error('useRollCall must be used inside <RollCallProvider>');
  return ctx;
}
