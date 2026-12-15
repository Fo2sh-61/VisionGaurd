import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import '@/styles/people.css';
import { DataNotice, Empty, LoadError, toneColors } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { FilterChips } from '@/components/v2/FilterChips';
import { Segmented } from '@/components/v2/Segmented';
import { getGroups, getPeople, removePerson } from '@/services/api';
import type { DirectoryPerson, GroupSummary } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';
import { useToast } from '@/app/ToastContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import {
  EVERYONE, countByType, filterPeople, groupAttendance, groupOnSite, onPhone, photosText, typeLabel,
  type TypeFilter,
} from '@/app/peopleView';

/** People on a phone (spec 030, slice 2): the console's directory and groups
 *  with phone markup. A tab root, so it draws its own title. Who is shown and
 *  every figure come from `app/peopleView.ts`, shared with the console. The
 *  server decides who may open it; the route is admin-only. */

type View = 'list' | 'groups';

const NO_PEOPLE: DirectoryPerson[] = [];
const NO_GROUPS: GroupSummary[] = [];

export function People() {
  const { language } = useLanguage();
  const t = useT();
  const capability = useCapability('people');
  const navigate = useNavigate();
  const toast = useToast();

  const [view, setView] = useState<View>('list');
  const [type, setType] = useState<TypeFilter>('All');
  // Ask and Enrol land here with `?query=`; a group card leads here with
  // `?group=`. The group lives in the address, with no copy kept here.
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get('query') ?? '');
  const group = params.get('group') ?? '';
  useEffect(() => {
    if (params.get('group')) setView('list');
  }, [params]);

  function chooseGroup(next: string) {
    const copy = new URLSearchParams(params);
    if (next) copy.set('group', next); else copy.delete('group');
    setParams(copy, { replace: true });
  }

  const [confirming, setConfirming] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const confirmRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    confirmRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [confirming]);

  const {
    data: everyone, error: peopleError, loading: peopleLoading, reload: reloadPeople,
  } = useAsync(() => getPeople(language), [language], NO_PEOPLE);
  // The phone lists staff only: children and authorised adults are a console
  // list (spec 038, slice 3).
  const people = useMemo(() => everyone.filter(onPhone), [everyone]);
  const {
    data: groups, error: groupsError, loading: groupsLoading, reload: reloadGroups,
  } = useAsync(() => getGroups(language), [language], NO_GROUPS);

  /** "History" is Attendance with this person opened, not a page of its own. */
  function openHistory(p: DirectoryPerson) {
    navigate(`/attendance?person=${encodeURIComponent(p.name)}`);
  }

  /** Remove someone, then re-read both lists from the engine (never splice
   *  the row out locally: the engine knows whether it happened). */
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
      const reason = err instanceof Error && err.message
        ? err.message
        : t('state.couldNotLoad', { what: t('load.removal') });
      setRemoveError(reason);
      toast.show(reason, 'bad');
    } finally {
      setRemoving(false);
    }
  }

  const counts = useMemo(() => countByType(people), [people]);
  const filtered = useMemo(
    () => filterPeople(people, { type, group, query }),
    [people, type, query, group],
  );
  const known = !peopleLoading && !peopleError;

  const chips = [
    { value: 'All' as const, label: t('v2.people.typeAll'), count: counts.All },
    { value: 'Staff' as const, label: t('v2.people.typeStaff'), count: counts.Staff },
    { value: 'Visitor' as const, label: t('v2.people.typeVisitor'), count: counts.Visitor },
  ];

  return (
    <div className="ppl">
      <DataNotice capability={capability} />
      <LoadError error={peopleError} onRetry={reloadPeople} what="load.peopleDirectory" />

      <div className="ppl__head">
        <div className="ppl__title">
          <h1 className="ph1">{t('people.title')}</h1>
          <p className="plead">{t('v2.people.lead')}</p>
        </div>
        <button type="button" className="ppl-btn" onClick={() => navigate('/people/enrol')}>
          + {t('v2.people.enrolFace')}
        </button>
      </div>

      <div className="ppl-tabs">
        <Segmented<View>
          tabs
          value={view}
          onChange={(next) => { setView(next); setConfirming(null); }}
          options={[
            { value: 'list', label: t('v2.people.tabDirectory') },
            { value: 'groups', label: t('v2.people.tabGroups') },
          ]}
        />
      </div>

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
            <label className="ppl-search">
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2">
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('v2.people.searchName')}
                aria-label={t('v2.people.searchName')}
                enterKeyHint="search"
              />
            </label>
          </FilterChips>

          <div className="pcard ppl-list">
            {filtered.map((p) => {
              const pill = p.today ? toneColors[p.todayTone] : null;
              const asking = confirming === p.id;
              return (
                <div key={p.id || p.name} className="ppl-row">
                  <div className="ppl-row__top">
                    <Avatar name={p.name} size={28} />
                    <span className="ppl-row__name">{p.name}</span>
                    <span className="ppl-row__actions">
                      {p.type !== 'Visitor' && (
                        <button type="button" className="ppl-link" onClick={() => openHistory(p)}>
                          {t('v2.people.history')}
                        </button>
                      )}
                      {/* Two steps, with the consequence written out; no undo. */}
                      <button
                        type="button"
                        className="ppl-link ppl-link--quiet"
                        onClick={() => {
                          setRemoveError(null);
                          setConfirming(p.id);
                        }}
                      >
                        {t('v2.people.remove')}
                      </button>
                    </span>
                  </div>
                  <div className="ppl-row__meta">
                    <span>{typeLabel(t, p.type)}</span>
                    {p.group && <span>{p.group}</span>}
                    <span className={p.photoOnFile ? undefined : 'ppl-photos--none'}>{photosText(p, t)}</span>
                    {/* Blank when nothing records attendance: an empty
                        register is not the same claim as everybody absent. */}
                    {pill && p.today && (
                      <span className="ppl-pill" style={{ background: pill.bg, color: pill.fg }}>{p.today}</span>
                    )}
                  </div>
                  {asking && (
                    <div className="ppl-confirm" role="alert" ref={confirmRef}>
                      <span className="ppl-confirm__text">{t('people.removeSentence', { name: p.name })}</span>
                      <button
                        type="button"
                        className="ppl-confirm__go"
                        disabled={removing}
                        onClick={() => void remove(p)}
                      >
                        {t(removing ? 'v2.people.removing' : 'v2.people.remove')}
                      </button>
                      <button
                        type="button"
                        className="ppl-link ppl-link--quiet"
                        disabled={removing}
                        onClick={() => { setRemoveError(null); setConfirming(null); }}
                      >
                        {t('v2.people.cancel')}
                      </button>
                      {removeError && (
                        <span className="ppl-confirm__error" role="alert">{removeError}</span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}

            {peopleLoading && <div className="ppl-empty">{t('v2.people.loading')}</div>}
            {peopleError && !peopleLoading && <div className="ppl-empty">{t('v2.people.notListed')}</div>}
            {known && filtered.length === 0 && (
              <div className="ppl-empty">
                <Empty>
                  {query.trim()
                    ? t('v2.people.noOne')
                    : people.length === 0
                      ? t('v2.people.empty')
                      : t('v2.people.noneHere')}
                </Empty>
              </div>
            )}
            {known && (
              <div className="ppl-foot">
                {t('v2.people.peopleFoot', { n: filtered.length, m: counts[type] })}
              </div>
            )}
          </div>
        </>
      )}

      {view === 'groups' && (
        <>
          <p className="plead">{t('v2.people.groupsLead')}</p>
          <LoadError error={groupsError} onRetry={reloadGroups} what="load.groupList" />
          {groupsLoading && <p className="plead">{t('v2.people.groupsLoading')}</p>}
          {!groupsLoading && !groupsError && groups.length === 0 && (
            <p className="plead">{t('v2.people.noGroups')}</p>
          )}
          <div className="ppl-groups">
            {groups.map((g) => {
              const everyone = g.name === EVERYONE;
              const { pct, label } = groupAttendance(g, t);
              return (
                <div key={g.name} className="pcard ppl-group">
                  <div className="ppl-group__top">
                    <span className="ppl-group__name">{everyone ? t('attendance.everyone') : g.name}</span>
                    <span className="ppl-group__n">{t('v2.people.groupPeople', { n: g.people })}</span>
                  </div>
                  <div className="ppl-group__line">{groupOnSite(g, t)}</div>
                  {pct === null ? (
                    <div className="ppl-group__line">{t('v2.people.attNone')}</div>
                  ) : (
                    <>
                      <div className="ppl-group__att">
                        <span>{label}</span>
                        <b>{pct}%</b>
                      </div>
                      <div className="ppl-group__bar"><div style={{ width: `${pct}%` }} /></div>
                    </>
                  )}
                  <button
                    type="button"
                    className="ppl-link"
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
