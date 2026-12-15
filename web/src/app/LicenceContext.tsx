/** This box's plan, fetched once for the whole console (spec 029).
 *
 *  The chip, the banner, the sidebar groups, the locked and paused pages, Home
 *  and Ask all need the same answer from `GET /licence`; fetching it in each
 *  would be eight requests and eight chances to disagree, so it lives here,
 *  like the site's name and today (`SiteContext`).
 *
 *  **Unknown is not Free.** Until the engine has answered — or while it cannot
 *  be reached — `licence` is null and nothing licence-related draws: no chip,
 *  no banner, no lock. A feature whose status is unknown is treated as
 *  included, so an outage never hides a page the site has paid for (rule 4). */

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { getLicence } from '@/services/api';
import type { Licence, LicenceActivation } from '@/services/wire';
import { useAuth } from '@/app/AuthContext';

export type FeatureStatus = 'included' | 'paused' | 'not_in_plan' | 'unknown';

interface LicenceState {
  /** null = not known yet, or the engine cannot be reached. */
  licence: Licence | null;
  error: string | null;
  /** A camera feature name (vehicles = car plates, stations = work stations). */
  status: (feature: string) => FeatureStatus;
  /** True only when the engine says the plan includes it — or nobody knows. */
  runs: (feature: string) => boolean;
  /** Ask is shown only when the engine says it is on. The owner switches it
   *  off in the developer app, and then every way into Ask goes: the panel,
   *  the card, the button, the page. Unknown hides it too, so it never
   *  flashes in and then out while the licence loads. Within 30 s of the
   *  switch (the poll below), with no reload. */
  askOn: boolean;
  /** The last key that switched the box on, for the one-time success banner;
   *  null once dismissed. */
  justActivated: LicenceActivation | null;
  /** After a key was accepted: the new licence shows at once, everywhere. */
  activated: (answer: LicenceActivation) => void;
  dismissActivated: () => void;
  /** Banner notes this person closed, each until its next step
   *  (`LicenceNote.closeKey`). Remembered per account in this browser. */
  closed: readonly string[];
  closeNote: (key: string) => void;
  refresh: () => void;
}

/** Where closed banner notes are remembered. Storage can be missing or throw
 *  (private window, blocked site data): then a closed note simply comes back
 *  on the next load, which is the safe way to fail. */
const CLOSED_KEY = 'vg.licence.closed';

function readClosed(account: string): string[] {
  try {
    const all = JSON.parse(window.localStorage.getItem(CLOSED_KEY) ?? '{}') as Record<string, string[]>;
    return Array.isArray(all[account]) ? all[account] : [];
  } catch {
    return [];
  }
}

function saveClosed(account: string, keys: string[]) {
  try {
    const all = JSON.parse(window.localStorage.getItem(CLOSED_KEY) ?? '{}') as Record<string, string[]>;
    // The last few only: a key is one licence end date and one step.
    all[account] = keys.slice(-12);
    window.localStorage.setItem(CLOSED_KEY, JSON.stringify(all));
  } catch {
    /* not remembered; the note is still closed until the page reloads */
  }
}

const LicenceContext = createContext<LicenceState | null>(null);

export function LicenceProvider({ children }: { children: ReactNode }) {
  const { account } = useAuth();
  const [licence, setLicence] = useState<Licence | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [justActivated, setJustActivated] = useState<LicenceActivation | null>(null);
  const [tick, setTick] = useState(0);
  const signedIn = Boolean(account);
  const accountId = account?.id ?? null;
  const [closed, setClosed] = useState<string[]>([]);

  // Each person closes notes for themselves: a shared gate phone must not
  // hide the warning from the next guard because the last one closed it.
  useEffect(() => {
    setClosed(accountId ? readClosed(accountId) : []);
  }, [accountId]);

  const closeNote = useCallback((key: string) => {
    if (!accountId) return;
    setClosed((current) => {
      if (current.includes(key)) return current;
      const next = [...current, key];
      saveClosed(accountId, next);
      return next;
    });
  }, [accountId]);

  useEffect(() => {
    // The sign-in page has no session to ask with.
    if (!signedIn) {
      setLicence(null);
      return;
    }
    let cancelled = false;
    getLicence()
      .then((next) => {
        if (cancelled) return;
        setLicence(next);
        setError(null);
      })
      .catch((err: Error) => {
        // An unreachable engine is "unknown", never the last answer: a banner
        // still counting down days nobody can confirm would be untrue (spec
        // 029 edge case). Chip and banner go; pages render as normal.
        if (cancelled) return;
        setLicence(null);
        setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [tick, signedIn]);

  // The calendar moves the licence (expiring, grace, expired) with nobody
  // touching the box; the engine checks hourly, the console every 30 s.
  useEffect(() => {
    const timer = setInterval(() => setTick((n) => n + 1), 30_000);
    return () => clearInterval(timer);
  }, []);

  // The warmer Pro palette (tokens.css) — only when the engine says Pro.
  useEffect(() => {
    const root = document.documentElement;
    if (licence?.plan === 'pro' && licence.state !== 'expired') root.dataset.plan = 'pro';
    else delete root.dataset.plan;
  }, [licence]);

  const activated = useCallback((answer: LicenceActivation) => {
    setLicence(answer.licence);
    if (answer.outcome === 'activated') setJustActivated(answer);
  }, []);

  const value = useMemo<LicenceState>(() => {
    const status = (feature: string): FeatureStatus => {
      if (!licence) return 'unknown';
      return licence.features.find((f) => f.feature === feature)?.status ?? 'unknown';
    };
    return {
      licence,
      error,
      status,
      runs: (feature) => {
        const s = status(feature);
        return s === 'included' || s === 'unknown';
      },
      askOn: licence?.askOn === true,
      justActivated,
      activated,
      dismissActivated: () => setJustActivated(null),
      closed,
      closeNote,
      refresh: () => setTick((n) => n + 1),
    };
  }, [licence, error, justActivated, activated, closed, closeNote]);

  return <LicenceContext.Provider value={value}>{children}</LicenceContext.Provider>;
}

export function useLicence(): LicenceState {
  const context = useContext(LicenceContext);
  if (!context) throw new Error('useLicence must be used inside <LicenceProvider>');
  return context;
}
