import { useMemo, useState } from 'react';
import { useAsync } from '@/app/useAsync';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useSettingsWords, type SettingsWord } from '@/app/settingsWords';
import { LoadError, Toggle } from '@/components/ui';
import { Section } from '@/components/settings/SettingsParts';
import { getParents, setParentNumber, updateParent } from '@/services/api';
import type { Parent, ParentList, SchoolProfile, SiteSettingsUpdate } from '@/services/wire';

/*  Settings > Parents on a phone: the WhatsApp state (honestly "Not
 *  connected"), the six messages parents can get, and who gets them.
 *
 *  Nothing here is made up. The three WhatsApp figures are dashes because
 *  nothing sends or counts messages yet, and there is no test send. A switch is
 *  shown as changed only once the engine has answered. The phone does not show
 *  anyone's number; the console does. */

type MsgKey =
  | 'parentMsgArrived' | 'parentMsgPickedUp' | 'parentMsgNewAtPickup'
  | 'parentMsgLatePickup' | 'parentMsgNotArrived' | 'parentMsgDaySummary';

const MESSAGES: { key: MsgKey; name: SettingsWord; sub: SettingsWord; icon: string; tone: string }[] = [
  { key: 'parentMsgArrived', name: 'mArrived', sub: 'mArrivedS', tone: 'var(--ac)',
    icon: 'M3 12h12M11 8l4 4-4 4M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4' },
  { key: 'parentMsgPickedUp', name: 'mPicked', sub: 'mPickedS', tone: 'var(--ac)',
    icon: 'M21 12H9M13 8l-4 4 4 4M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4' },
  { key: 'parentMsgNewAtPickup', name: 'mNew', sub: 'mNewS', tone: 'var(--rd)',
    icon: 'M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z' },
  { key: 'parentMsgLatePickup', name: 'mLate', sub: 'mLateS', tone: 'var(--am)',
    icon: 'M12 8v4l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z' },
  { key: 'parentMsgNotArrived', name: 'mNotArrived', sub: 'mNotArrivedS', tone: 'var(--am)',
    icon: 'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM10 15l4 4M14 15l-4 4' },
  { key: 'parentMsgDaySummary', name: 'mDay', sub: 'mDayS', tone: 'var(--ac)',
    icon: 'M4 4h16v12H5.2L4 17.2zM8 8h8M8 12h5' },
];

type Filter = 'all' | 'on' | 'paused';

const reason = (e: unknown) => (e instanceof Error && e.message ? e.message : '');

export function ParentsCards({ profile, saving, save, show }: {
  profile: SchoolProfile | null;
  saving: boolean;
  save: (change: SiteSettingsUpdate) => Promise<boolean>;
  show: (card: 'whatsapp' | 'messages' | 'who') => boolean;
}) {
  const w = useSettingsWords();
  const { language } = useLanguage();
  const fmt = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');

  return (
    <>
      {show('whatsapp') && (
        <Section title={w('waTitle')}>
          <div className="ns-wa" role="status">
            <span className="ns-wa__dot" aria-hidden />
            {w('waNotConnected')}
          </div>
          <div className="ns-wa-tiles">
            {([['waFamilies'], ['waWeek'], ['waDelivered']] as const).map(([k]) => (
              <div key={k} className="ns-wa-tile">
                <div className="ns-wa-tile__v" aria-label="—">—</div>
                <div className="ns-wa-tile__l">{w(k)}</div>
              </div>
            ))}
          </div>
        </Section>
      )}

      {show('messages') && (
        <Section title={w('msgT')} lead={w('msgS')}>
          {!profile && <div className="set-sub">{w('loading')}</div>}
          {profile && MESSAGES.filter((m) => profile[m.key] !== undefined).map((m) => {
            const on = profile[m.key] === true;
            return (
              <div key={m.key} className="set-line ns-msg">
                <span className="ns-msg__ic" style={{ color: on ? m.tone : 'var(--tx3)' }} aria-hidden>
                  <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
                    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={m.icon} /></svg>
                </span>
                <div className="set-line__text">
                  <div className="set-name">{w(m.name)}</div>
                  <div className="set-sub">{w(m.sub)}</div>
                </div>
                <Toggle
                  on={on}
                  label={w(m.name)}
                  onToggle={() => { if (!saving) void save({ [m.key]: !on }); }}
                />
              </div>
            );
          })}
        </Section>
      )}

      {show('who') && <WhoGetsMessages fmt={fmt} />}
    </>
  );
}

function WhoGetsMessages({ fmt }: { fmt: (v: number) => string }) {
  const w = useSettingsWords();
  const toast = useToast();
  const { language } = useLanguage();
  const list = useAsync<ParentList | null>(() => getParents(), [], null);
  const [filter, setFilter] = useState<Filter>('all');
  const [room, setRoom] = useState('');
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const parents = list.data?.parents ?? [];
  const without = list.data?.withoutNumber ?? [];

  const rooms = useMemo(() => {
    const seen = new Map<string, string>();
    for (const p of list.data?.parents ?? []) {
      for (const c of p.children) if (c.roomId && c.room) seen.set(c.roomId, c.room);
    }
    return [...seen.entries()];
  }, [list.data]);

  const count = (f: Filter) => parents.filter((p) => f === 'all' || (f === 'on') === p.receiving).length;
  const digits = (v: string) => v.replace(/\D/g, '');
  const needle = q.trim().toLowerCase();
  const shown = parents
    .filter((p) => filter === 'all' || (filter === 'on') === p.receiving)
    .filter((p) => !room || p.children.some((c) => c.roomId === room))
    .filter((p) => !needle
      || p.name.toLowerCase().includes(needle)
      || (digits(needle) !== '' && digits(p.number ?? '').includes(digits(needle))));

  async function change(p: Parent, patch: { language?: 'en' | 'ar'; receiving?: boolean }) {
    setBusy(p.id);
    setError(null);
    try {
      await updateParent(p.id, patch);
      toast.show(language === 'ar' ? 'تم الحفظ.' : 'Saved.');
      list.reload();
    } catch (e) {
      setError(w('saveFailed', { reason: reason(e) }));
    } finally {
      setBusy(null);
    }
  }

  const hint = (p: Parent) => {
    const kids = p.children
      .map((c) => `${c.name.split(' ')[0]}${c.room ? ` (${c.room})` : ''}`)
      .join(w('and'));
    return (p.relation === 'father' ? w('fatherOf') : w('motherOf')) + kids;
  };

  const chips: [Filter, SettingsWord][] = [['all', 'fAll'], ['on', 'fOn'], ['paused', 'fPaused']];

  return (
    <Section title={w('whoT')} lead={w('whoS', { n: fmt(parents.length) })}>
      <LoadError error={list.error ? w('loadFailed', { reason: list.error }) : null} onRetry={list.reload} />
      {error && <div className="set-err" role="alert">{error}</div>}
      {list.loading && !list.data && !list.error && <div className="set-sub">{w('loading')}</div>}

      {list.data && (
        <>
          <div className="set-chips">
            {chips.map(([f, label]) => (
              <button
                key={f}
                type="button"
                className={`chip-btn ${filter === f ? 'chip-btn--on' : 'chip-btn--off'}`}
                aria-pressed={filter === f}
                onClick={() => setFilter(f)}
              >
                {w(label)} · {fmt(count(f))}
              </button>
            ))}
          </div>
          <input
            className="input set-input ns-gap"
            type="search"
            value={q}
            placeholder={w('search')}
            aria-label={w('search')}
            onChange={(e) => setQ(e.target.value)}
          />
          {rooms.length > 0 && (
            <select
              className="st-select ns-gap"
              value={room}
              aria-label={w('allRooms')}
              onChange={(e) => setRoom(e.target.value)}
            >
              <option value="">{w('allRooms')}</option>
              {rooms.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          )}

          {shown.length === 0 && <div className="set-sub ns-gap">{w('none')}</div>}
          {shown.map((p) => (
            <div key={p.id} className="set-line ns-par">
              <div className="set-line__text">
                <div className="set-name">
                  {p.name}
                  {!p.receiving && <span className="ns-tag">{w('paused')}</span>}
                </div>
                <div className="set-sub">{hint(p)}</div>
              </div>
              <div className="st-seg" role="group" aria-label={w('langLabel')}>
                {(['en', 'ar'] as const).map((l) => (
                  <button
                    key={l}
                    type="button"
                    aria-pressed={p.language === l}
                    disabled={busy === p.id}
                    onClick={() => { if (p.language !== l) void change(p, { language: l }); }}
                  >
                    {l === 'en' ? 'EN' : 'ع'}
                  </button>
                ))}
              </div>
              <Toggle
                on={p.receiving}
                label={w('switchLabel', { name: p.name })}
                onToggle={() => { if (busy !== p.id) void change(p, { receiving: !p.receiving }); }}
              />
            </div>
          ))}

          {!adding && (
            <button
              type="button"
              className="chip-btn chip-btn--off set-add ns-gap"
              onClick={() => { setAdding(true); setError(null); }}
            >
              {w('add')}
            </button>
          )}
          {adding && (
            <AddNumber
              options={without}
              onCancel={() => setAdding(false)}
              onSaved={() => { setAdding(false); toast.show(w('numberSaved')); list.reload(); }}
            />
          )}
        </>
      )}
    </Section>
  );
}

/** The inline "Add number" form. The engine checks the number ("+" and 8 to 15
 *  digits) and its words are shown as they come. */
function AddNumber({ options, onCancel, onSaved }: {
  options: Parent[];
  onCancel: () => void;
  onSaved: () => void;
}) {
  const w = useSettingsWords();
  const [id, setId] = useState(options[0]?.id ?? '');
  const [number, setNumber] = useState('+');
  const [lang, setLang] = useState<'en' | 'ar'>('ar');
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  if (options.length === 0) {
    return (
      <div className="set-form">
        <div className="set-sub">{w('nobodyToAdd')}</div>
        <button type="button" className="chip-btn chip-btn--off set-add" onClick={onCancel}>{w('cancel')}</button>
      </div>
    );
  }

  async function submit() {
    setSending(true);
    setError(null);
    try {
      await setParentNumber(id, number.trim(), lang);
      onSaved();
    } catch (e) {
      setError(reason(e) || w('saveFailed', { reason: '' }));
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="set-form">
      <label className="set-sub" htmlFor="ns-add-parent">{w('parentL')}</label>
      <select id="ns-add-parent" className="st-select" value={id} onChange={(e) => setId(e.target.value)}>
        {options.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <label className="set-sub" htmlFor="ns-add-number">{w('numberL')}</label>
      <input
        id="ns-add-number"
        className="input set-input"
        type="tel"
        dir="ltr"
        inputMode="tel"
        value={number}
        onChange={(e) => setNumber(e.target.value)}
      />
      <div className="st-seg" role="group" aria-label={w('langLabel')}>
        {(['ar', 'en'] as const).map((l) => (
          <button key={l} type="button" aria-pressed={lang === l} onClick={() => setLang(l)}>
            {l === 'en' ? 'EN' : 'ع'}
          </button>
        ))}
      </div>
      {error && <div className="set-err" role="alert">{error}</div>}
      <div className="set-chips">
        <button type="button" className="chip-btn chip-btn--on" disabled={sending} onClick={() => void submit()}>
          {w('save')}
        </button>
        <button type="button" className="chip-btn chip-btn--off" disabled={sending} onClick={onCancel}>
          {w('cancel')}
        </button>
      </div>
    </div>
  );
}
