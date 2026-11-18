/** Load something from the engine, and never silently pretend it worked.
 *
 *  The pattern this replaces was everywhere:
 *
 *      useEffect(() => { void getUsers().then(setUsers); }, []);
 *
 *  `get()` throws `ApiError` when the engine is unreachable, slow, or angry.
 *  With no `.catch`, that becomes an unhandled rejection nobody sees, the
 *  state stays at its initial `[]`, and the page renders "0 people can sign
 *  in" — an assertion of fact, made from no data at all. An operator cannot
 *  tell that from a genuinely empty table.
 *
 *  This is the same problem `DataNotice` solves for unavailable subsystems,
 *  one layer down: there, the engine knows it has nothing and says so; here,
 *  the request never arrived, so only the browser knows. Both end the same
 *  way — say which it is, rather than drawing a confident zero.
 *
 *  Three states come back, and a page is expected to render all three:
 *
 *      loading   the request for this question is still in flight
 *      error     it failed, with a reason worth showing
 *      data      it worked; may legitimately be empty
 *
 *  `error` and `data` are deliberately not exclusive. A refresh that fails
 *  keeps the last good data on screen and puts the failure beside it, which
 *  is more useful than blanking a table an operator was reading. */

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ApiError } from '@/services/http';

export interface Async<T> {
  /** The last successful response, or `initial` if there has never been one. */
  data: T;
  /** Why the most recent attempt failed, or null if it did not. */
  error: string | null;
  /** True from the first request, and again whenever the caller's `deps`
   *  change (a new day, filter or camera is a new question), until that
   *  question is answered or fails. A background refresh does not blank the
   *  page — the data on screen is still the truth until it is replaced. */
  loading: boolean;
  /** Try again. Safe to hand straight to a button's onClick. */
  reload: () => void;
}

/** One line an operator can act on, not a stack trace.
 *
 *  `ApiError` already carries a message written for a person. Anything else
 *  reaching here is a bug in the front end, and saying so is more honest than
 *  blaming the network. */
function reason(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Something went wrong loading this.';
}

/** @param refreshMs re-run `load` on this interval, for data that goes stale
 *  on its own. A page that only fetches on mount shows whatever was true when
 *  the operator arrived, and keeps showing it — the restricted-zone log gained
 *  a clip the moment somebody walked out of frame, and the only way to see it
 *  was to leave the page and come back.
 *
 *  A background refresh never blanks the page: `loading` stays false once a
 *  question has been answered, and a failed poll leaves the last good data up
 *  with the reason beside it. So this is safe to point at a screen somebody is
 *  reading.
 *
 *  Three things can start a request, and they are deliberately different:
 *
 *   - `deps` change: a NEW QUESTION. Whatever was on screen answered the old
 *     one, so it must not stay up under the new label (Work stations once
 *     showed yesterday's figures under a freshly picked day). `data` goes back
 *     to `initial`, `error` clears, `loading` is true again — exactly the state
 *     of the first load, which every page already handles. Answers still on
 *     their way for the old question are thrown away.
 *   - the refresh interval: the SAME question, asked again. If the previous
 *     request has not come back yet the tick is skipped — starting another, or
 *     cancelling the one in flight, would mean a slow engine (answering in more
 *     than `refreshMs`) never gets an answer applied and the page freezes. A
 *     tick is also skipped while the tab is hidden (a phone with the screen
 *     off), since nobody can see the result.
 *   - `reload()`: the same question, always asked, because a page calls it
 *     right after a write. Requests can overlap, so each carries a sequence
 *     number and an answer older than the last one applied is dropped — a slow
 *     reply can never overwrite a newer one.
 *
 *  Nothing is applied after unmount. */
export function useAsync<T>(
  load: () => Promise<T>,
  deps: unknown[],
  initial: T,
  refreshMs?: number,
): Async<T> {
  const [data, setData] = useState<T>(initial);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // `load` is nearly always an inline arrow, so it is a new function every
  // render. Depending on it directly would re-fetch forever. The caller's
  // `deps` say when the request actually changes; this ref carries the latest
  // closure across without being one of them. `initial` is the same: usually a
  // fresh `[]` each render, read only when a new question resets the page.
  const latest = useRef(load);
  latest.current = load;
  const initialRef = useRef(initial);
  initialRef.current = initial;

  // Which question is current; bumped on every deps change and on cleanup, so
  // an answer that belongs to an earlier one can tell it is stale.
  const question = useRef(0);
  // Request sequence numbers: the latest one issued, and the latest applied.
  const issued = useRef(0);
  const applied = useRef(0);
  // Requests in flight for the current question; the refresh tick looks here.
  const inFlight = useRef(0);
  // Set inside the effect body, not at creation: React 18 StrictMode runs
  // effects, cleans them up and runs them again, so a flag that is only
  // initialised with the ref would stay false after the cleanup.
  const mounted = useRef(false);
  // The very first run keeps `initial` as it is; later runs are new questions.
  const started = useRef(false);

  const run = useCallback(() => {
    const asked = question.current;
    const seq = ++issued.current;
    inFlight.current += 1;
    // `load` may throw before it returns a promise; treat that as a failure
    // like any other rather than an unhandled exception in a timer.
    new Promise<T>((resolve) => resolve(latest.current()))
      .then((next) => {
        if (!mounted.current || asked !== question.current) return;
        // An older request landing after a newer one has been applied.
        if (seq < applied.current) return;
        applied.current = seq;
        setData(next);
        setError(null);
      })
      .catch((caught: unknown) => {
        if (!mounted.current || asked !== question.current) return;
        if (seq < applied.current) return;
        // The data already on screen is left alone on purpose. It was true
        // when it arrived, and blanking it tells the operator less.
        setError(reason(caught));
      })
      .finally(() => {
        if (!mounted.current || asked !== question.current) return;
        inFlight.current -= 1;
        setLoading(false);
      });
  }, []);

  // A layout effect, so the reset for a new question lands before the browser
  // paints: with a plain effect the old answer would show for one frame under
  // the new label.
  useLayoutEffect(() => {
    mounted.current = true;
    question.current += 1;
    inFlight.current = 0;
    if (started.current) {
      // A new question: nothing on screen answers it yet.
      setData(initialRef.current);
      setError(null);
      setLoading(true);
    }
    started.current = true;
    run();

    return () => {
      // A page the operator has already navigated away from must not write
      // state, and a superseded question's answers must not land on the new
      // one. Bumping the question number is what makes them recognise it.
      mounted.current = false;
      question.current += 1;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    if (!refreshMs) return;
    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      // Still waiting on the last one: let it land instead of replacing it.
      if (inFlight.current > 0) return;
      run();
    }, refreshMs);
    // Coming back to the tab (screen on again): refresh now rather than
    // showing stale figures for up to `refreshMs`.
    const onVisible = () => {
      if (!document.hidden && inFlight.current === 0) run();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [refreshMs, run]);

  // Safe to hand straight to a button's onClick. `error` is not cleared here:
  // a failed reload replaces the old message, a successful one clears it.
  const reload = useCallback(() => {
    if (mounted.current) run();
  }, [run]);

  return { data, error, loading, reload };
}
