import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { periodRange } from '@/app/incidentsView';
import type { SearchGroup, SearchSource } from '@/app/searchView';
import { useRollCall } from '@/app/useRollCall';
import { useCameras } from '@/app/CameraContext';
import { clearPreviewReads } from '@/app/usePreviewRead';
import {
  getAlertSettings, getIncidents, getPeople, getPickups, getReportList, getRooms, getSchoolProfile,
  getWebsiteLink,
} from '@/services/api';
import { ApiError } from '@/services/http';

/** The Ctrl K search, shared by the top bar button and the overlay (spec 038,
 *  slice 5). One fetch each time it is opened (kept for a few seconds), filtered
 *  here as you type. Each source is read as the signed-in role: the engine
 *  decides by path, so a refusal (403) just leaves that group out, and any
 *  other failure is named ("could not search ...") instead of showing an empty
 *  "nothing found". Off while a roll call runs, so Escape stays with it.
 *
 *  Search everything (S-D4, S-D6): the cameras come from the camera context
 *  (no new call, so they stay as fresh as the roster), the nursery profile and
 *  the report list are read for a Manager only (a 403 leaves them out), and the
 *  ids of what was chosen are kept per role in local storage as Recent. */

/** A second open within this long reuses the answer; any later one reads again,
 *  so a setting or incident changed meanwhile never shows its old value. */
const KEEP_MS = 3_000;

/** Recent choices: keys only, newest first, one list per account (a shared
 *  station is used by several people, and one must not see what another opened). Nothing else
 *  about a result is stored, so nothing stale or private can come back. */
const RECENT_KEEP = 10;
export const recentKey = (accountId: string) => `vg.search.recent.${accountId}`;

function readRecent(accountId: string): string[] {
  try {
    // The per-role lists an older build kept are shared by everyone: drop them.
    localStorage.removeItem('vg.search.recent.manager');
    localStorage.removeItem('vg.search.recent.teacher');
    const parsed: unknown = JSON.parse(localStorage.getItem(recentKey(accountId)) ?? '[]');
    return Array.isArray(parsed)
      ? parsed.filter((k): k is string => typeof k === 'string').slice(0, RECENT_KEEP) : [];
  } catch {
    return [];
  }
}

type Attempt<T> = { ok: true; value: T } | { ok: false; refused: boolean };

async function attempt<T>(run: () => Promise<T>): Promise<Attempt<T>> {
  try {
    return { ok: true, value: await run() };
  } catch (e) {
    return { ok: false, refused: e instanceof ApiError && e.status === 403 };
  }
}

async function loadSource(admin: boolean, language: Parameters<typeof getPeople>[0], today: string): Promise<SearchSource> {
  const failed: SearchGroup[] = [];
  // A Manager looks back 7 days; a Teacher's engine answers today only.
  const range = admin ? periodRange('week', today) : undefined;
  const [rooms, people, pickups, incidents, reports, profile, alerts, website] = await Promise.all([
    attempt(getRooms),
    admin ? attempt(() => getPeople(language)) : Promise.resolve(null),
    // Today's pickup log, for both roles: a Teacher finds children in it, and
    // a Manager's child and adult previews say who came and went today.
    attempt(() => getPickups({})),
    attempt(() => getIncidents(range ?? {})),
    admin ? attempt(() => getReportList()) : Promise.resolve(null),
    admin ? attempt(getSchoolProfile) : Promise.resolve(null),
    admin ? attempt(getAlertSettings) : Promise.resolve(null),
    admin ? attempt(getWebsiteLink) : Promise.resolve(null),
  ]);
  if (rooms && !rooms.ok && !rooms.refused) failed.push('rooms');
  if (people && !people.ok && !people.refused) failed.push('staff', 'children', 'adults');
  // A Manager's children come from People: a pickup log that did not load only
  // leaves today's facts out. A Teacher's only way to a child is the log.
  if (!admin && !pickups.ok && !pickups.refused) failed.push('children');
  if (!incidents.ok && !incidents.refused) failed.push('incidents');
  if (reports && !reports.ok && !reports.refused) failed.push('reports');
  // No profile, alert rules or website link only mean that Settings does not
  // draw the rows built on them, so the search does not offer those rows (a
  // result must open a visible row). It is not a failed group.
  return {
    rooms: rooms.ok ? rooms.value : [],
    people: people?.ok ? people.value : [],
    pickups: pickups.ok ? pickups.value : [],
    pickupsRead: pickups.ok,
    incidents: incidents.ok ? incidents.value.items : [],
    reports: reports?.ok ? reports.value.items : [],
    profile: profile?.ok ? profile.value : null,
    alertKinds: alerts?.ok ? alerts.value.rules.map((r) => r.kind) : null,
    websiteLoaded: !!website?.ok,
    reportTimes: reports?.ok ? { daily: reports.value.dailyTime, weekly: reports.value.weeklyTime } : null,
    failed,
  };
}

interface SearchValue {
  open: boolean;
  /** False while a roll call runs. */
  available: boolean;
  /** The lists to search, or null until the first answer. */
  source: SearchSource | null;
  loading: boolean;
  /** Keys of what this role chose before, newest first. */
  recent: string[];
  /** Keep a chosen result's key as the newest Recent. */
  remember: (key: string) => void;
  openSearch: () => void;
  closeSearch: () => void;
}

const SearchContext = createContext<SearchValue | null>(null);

export function SearchProvider({ children }: { children: ReactNode }) {
  const account = useAccount();
  const { language } = useLanguage();
  const today = useSite().site?.today ?? '';
  const { call } = useRollCall();
  const admin = account.role === 'admin';
  const available = !call;

  const [open, setOpen] = useState(false);
  const [source, setSource] = useState<SearchSource | null>(null);
  const [loading, setLoading] = useState(false);
  const { cameras, loading: camerasLoading, error: camerasError } = useCameras();
  const [recent, setRecent] = useState<string[]>(() => readRecent(account.id));
  useEffect(() => { setRecent(readRecent(account.id)); }, [account.id]);
  const remember = useCallback((resultKey: string) => {
    setRecent((now) => {
      const next = [resultKey, ...now.filter((k) => k !== resultKey)].slice(0, RECENT_KEEP);
      try { localStorage.setItem(recentKey(account.id), JSON.stringify(next)); } catch { /* storage full or off */ }
      return next;
    });
  }, [account.id]);
  const cache = useRef<{ key: string; at: number; source: SearchSource } | null>(null);
  const latest = useRef(0);

  const key = `${admin ? 'm' : 't'}|${language}|${today}`;

  const fetchNow = useCallback(() => {
    const kept = cache.current;
    if (kept && kept.key === key && Date.now() - kept.at < KEEP_MS) {
      setSource(kept.source);
      return;
    }
    // A list from another role, language or day is not shown while the new one loads.
    setSource(kept && kept.key === key ? kept.source : null);
    const mine = ++latest.current;
    setLoading(true);
    void loadSource(admin, language, today).then((next) => {
      if (mine !== latest.current) return;
      cache.current = { key, at: Date.now(), source: next };
      setSource(next);
      setLoading(false);
    });
  }, [admin, key, language, today]);

  const openSearch = useCallback(() => {
    if (!available) return;
    clearPreviewReads();
    setOpen(true);
    fetchNow();
  }, [available, fetchNow]);
  const closeSearch = useCallback(() => setOpen(false), []);

  // A roll call that starts closes the search.
  useEffect(() => { if (!available) setOpen(false); }, [available]);

  // Ctrl+K (Cmd+K on a Mac) toggles it from anywhere in the console. The
  // physical key, as for Ctrl+, : an Arabic layout types another letter there.
  const isOpen = useRef(open);
  isOpen.current = open;
  useEffect(() => {
    const onShortcut = (event: KeyboardEvent) => {
      if (event.code !== 'KeyK' || !(event.ctrlKey || event.metaKey)) return;
      if (event.altKey || event.shiftKey) return;
      event.preventDefault();
      if (isOpen.current) setOpen(false);
      else openSearch();
    };
    document.addEventListener('keydown', onShortcut);
    return () => document.removeEventListener('keydown', onShortcut);
  }, [openSearch]);

  // The roster is merged in here, not cached with the fetch, so a camera that
  // drops is shown offline at once.
  // A roster that failed to load is a camera list that could not be searched.
  const camerasFailed = !!camerasError && cameras.length === 0;
  const full = useMemo<SearchSource | null>(
    () => (source ? {
      ...source, cameras,
      failed: camerasFailed ? [...source.failed, 'cameras' as const] : source.failed,
    } : null), [source, cameras, camerasFailed]);
  // The role changing drops every kept preview answer.
  useEffect(() => { clearPreviewReads(); }, [admin, account.id]);
  const busy = loading || (camerasLoading && cameras.length === 0);

  const value = useMemo<SearchValue>(
    () => ({ open, available, source: full, loading: busy, recent, remember, openSearch, closeSearch }),
    [open, available, full, busy, recent, remember, openSearch, closeSearch]);
  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearch(): SearchValue {
  const ctx = useContext(SearchContext);
  if (!ctx) throw new Error('useSearch must be used inside <SearchProvider>');
  return ctx;
}
