import { useMemo, useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useAsync } from '@/app/useAsync';
import { getRollCallCandidates } from '@/services/api';
import type { RollCall } from '@/services/wire';

/** "Add someone": an enrolled person who is not on the list yet, for the
 *  visitor who walked in or the child nobody expected. Adding puts them on
 *  the list as not out yet; they are never marked out by being added. The
 *  console's component, drawn inside the list on a phone. */
export function AddPerson({ call, onAdd, onClose, busy }: {
  call: RollCall;
  onAdd: (personId: string) => void;
  onClose: () => void;
  busy: boolean;
}) {
  const { t } = useLanguage();
  const { data, error, loading } = useAsync(() => getRollCallCandidates(call.id), [call.id], null);
  const [query, setQuery] = useState('');

  const options = useMemo(() => {
    const listed = new Set(call.members.map((m) => m.personId));
    const q = query.trim().toLowerCase();
    return (data ?? [])
      .filter((p) => !listed.has(p.personId))
      .filter((p) => !q || p.name.toLowerCase().includes(q));
  }, [data, call.members, query]);

  return (
    <div className="rcadd">
      <div className="rcadd__head">
        <span className="rcadd__title">{t('v2.rollcall.addTitle')}</span>
        <button type="button" className="rc__btn" onClick={onClose}>{t('v2.rollcall.addClose')}</button>
      </div>
      <input
        className="rc__input"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={t('v2.rollcall.addSearch')}
        aria-label={t('v2.rollcall.addSearch')}
      />
      {error && <div className="rc__error" role="alert">{t('v2.rollcall.actionFailed', { reason: error })}</div>}
      <div className="rcadd__list">
        {!loading && !error && options.length === 0 && (
          <div className="rc__muted">{t(query.trim() ? 'v2.rollcall.addNoMatch' : 'v2.rollcall.addNone')}</div>
        )}
        {options.map((p) => (
          <button key={p.personId} type="button" className="rcadd__row" disabled={busy} onClick={() => onAdd(p.personId)}>
            <span className="rcadd__name">{p.name}</span>
            <span className="rc__muted">{p.roomName || p.team}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
