import { useEffect, useState } from 'react';
import { getIncidents, getRoomsSummary } from '@/services/api';
import { getAttendanceBadge, getZonesInNowCount } from '@/services/navBadges';
import type { ToolId } from '@/types';
import { useAccount } from './AuthContext';
import { useSite, useToday } from './SiteContext';

/** Numbers for the sidebar badges, per tool id.
 *
 *  A tool is **absent from the result** until its call has answered, and again
 *  whenever the latest call failed. Never 0 on failure: a missing badge says
 *  "unknown", a 0 would say "nothing waiting" (spec 022 FR-103, rule 4). The
 *  Staff attendance badge is staff late plus not arrived and appears only after
 *  today's late cut-off has passed (spec 023); its call is made only for a
 *  Manager; the engine would refuse it for a Teacher, who has no such link.
 *  Danger areas shows who is inside now. Rooms shows how many rooms are alone
 *  or cannot confirm a teacher and have not been acknowledged. Incidents shows how many
 *  incidents are open today (not acknowledged), none at 0 or on a failed call, and
 *  Pickup log has none by design. The vehicle and station numbers are gone
 *  with those pages. */

const POLL_MS = 15_000;

export type NavBadges = Partial<Record<ToolId, number>>;

export function useNavBadges(): NavBadges {
  const { role } = useAccount();
  const today = useToday();
  const tzOffset = useSite().site?.tzOffsetMinutes;
  const [badges, setBadges] = useState<NavBadges>({});

  useEffect(() => {
    let cancelled = false;

    const set = (tool: ToolId, count: number | undefined) => {
      if (cancelled) return;
      setBadges((current) => {
        const next = { ...current };
        if (count === undefined) delete next[tool];
        else next[tool] = count;
        return next;
      });
    };

    const load = () => {
      if (role === 'admin' && tzOffset !== undefined) {
        getAttendanceBadge(today, tzOffset, 'Staff').then((n) => set('attendance', n), () => set('attendance', undefined));
      }
      // No number at 0 or when the call fails: a missing badge says "unknown",
      // and a 0 would say "nobody is anywhere they should not be".
      getRoomsSummary().then((s) => set('rooms', s.attentionNow > 0 ? s.attentionNow : undefined), () => set('rooms', undefined));
      getIncidents({}).then((l) => set('incidents', l.tiles.open > 0 ? l.tiles.open : undefined), () => set('incidents', undefined));
      getZonesInNowCount().then((n) => set('intrusion', n > 0 ? n : undefined), () => set('intrusion', undefined));
    };

    load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [role, today, tzOffset]);

  return badges;
}
