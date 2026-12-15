import { useCallback, useEffect, useRef, useState } from 'react';
import { getProfile } from '@/services/api';
import type { PersonProfile } from '@/services/wire';
import type { DirectoryPerson } from '@/types';

/** Profiles of the children and authorised adults in a list, read from the
 *  engine a few at a time. The directory row does not carry a family, a room
 *  or a relation, so the table asks for them here (spec 038, slice 3).
 *
 *  A profile that did not arrive is simply absent: its cells stay empty and
 *  the panel says it could not be loaded. Nothing is guessed. */
const AT_A_TIME = 6;

export function useProfiles(people: DirectoryPerson[]) {
  const [profiles, setProfiles] = useState<Record<string, PersonProfile>>({});
  const [failed, setFailed] = useState<Record<string, boolean>>({});
  const [version, setVersion] = useState(0);
  const asked = useRef(new Set<string>());

  const ids = people.filter((p) => p.type === 'Child' || p.type === 'Adult').map((p) => p.id)
    .join('|');

  useEffect(() => {
    const want = ids.split('|').filter((id) => id && !asked.current.has(id));
    if (want.length === 0) return;
    want.forEach((id) => asked.current.add(id));
    let cancelled = false;
    const loaded = new Set<string>();
    const queue = [...want];
    const worker = async () => {
      for (let id = queue.shift(); id !== undefined && !cancelled; id = queue.shift()) {
        try {
          const profile = await getProfile(id);
          loaded.add(id);
          if (!cancelled) setProfiles((prev) => ({ ...prev, [id]: profile }));
        } catch {
          // Asked again on the next reload of the list.
          asked.current.delete(id);
          if (!cancelled) setFailed((prev) => ({ ...prev, [id]: true }));
        }
      }
    };
    void Promise.all(Array.from({ length: Math.min(AT_A_TIME, want.length) }, worker));
    return () => {
      // A cancelled run (StrictMode, or the list changed) must not keep the
      // ids it never loaded: the next run has to ask for them again.
      cancelled = true;
      want.forEach((id) => { if (!loaded.has(id)) asked.current.delete(id); });
    };
  }, [ids, version]);

  /** Read one profile again (after its links or fields changed). */
  const refresh = useCallback(async (id: string): Promise<PersonProfile> => {
    try {
      const profile = await getProfile(id);
      setProfiles((prev) => ({ ...prev, [id]: profile }));
      setFailed((prev) => (prev[id] ? { ...prev, [id]: false } : prev));
      return profile;
    } catch (err) {
      setFailed((prev) => ({ ...prev, [id]: true }));
      throw err;
    }
  }, []);

  /** Forget everything and read again (the list itself was reloaded). */
  const reset = useCallback(() => {
    asked.current.clear();
    setProfiles({});
    setFailed({});
    setVersion((v) => v + 1);
  }, []);

  return { profiles, failed, refresh, reset };
}
