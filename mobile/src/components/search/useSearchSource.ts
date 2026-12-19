import { useEffect, useMemo, useState } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useCameras } from '@/app/CameraContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { periodRange } from '@/app/incidentsView';
import type { SearchGroup, SearchSource } from '@/app/searchView';
import {
  getAlertSettings, getIncidents, getPeople, getPickups, getReportList, getRooms, getSchoolProfile,
  getWebsiteLink,
} from '@/services/api';
import { ApiError } from '@/services/http';

/*  What the phone's Search looks through (spec 039). The console's
 *  `useSearch.tsx` reads the same lists each time its overlay opens; this does
 *  it each time the screen opens. Each list is read as the signed-in role: the
 *  engine decides by path, so a refusal (403) leaves that group out, and any
 *  other failure is named ("could not search ...") instead of an empty
 *  "nothing found". A Manager looks back 7 days; a Teacher's engine answers
 *  today only.
 *
 *  Recent choices are kept for this visit of the app only, one list per
 *  account, in memory: nothing about who is signed in is written to the
 *  browser's storage. */

type Attempt<T> = { ok: true; value: T } | { ok: false; refused: boolean };

async function attempt<T>(run: () => Promise<T>): Promise<Attempt<T>> {
  try {
    return { ok: true, value: await run() };
  } catch (e) {
    return { ok: false, refused: e instanceof ApiError && e.status === 403 };
  }
}

async function loadSource(
  admin: boolean, language: Parameters<typeof getPeople>[0], today: string,
): Promise<SearchSource> {
  const failed: SearchGroup[] = [];
  const range = admin ? periodRange('week', today) : undefined;
  const [rooms, people, pickups, incidents, reports, profile, alerts, website] = await Promise.all([
    attempt(getRooms),
    admin ? attempt(() => getPeople(language)) : Promise.resolve(null),
    attempt(() => getPickups({})),
    attempt(() => getIncidents(range ?? {})),
    admin ? attempt(() => getReportList()) : Promise.resolve(null),
    admin ? attempt(getSchoolProfile) : Promise.resolve(null),
    admin ? attempt(getAlertSettings) : Promise.resolve(null),
    admin ? attempt(getWebsiteLink) : Promise.resolve(null),
  ]);
  if (rooms && !rooms.ok && !rooms.refused) failed.push('rooms');
  if (people && !people.ok && !people.refused) failed.push('staff', 'children', 'adults');
  if (!admin && !pickups.ok && !pickups.refused) failed.push('children');
  if (!incidents.ok && !incidents.refused) failed.push('incidents');
  if (reports && !reports.ok && !reports.refused) failed.push('reports');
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

const RECENT_KEEP = 10;
const recents = new Map<string, string[]>();

export function useSearchSource(): {
  source: SearchSource | null;
  loading: boolean;
  recent: string[];
  remember: (key: string) => void;
} {
  const account = useAccount();
  const { language } = useLanguage();
  const today = useSite().site?.today ?? '';
  const admin = account.role === 'admin';
  const { cameras, loading: camerasLoading, error: camerasError } = useCameras();
  const [source, setSource] = useState<SearchSource | null>(null);
  const [recent, setRecent] = useState<string[]>(() => recents.get(account.id) ?? []);

  useEffect(() => {
    let current = true;
    setSource(null);
    void loadSource(admin, language, today).then((next) => { if (current) setSource(next); });
    return () => { current = false; };
  }, [admin, language, today]);

  useEffect(() => { setRecent(recents.get(account.id) ?? []); }, [account.id]);
  const remember = (key: string) => {
    const next = [key, ...(recents.get(account.id) ?? []).filter((k) => k !== key)].slice(0, RECENT_KEEP);
    recents.set(account.id, next);
    setRecent(next);
  };

  // The roster is merged in here so a camera that drops shows offline at once.
  const camerasFailed = !!camerasError && cameras.length === 0;
  const full = useMemo<SearchSource | null>(
    () => (source ? {
      ...source, cameras,
      failed: camerasFailed ? [...source.failed, 'cameras' as const] : source.failed,
    } : null), [source, cameras, camerasFailed]);
  return { source: full, loading: source === null || (camerasLoading && cameras.length === 0), recent, remember };
}
