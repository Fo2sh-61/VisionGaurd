import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { DataNotice, Empty, LoadError, toneColors } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { FilterChips } from '@/components/v2/FilterChips';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { getGroups, getPeople, removePerson } from '@/services/api';
import type { DirectoryPerson, GroupSummary } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';
import { useToast } from '@/app/ToastContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import type { MessageKey } from '@/i18n';

/** The engine's group that holds everyone. A filter on it is no filter. */
const EVERYONE = 'Everyone';

type View = 'list' | 'groups';
/** The design's chips: everyone, staff, visitors. A person of any other type
 *  the engine may still hold shows under All with their own type written out. */
type TypeFilter = 'All' | 'Staff' | 'Visitor';

const NO_PEOPLE: DirectoryPerson[] = [];
const NO_GROUPS: GroupSummary[] = [];

function typeLabel(t: ReturnType<typeof useT>, type: DirectoryPerson['type']): string {
  if (type === 'Staff') return t('v2.people.personStaff');
  if (type === 'Visitor') return t('v2.people.personVisitor');
  return t(`person.type.${type}` as MessageKey);
}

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
    data: people, error: peopleError, loading: peopleLoading, reload: reloadPeople,
  } = useAsync(() => getPeople(language), [language], NO_PEOPLE);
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
      toast.show(t('v2.people.removed', { name: p.name }));
      reloadPeople();
      reloadGroups();
    } catch (err) {
      setRemoveError(err instanceof Error ? err.message : p.name);
    } finally {
      setRemoving(false);
    }
  }

  // Real counts, from the rows the engine sent.
  const counts = useMemo(() => {
    const c: Record<TypeFilter, number> = { All: people.length, Staff: 0, Visitor: 0 };
    for (const p of people) {
      if (p.type === 'Staff') c.Staff += 1;
      else if (p.type === 'Visitor') c.Visitor += 1;
    }
    return c;
  }, [people]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return people.filter(
      (p) => (type === 'All' || p.type === type)
        && (!group || group === EVERYONE || p.group === group)
        && (!q || p.name.toLowerCase().includes(q)),
    );
  }, [people, type, query, group]);

  const known = !peopleLoading && !peopleError;

  const chips = [
    { value: 'All' as const, label: t('v2.people.typeAll'), count: counts.All },
    { value: 'Staff' as const, label: t('v2.people.typeStaff'), count: counts.Staff },
    { value: 'Visitor' as const, label: t('v2.people.typeVisitor'), count: counts.Visitor },
  ];

  return (
    <div className="v2p">
      <DataNotice capability={capability} />
      <LoadError error={peopleError} onRetry={reloadPeople} what="load.peopleDirectory" />
      <LoadError error={removeError} what="load.removal" />

      <PageHead
        title={t('people.title')}
        lead={t('v2.people.lead')}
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
            onChange={setType}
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

          <div className="v2p-table">
            <div className="v2p-cols v2p-head">
              <span>{t('v2.people.colName')}</span>
              <span>{t('v2.people.colType')}</span>
              <span>{t('v2.people.colGroup')}</span>
              <span>{t('v2.people.colFace')}</span>
              <span>{t('v2.people.colToday')}</span>
              <span />
            </div>

            {filtered.map((p) => {
              const pill = p.today ? toneColors[p.todayTone] : null;
              const asking = confirming === p.id;
              return (
                <div key={p.id || p.name} className="v2p-rowwrap">
                  <div className="v2p-cols v2p-row">
                    <span className="v2p-who">
                      <Avatar name={p.name} size={28} />
                      <span className="v2p-who__name">{p.name}</span>
                    </span>
                    <span className="v2p-muted">{typeLabel(t, p.type)}</span>
                    <span className="v2p-muted">{p.group}</span>
                    {/* What the cameras can actually do with this person: how
                        many faces are on file, or plainly that there is none. */}
                    <span className={`v2p-photos${p.photoOnFile ? '' : ' v2p-photos--none'}`}>
                      {p.photoOnFile
                        ? t(p.photos === 1 ? 'v2.people.photosOne' : 'v2.people.photosN', { n: p.photos })
                        : t('v2.people.noFace')}
                    </span>
                    {/* Blank when nothing is recording attendance — an empty
                        register is not the same claim as everybody absent. */}
                    <span>
                      {pill && p.today && (
                        <span className="v2p-pill" style={{ background: pill.bg, color: pill.fg }}>
                          {p.today}
                        </span>
                      )}
                    </span>
                    <span className="v2p-actions">
                      {p.type !== 'Visitor' && (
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
                      <span className="v2p-confirm__text">{t('people.removeSentence', { name: p.name })}</span>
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
              const pct = g.attendance30d === null ? null : Math.round(g.attendance30d * 100);
              const attLabel = g.recordedDays >= 30
                ? t('v2.people.attTerm')
                : g.recordedDays === 1
                  ? t('v2.people.attOneDay')
                  : t('v2.people.attDays', { n: g.recordedDays });
              return (
                <div key={g.name} className="v2p-group">
                  <div className="v2p-group__top">
                    <span className="v2p-group__name">{everyone ? t('attendance.everyone') : g.name}</span>
                    <span className="v2p-group__n">{t('v2.people.groupPeople', { n: g.people })}</span>
                  </div>
                  <div className="v2p-group__line">
                    {g.here === null
                      ? t('v2.people.onSiteUnknown')
                      : t('v2.people.onSiteToday', { n: g.here })}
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
                      setType('All');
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
    </div>
  );
}
