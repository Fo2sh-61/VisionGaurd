import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { DataNotice, Empty, LoadError, toneColors } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { FilterChips } from '@/components/v2/FilterChips';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { useToday } from '@/app/SiteContext';
import { ProfilePanel } from '@/components/people/ProfilePanel';
import { getEnding, getGroups, getPeople, getPickups, getRooms, removePerson } from '@/services/api';
import { formatDayMonthYear, formatTime } from '@/services/format';
import type { EndingSoon, PickupRow, Room } from '@/services/wire';
import type { DirectoryPerson, GroupSummary } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';
import { useProfiles } from '@/app/useProfiles';
import { useToast } from '@/app/ToastContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import {
  EVERYONE, countByType, filterPeople, groupAttendance, groupOnSite, photosText, typeLabel,
  type TypeFilter,
} from '@/app/peopleView';
import { linkState, relationLabel, todayFor, todayToneFor } from '@/app/pickupView';

type View = 'list' | 'groups';
const NO_PEOPLE: DirectoryPerson[] = [];
const NO_GROUPS: GroupSummary[] = [];
const NO_ENDING: EndingSoon[] = [];
const NO_ROWS: PickupRow[] = [];
const NO_ROOMS: Room[] = [];

export function People() {
  const { language } = useLanguage();
  const t = useT();
  const capability = useCapability('people');
  const navigate = useNavigate();
  const toast = useToast();
  // A hint for the interface, never a permission: the engine refuses a
  // non-administrator whatever this console decides to draw.

  const [view, setView] = useState<View>('list');
  const [type, setType] = useState<TypeFilter>('All');
  // Ask lands here with the question resolved, and a group card leads here
  // with `?group=`. A link nothing reads is decoration.
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get('query') ?? '');
  const group = params.get('group') ?? '';
  // Ctrl K searches while this page is already showing: follow the address.
  const askedQuery = params.get('query');
  useEffect(() => { if (askedQuery !== null) setQuery(askedQuery); }, [askedQuery]);
  useEffect(() => {
    // A link that names a group is a link to the people in it.
    if (params.get('group')) setView('list');
  }, [params]);

  function chooseGroup(next: string) {
    const copy = new URLSearchParams(params);
    if (next) copy.set('group', next); else copy.delete('group');
    setParams(copy, { replace: true });
  }

  // Which row is mid-confirmation, and what the last removal said if it failed.
  const [confirming, setConfirming] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  const {
    data: allPeople, error: peopleError, loading: peopleLoading, reload: reloadPeople,
  } = useAsync(() => getPeople(language), [language], NO_PEOPLE);
  const people = allPeople;
  const { profiles, failed, refresh, reset } = useProfiles(people);
  // Permissions that end within 30 days, and today's door rows. Either can
  // fail on its own: the tile then says so and the Today column stays empty.
  const {
    data: ending, error: endingError, loading: endingLoading, reload: reloadEnding,
  } = useAsync(() => getEnding(30), [], NO_ENDING);
  const { data: rooms, error: roomsError } = useAsync(() => getRooms(), [], NO_ROOMS);
  const today = useToday();   // the site's date, not this computer's
  const { data: todayRows } = useAsync(() => getPickups({}), [today], NO_ROWS, 60_000);
  const [family, setFamily] = useState('');
  const [endingOnly, setEndingOnly] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const {
    data: groups, error: groupsError, loading: groupsLoading, reload: reloadGroups,
  } = useAsync(() => getGroups(language), [language], NO_GROUPS);

  /** "History" is Attendance with this person opened, not a page of its own. */
  function openHistory(p: DirectoryPerson) {
    navigate(`/attendance?person=${encodeURIComponent(p.name)}`);
  }

  /** Remove someone, then re-read the directory from the engine.
   *
   *  Re-reading rather than splicing the row out locally: the engine is the
   *  one that knows whether it happened, and a list that removes the row on
   *  its own initiative would keep looking right after a failure. */
  async function remove(p: DirectoryPerson) {
    setRemoving(true);
    setRemoveError(null);
    try {
      await removePerson(p.id);
      setConfirming(null);
      if (openId === p.id) setOpenId(null);
      const linked = p.type === 'Child' || p.type === 'Adult';
      toast.show(t(linked ? 'v2.people.removedLinked' : 'v2.people.removed', { name: p.name }));
      reloadPeople();
      reloadGroups();
      reloadEnding();
      reset();
    } catch (err) {
      setRemoveError(err instanceof Error ? err.message : p.name);
    } finally {
      setRemoving(false);
    }
  }

  // Real counts, from the rows the engine sent.
  const counts = useMemo(() => countByType(people), [people]);

  const endingIds = useMemo(() => new Set(ending.map((e) => e.adultId)), [ending]);
  /** The soonest end among each adult's ending permissions. */
  const endingDate = useMemo(() => {
    const m = new Map<string, string>();
    for (const e of ending) {
      const cur = m.get(e.adultId);
      if (!cur || e.validUntil < cur) m.set(e.adultId, e.validUntil);
    }
    return m;
  }, [ending]);
  const familyOf = (p: DirectoryPerson): string | null => profiles[p.id]?.family ?? null;
  const families = useMemo(
    () => Array.from(new Set(Object.values(profiles).map((pr) => pr.family).filter((f): f is string => !!f)))
      .sort((a, b) => a.localeCompare(b)),
    [profiles],
  );
  const filtered = useMemo(
    () => filterPeople(people, { type, group, query, family, familyOf })
      .filter((p) => !endingOnly || endingIds.has(p.id)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [people, type, query, group, family, profiles, endingOnly, endingIds],
  );
  // Opening a panel reads that profile fresh: the other side of a link may
  // have changed since the list was read.
  useEffect(() => {
    if (openId) void refresh(openId).catch(() => undefined);
  }, [openId, refresh]);
  const open = openId ? people.find((p) => p.id === openId) ?? null : null;
  const kids = useMemo(() => people.filter((p) => p.type === 'Child'), [people]);

  /** What the row says in "Role or relation" and "Team or family". */
  function roleOf(p: DirectoryPerson): string {
    const pr = profiles[p.id];
    if (p.type === 'Adult') return relationLabel(t, pr?.relation);
    if (p.type === 'Child') return rooms.find((r) => r.id === pr?.roomId)?.name ?? '';
    return p.sub && p.sub !== p.group ? p.sub : '';
  }
  function teamOf(p: DirectoryPerson): string {
    if (p.type === 'Adult' || p.type === 'Child') {
      const f = profiles[p.id]?.family;
      return f ? t('v2.people.familyOf', { f }) : '';
    }
    return p.group;
  }
  /** The row's permission chip for an adult: ended, or ending soon. */
  function permissionChip(p: DirectoryPerson): { tone: 'bad' | 'warn'; text: string } | null {
    if (p.type !== 'Adult') return null;
    const links = profiles[p.id]?.mayCollect ?? [];
    if (links.length > 0 && links.every((l) => linkState(l.validUntil, today) === 'ended')) {
      return { tone: 'bad', text: t('v2.people.permEnded') };
    }
    const soon = endingDate.get(p.id);
    return soon
      ? { tone: 'warn', text: t('v2.people.endsOn', { d: formatDayMonthYear(soon, language) }) }
      : null;
  }
  function todayText(p: DirectoryPerson): string {
    return p.type === 'Child' || p.type === 'Adult'
      ? todayFor(t, language, p.type, p.id, todayRows, formatTime)
      : p.today;
  }

  const known = !peopleLoading && !peopleError;

  const chips = [
    { value: 'All' as const, label: t('v2.people.typeAll'), count: counts.All },
    { value: 'Staff' as const, label: t('v2.people.typeStaff'), count: counts.Staff },
    { value: 'Adult' as const, label: t('v2.people.typeAdult'), count: counts.Adult },
    { value: 'Child' as const, label: t('v2.people.typeChild'), count: counts.Child },
  ];

  return (
    <div className="v2p">
      <DataNotice capability={capability} />
      <LoadError error={peopleError} onRetry={reloadPeople} what="load.peopleDirectory" />
      <LoadError error={removeError} what="load.removal" />

      <PageHead
        title={t('people.title')}
        lead={(
          <>
            {t('v2.people.lead')}
            <div className="v2p-sub" style={{ color: 'var(--tx3)', fontSize: 12.5, marginTop: 4 }}>
              {t('v2.people.sub')}
            </div>
          </>
        )}
        actions={(
          <button
            type="button"
            className="v2p-btn v2p-btn--head"
            onClick={() => navigate('/people/enrol')}
          >
            + {t('v2.people.enrolFace')}
          </button>
        )}
      />

      <Segmented<View>
        tabs
        value={view}
        onChange={(next) => { setView(next); setConfirming(null); }}
        options={[
          { value: 'list', label: t('v2.people.tabDirectory') },
          { value: 'groups', label: t('v2.people.tabGroups') },
        ]}
      />

      {view === 'list' && (
        <>
          <FilterChips<TypeFilter>
            value={type}
            onChange={(next) => { setType(next); setEndingOnly(false); }}
            options={known ? chips : chips.map((c) => ({ ...c, count: undefined }))}
            removable={group ? {
              label: t('v2.people.groupIs', { g: group }),
              title: t('v2.people.clearGroup'),
              onRemove: () => chooseGroup(''),
            } : undefined}
          >
            <label className="v2p-search">
              <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2">
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('v2.people.searchName')}
                aria-label={t('v2.people.searchName')}
              />
            </label>
          </FilterChips>

          <div className="v2p-tools">
            <button
              type="button"
              className={`v2p-ending${endingOnly ? ' v2p-ending--on' : ''}`}
              aria-pressed={endingOnly}
              disabled={!!endingError}
              onClick={() => {
                setEndingOnly((on) => !on);
                setType('Adult');
              }}
            >
              <b>{endingError || endingLoading ? '—' : endingIds.size}</b>
              <span>⏳ {t('v2.people.endingTile')}</span>
            </button>
            {endingError && <span className="v2p-hint">{t('v2.people.endingUnknown')}</span>}
            {endingOnly && !endingError && <span className="v2p-hint">{t('v2.people.endingFilter')}</span>}
            <label className="v2p-sel">
              <span className="v2p-sel__l">{t('v2.people.familyLabel')}</span>
              <select
                className="v2p-input v2p-input--sm"
                value={family}
                onChange={(e) => setFamily(e.target.value)}
              >
                <option value="">{t('v2.people.familyAll')}</option>
                {families.map((f) => <option key={f} value={f}>{t('v2.people.familyOf', { f })}</option>)}
              </select>
            </label>
          </div>

          <div className="v2p-table">
            <div className="v2p-cols v2p-cols--7 v2p-head">
              <span>{t('v2.people.colName')}</span>
              <span>{t('v2.people.colType')}</span>
              <span>{t('v2.people.colRole')}</span>
              <span>{t('v2.people.colFamily')}</span>
              <span>{t('v2.people.colFace')}</span>
              <span>{t('v2.people.colToday')}</span>
              <span />
            </div>

            {filtered.map((p) => {
              const today1 = todayText(p);
              const pill = today1 ? toneColors[p.type === 'Child' || p.type === 'Adult' ? todayToneFor(p.type, p.id, todayRows) : p.todayTone] : null;
              const asking = confirming === p.id;
              const perm = permissionChip(p);
              const linked = p.type === 'Child' || p.type === 'Adult';
              return (
                <div key={p.id || p.name} className="v2p-rowwrap">
                  <div className="v2p-cols v2p-cols--7 v2p-row">
                    <span className="v2p-who">
                      <Avatar name={p.name} size={28} />
                      <span className="v2p-who__name">{p.name}</span>
                      {perm && (
                        <span
                          className="v2p-pill"
                          style={{ background: toneColors[perm.tone].bg, color: toneColors[perm.tone].fg }}
                        >
                          {perm.text}
                        </span>
                      )}
                    </span>
                    <span className="v2p-muted">{typeLabel(t, p.type)}</span>
                    <span className="v2p-muted">{roleOf(p)}</span>
                    <span className="v2p-muted">{teamOf(p)}</span>
                    {/* What the cameras can actually do with this person: how
                        many faces are on file, or plainly that there is none. */}
                    <span className={`v2p-photos${p.photoOnFile ? '' : ' v2p-photos--none'}`}>
                      {photosText(p, t)}
                    </span>
                    {/* Blank when nothing is recording attendance — an empty
                        register is not the same claim as everybody absent. */}
                    <span>
                      {pill && today1 && (
                        <span className="v2p-pill" style={{ background: pill.bg, color: pill.fg }}>
                          {today1}
                        </span>
                      )}
                    </span>
                    <span className="v2p-actions">
                      {linked ? (
                        <button type="button" className="v2p-link" onClick={() => setOpenId(p.id)}>
                          {t('v2.people.profileOpen')}
                        </button>
                      ) : (
                        <button type="button" className="v2p-link" onClick={() => openHistory(p)}>
                          {t('v2.people.history')}
                        </button>
                      )}
                      {/* Two steps, with the consequence written out; no undo. */}
                      <button
                          type="button"
                          className="v2p-link v2p-link--quiet"
                          onClick={() => {
                            setRemoveError(null);
                            setConfirming(p.id);
                          }}
                        >
                          {t('v2.people.remove')}
                      </button>
                    </span>
                  </div>
                  {asking && (
                    <div className="v2p-confirm" role="alert">
                      <span className="v2p-confirm__text">
                        {p.type === 'Child'
                          ? t('v2.people.removeChild', { name: p.name })
                          : p.type === 'Adult'
                            ? t('v2.people.removeAdult', { name: p.name })
                            : t('people.removeSentence', { name: p.name })}
                      </span>
                      <button
                        type="button"
                        className="v2p-confirm__go"
                        disabled={removing}
                        onClick={() => void remove(p)}
                      >
                        {t(removing ? 'v2.people.removing' : 'v2.people.remove')}
                      </button>
                      <button
                        type="button"
                        className="v2p-link v2p-link--quiet"
                        disabled={removing}
                        onClick={() => setConfirming(null)}
                      >
                        {t('v2.people.cancel')}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}

            {peopleLoading && <div className="v2p-empty">{t('v2.people.loading')}</div>}
            {peopleError && !peopleLoading && <div className="v2p-empty">{t('v2.people.notListed')}</div>}
            {known && filtered.length === 0 && (
              <Empty className="v2p-empty">
                {query.trim()
                  ? t('v2.people.noOne')
                  : people.length === 0
                    ? t('v2.people.empty')
                    : t('v2.people.noneHere')}
              </Empty>
            )}
            {known && (
              <div className="v2p-foot">
                {t('v2.people.peopleFoot', { n: filtered.length, m: counts[type] })}
              </div>
            )}
          </div>
        </>
      )}

      {view === 'groups' && (
        <>
          <div className="v2p-lead">{t('v2.people.groupsLead')}</div>
          <LoadError error={groupsError} onRetry={reloadGroups} what="load.groupList" />
          {groupsLoading && <div className="v2p-lead">{t('v2.people.groupsLoading')}</div>}
          {!groupsLoading && !groupsError && groups.length === 0 && (
            <div className="v2p-lead">{t('v2.people.noGroups')}</div>
          )}
          <div className="v2p-groups">
            {groups.map((g) => {
              const everyone = g.name === EVERYONE;
              // The figure with the days it rests on, or "no data": never a
              // 0% for a period nothing was watching.
              const { pct, label: attLabel } = groupAttendance(g, t);
              return (
                <div key={g.name} className="v2p-group">
                  <div className="v2p-group__top">
                    <span className="v2p-group__name">{everyone ? t('attendance.everyone') : g.name}</span>
                    <span className="v2p-group__n">{t('v2.people.groupPeople', { n: g.people })}</span>
                  </div>
                  <div className="v2p-group__line">
                    {groupOnSite(g, t)}
                  </div>
                  {pct === null ? (
                    <div className="v2p-group__line">{t('v2.people.attNone')}</div>
                  ) : (
                    <>
                      <div className="v2p-group__att">
                        <span>{attLabel}</span>
                        <b>{pct}%</b>
                      </div>
                      <div className="v2p-group__bar"><div style={{ width: `${pct}%` }} /></div>
                    </>
                  )}
                  <button
                    type="button"
                    className="v2p-link"
                    onClick={() => {
                      setView('list');
                      setType('Staff');
                      setEndingOnly(false);
                      setQuery('');
                      setConfirming(null);
                      chooseGroup(everyone ? '' : g.name);
                    }}
                  >
                    {t('v2.people.seeWho')}
                  </button>
                </div>
              );
            })}
          </div>
        </>
      )}

      {open && (open.type === 'Child' || open.type === 'Adult') && (
        <ProfilePanel
          person={open}
          profile={profiles[open.id] ?? null}
          failed={!!failed[open.id]}
          kids={kids}
          rooms={rooms}
          roomsFailed={!!roomsError}
          today={today}
          onClose={() => setOpenId(null)}
          onOpen={setOpenId}
          onChanged={async () => {
            await refresh(open.id);
            reloadEnding();
          }}
        />
      )}
    </div>
  );
}
