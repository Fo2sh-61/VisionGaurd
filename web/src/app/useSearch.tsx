import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { periodRange } from '@/app/incidentsView';
import type { SearchGroup, SearchSource } from '@/app/searchView';
import { useRollCall } from '@/app/useRollCall';
import { getIncidents, getPeople, getPickups, getRooms } from '@/services/api';
import { ApiError } from '@/services/http';

/** The Ctrl K search, shared by the top bar button and the overlay (spec 038,
 *  slice 5). One fetch when it is first opened, kept for a minute, filtered
 *  here as you type. Each source is read as the signed-in role: the engine
 *  decides by path, so a refusal (403) just leaves that group out, and any
 *  other failure is named ("could not search ...") instead of showing an empty
 *  "nothing found". Off while a roll call runs, so Escape stays with it. */

const KEEP_MS = 60_000;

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
  const [rooms, people, pickups, incidents] = await Promise.all([
    attempt(getRooms),
    admin ? attempt(() => getPeople(language)) : Promise.resolve(null),
    admin ? Promise.resolve(null) : attempt(() => getPickups({})),
    attempt(() => getIncidents(range ?? {})),
  ]);
  if (rooms && !rooms.ok && !rooms.refused) failed.push('rooms');
  if (people && !people.ok && !people.refused) failed.push('staff', 'children', 'adults');
  if (pickups && !pickups.ok && !pickups.refused) failed.push('children');
  if (!incidents.ok && !incidents.refused) failed.push('incidents');
  return {
    rooms: rooms.ok ? rooms.value : [],
    people: people?.ok ? people.value : [],
    pickups: pickups?.ok ? pickups.value : [],
    incidents: incidents.ok ? incidents.value.items : [],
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

  const value = useMemo<SearchValue>(
    () => ({ open, available, source, loading, openSearch, closeSearch }),
    [open, available, source, loading, openSearch, closeSearch]);
  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearch(): SearchValue {
  const ctx = useContext(SearchContext);
  if (!ctx) throw new Error('useSearch must be used inside <SearchProvider>');
  return ctx;
}
