import { useState, type ReactNode } from 'react';
import { settingId } from '@/app/settingsIndex';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Badge, Card, LoadError, Toggle } from '@/components/ui';
import { getParents, setParentNumber, updateParent } from '@/services/api';
import type { Parent, ParentList, SchoolProfile, SiteSettingsUpdate } from '@/services/wire';

type MsgKey = 'parentMsgArrived' | 'parentMsgPickedUp' | 'parentMsgNewAtPickup'
  | 'parentMsgLatePickup' | 'parentMsgNotArrived' | 'parentMsgDaySummary';

/** The six messages, with the design's icon and tone. */
const MESSAGES: { key: MsgKey; name: string; sub: string; tone: string; d: string }[] = [
  { key: 'parentMsgArrived', name: 'v2.settings.msgArrived', sub: 'v2.settings.msgArrivedS', tone: 'var(--ac)',
    d: 'M3 12h12M11 8l4 4-4 4M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4' },
  { key: 'parentMsgPickedUp', name: 'v2.settings.msgPicked', sub: 'v2.settings.msgPickedS', tone: 'var(--ac)',
    d: 'M21 12H9M13 8l-4 4 4 4M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4' },
  { key: 'parentMsgNewAtPickup', name: 'v2.settings.msgNew', sub: 'v2.settings.msgNewS', tone: 'var(--rd)',
    d: 'M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z' },
  { key: 'parentMsgLatePickup', name: 'v2.settings.msgLate', sub: 'v2.settings.msgLateS', tone: 'var(--am)',
    d: 'M12 8v4l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z' },
  { key: 'parentMsgNotArrived', name: 'v2.settings.msgNot', sub: 'v2.settings.msgNotS', tone: 'var(--am)',
    d: 'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM10 15l4 4M14 15l-4 4' },
  { key: 'parentMsgDaySummary', name: 'v2.settings.msgDay', sub: 'v2.settings.msgDayS', tone: 'var(--ac)',
    d: 'M4 4h16v12H5.2L4 17.2zM8 8h8M8 12h5' },
];

type Filter = 'all' | 'receiving' | 'paused';

/** Settings > Parents (design, 19 Dec 2026). WhatsApp is not connected, so the
 *  top card says so and the figures are dashes; the switches and the list are
 *  real settings the engine keeps for the day it is. */
export function ParentsSettings({ profile, saving, save, children }: {
  profile: SchoolProfile | null;
  saving: boolean;
  save: (change: SiteSettingsUpdate) => Promise<boolean>;
  /** The WhatsApp card, drawn by the page. */
  children: ReactNode;
}) {
  const { t } = useLanguage();
  const msgs = profile ? MESSAGES.filter((m) => profile[m.key] !== undefined) : [];
  return (
    <>
      {children}
      {msgs.length > 0 && profile && (
        <Card>
          <div className="st-card__t">{t('v2.settings.msgTitle')}</div>
          <div className="st-card__s">{t('v2.settings.msgS')}</div>
          {msgs.map((m, i) => {
            const on = profile[m.key] === true;
            return (
              <div key={m.key} className={`st-row${i === 0 ? ' st-row--first' : ''}`}>
                <span
                  aria-hidden
                  style={{
                    width: 34, height: 34, borderRadius: 10, display: 'grid', placeItems: 'center', flex: 'none',
                    color: m.tone, background: `color-mix(in srgb, ${m.tone} 14%, transparent)`,
                  }}
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d={m.d} />
                  </svg>
                </span>
                <div className="st-row__text">
                  <div className="st-row__l">{t(m.name as never)}</div>
                  <div className="st-row__s">{t(m.sub as never)}</div>
                </div>
                <Toggle
                  on={on}
                  onToggle={() => { if (!saving) void save({ [m.key]: !on }); }}
                  label={t(m.name as never)}
                />
              </div>
            );
          })}
        </Card>
      )}
      <WhoGetsMessages />
    </>
  );
}

function WhoGetsMessages() {
  const { t } = useLanguage();
  const toast = useToast();
  const list = useAsync<ParentList | null>(() => getParents(), [], null);
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [room, setRoom] = useState('');
  const [adding, setAdding] = useState(false);
  const [pick, setPick] = useState('');
  const [number, setNumber] = useState('');
  const [lang, setLang] = useState<'en' | 'ar'>('ar');
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);

  const data = list.data;
  const parents = data?.parents ?? [];
  const without = data?.withoutNumber ?? [];
  const reasonOf = (e: unknown) => (e instanceof Error ? e.message : t('common.engineRefused'));

  const rooms = new Map<string, string>();
  for (const p of parents) for (const c of p.children) if (c.roomId) rooms.set(c.roomId, c.room ?? c.roomId);

  const receiving = parents.filter((p) => p.receiving).length;
  const q = query.trim().toLowerCase();
  const shown = parents.filter((p) =>
    (filter === 'all' || (filter === 'receiving') === p.receiving)
    && (!room || p.children.some((c) => c.roomId === room))
    && (!q || p.name.toLowerCase().includes(q) || (p.number ?? '').replace(/\s/g, '').includes(q.replace(/\s/g, ''))));

  async function change(p: Parent, patch: { language?: 'en' | 'ar'; receiving?: boolean }) {
    setRowError(null);
    try {
      await updateParent(p.id, patch);
      list.reload();
    } catch (e) {
      setRowError(t('v2.settings.whoFailed', { reason: reasonOf(e) }));
    }
  }

  function openForm() {
    const first = without[0];
    setPick(first?.id ?? '');
    setLang(first?.language ?? 'ar');
    setNumber('+20 ');
    setFormError(null);
    setAdding(true);
  }

  async function saveNumber() {
    if (!pick || busy) return;
    setBusy(true);
    setFormError(null);
    try {
      await setParentNumber(pick, number.trim(), lang);
      toast.show(t('v2.settings.whoSaved'));
      setAdding(false);
      list.reload();
    } catch (e) {
      setFormError(reasonOf(e));
    } finally {
      setBusy(false);
    }
  }

  const hint = (p: Parent) => {
    const kids = p.children.map((c) => (c.room ? `${c.name} (${c.room})` : c.name)).join(', ');
    return t(p.relation === 'father' ? 'v2.settings.whoFatherOf' : 'v2.settings.whoMotherOf', { children: kids });
  };

  const chip = (key: Filter, label: string, n: number) => (
    <button
      key={key}
      type="button"
      className={`chip-btn chip-btn--${filter === key ? 'on' : 'off'}`}
      aria-pressed={filter === key}
      onClick={() => setFilter(key)}
    >
      {label} {n.toLocaleString()}
    </button>
  );

  return (
    <div id={settingId('section-parents')}><Card>
      <div className="st-card__head">
        <div>
          <div className="st-card__t">{t('v2.settings.whoTitle')}</div>
          <div className="st-card__s">{t('v2.settings.whoS', { n: parents.length.toLocaleString() })}</div>
        </div>
        <button type="button" className="chip-btn chip-btn--on" onClick={() => (adding ? setAdding(false) : openForm())}>
          {t('v2.settings.whoAdd')}
        </button>
      </div>

      {adding && (
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', padding: '8px 0 12px' }}>
          {without.length === 0 ? (
            <span style={{ fontSize: 13, color: 'var(--tx2)' }}>{t('v2.settings.whoNoOne')}</span>
          ) : (
            <>
              <select
                className="st-select"
                value={pick}
                aria-label={t('v2.settings.whoParent')}
                onChange={(e) => {
                  setPick(e.target.value);
                  setLang(without.find((p) => p.id === e.target.value)?.language ?? lang);
                }}
              >
                {without.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <input
                className="st-time"
                dir="ltr"
                value={number}
                placeholder={t('v2.settings.whoNumber')}
                aria-label={t('v2.settings.whoNumber')}
                onChange={(e) => setNumber(e.target.value)}
              />
              <LangSeg value={lang} onChange={setLang} />
              <button type="button" className="chip-btn chip-btn--on" disabled={busy} onClick={() => void saveNumber()}>
                {t('v2.settings.whoSave')}
              </button>
            </>
          )}
          <button type="button" className="chip-btn chip-btn--off" onClick={() => setAdding(false)}>
            {t('v2.settings.whoCancel')}
          </button>
          {formError && (
            <div role="alert" style={{ flexBasis: '100%', fontSize: 13, color: 'var(--rd)' }}>{formError}</div>
          )}
        </div>
      )}

      <LoadError error={list.error} onRetry={list.reload} />
      {rowError && <div role="alert" style={{ fontSize: 13, color: 'var(--rd)', padding: '4px 0' }}>{rowError}</div>}

      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', padding: '6px 0 10px' }}>
        {chip('all', t('v2.settings.whoAll'), parents.length)}
        {chip('receiving', t('v2.settings.whoReceiving'), receiving)}
        {chip('paused', t('v2.settings.whoPaused'), parents.length - receiving)}
        <input
          className="st-time"
          style={{ flex: 1, minWidth: 160 }}
          value={query}
          placeholder={t('v2.settings.whoSearch')}
          aria-label={t('v2.settings.whoSearch')}
          onChange={(e) => setQuery(e.target.value)}
        />
        {rooms.size > 0 && (
          <select className="st-select" style={{ minWidth: 130 }} value={room} aria-label={t('v2.settings.whoRoom')} onChange={(e) => setRoom(e.target.value)}>
            <option value="">{t('v2.settings.whoAllRooms')}</option>
            {[...rooms].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        )}
      </div>

      {list.loading && !data && !list.error && (
        <div style={{ fontSize: 13, color: 'var(--tx3)' }}>{t('v2.settings.whoLoading')}</div>
      )}
      {data && shown.length === 0 && (
        <div style={{ fontSize: 13, color: 'var(--tx2)', padding: '8px 0' }}>{t('v2.settings.whoNone')}</div>
      )}
      {shown.map((p, i) => (
        <div key={p.id} className={`st-row${i === 0 ? ' st-row--first' : ''}`}>
          <div className="st-row__text">
            <div className="st-row__l">
              {p.name}
              {!p.receiving && <> <Badge tone="warn">{t('v2.settings.whoPausedTag')}</Badge></>}
            </div>
            <div className="st-row__s">{hint(p)}</div>
          </div>
          <span dir="ltr" style={{ fontSize: 13, color: 'var(--tx2)', fontVariantNumeric: 'tabular-nums' }}>{p.number}</span>
          <LangSeg value={p.language} onChange={(l) => void change(p, { language: l })} />
          <Toggle
            on={p.receiving}
            onToggle={() => void change(p, { receiving: !p.receiving })}
            label={t('v2.settings.whoSwitch', { name: p.name })}
          />
        </div>
      ))}
    </Card></div>
  );
}

/** EN | ع, the language of the messages one number gets. */
function LangSeg({ value, onChange }: { value: 'en' | 'ar'; onChange: (l: 'en' | 'ar') => void }) {
  return (
    <span className="st-seg">
      {([['en', 'EN'], ['ar', 'ع']] as const).map(([k, label]) => (
        <button key={k} type="button" aria-pressed={value === k} onClick={() => { if (value !== k) onChange(k); }}>
          {label}
        </button>
      ))}
    </span>
  );
}
