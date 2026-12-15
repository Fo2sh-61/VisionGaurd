import { useEffect, useMemo, useState } from 'react';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { Avatar } from '@/components/v2/Avatar';
import { toneColors } from '@/components/ui';
import { photosText, typeLabel } from '@/app/peopleView';
import {
  RELATIONS, linkState, linkText, linkTone, relationLabel,
} from '@/app/pickupView';
import { removeChildLink, setChildLink, updateProfile } from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import type { PersonProfile, Relation, Room } from '@/services/wire';
import type { DirectoryPerson } from '@/types';

const MAX_PHONES = 3;

/** One person's profile, at the side. A child shows the adults who may collect
 *  them; an adult shows the children they may collect, each with a last valid
 *  day that can be changed, cleared or removed. The phone numbers are saved
 *  only: nothing is sent to them, and the panel says so. */
export function ProfilePanel({
  person, profile, failed, kids, rooms, roomsFailed, today, onClose, onOpen, onChanged,
}: {
  person: DirectoryPerson;
  /** Null while it loads (or when it could not be). */
  profile: PersonProfile | null;
  failed: boolean;
  /** Every enrolled child, to pick from. */
  kids: DirectoryPerson[];
  rooms: Room[];
  roomsFailed: boolean;
  /** "YYYY-MM-DD", to word a permission as valid or ended. */
  today: string;
  onClose: () => void;
  onOpen: (id: string) => void;
  /** Read the profile (and what depends on it) again. */
  onChanged: () => Promise<void>;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const isChild = person.type === 'Child';
  const isAdult = person.type === 'Adult';

  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // The form while editing.
  const [family, setFamily] = useState('');
  const [roomId, setRoomId] = useState('');
  const [relation, setRelation] = useState<Relation | ''>('');
  const [phones, setPhones] = useState<string[]>([]);

  // The link being added.
  const [addChild, setAddChild] = useState('');
  const [addUntil, setAddUntil] = useState('');
  // The date typed on a link that has not been saved yet.
  const [dates, setDates] = useState<Record<string, string>>({});

  useEffect(() => {
    setEditing(false);
    setError(null);
    setDates({});
    setAddChild('');
    setAddUntil('');
  }, [person.id]);

  function startEdit() {
    if (!profile) return;
    setFamily(profile.family ?? '');
    setRoomId(profile.roomId ?? '');
    setRelation(profile.relation ?? '');
    setPhones(profile.phones.length ? profile.phones : []);
    setError(null);
    setEditing(true);
  }

  /** Run one write, then read again: the engine knows whether it happened. */
  async function run(action: () => Promise<unknown>, done?: () => void) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
      toast.show(t('v2.people.savedToast'));
      done?.();
    } catch (err) {
      const reason = err instanceof Error ? err.message : '';
      setError(t('v2.people.linkFailed', { reason: reason.replace(/[.\s]+$/, '') }));
    } finally {
      setBusy(false);
    }
  }

  function saveProfile() {
    const numbers = phones.map((p) => p.trim()).filter(Boolean);
    void run(
      () => updateProfile(person.id, {
        family: family.trim() || null,
        ...(isChild ? { roomId: roomId || null } : {}),
        ...(isAdult ? { relation: relation || null, phones: numbers } : {}),
      }),
      () => setEditing(false),
    );
  }

  const linkedIds = useMemo(
    () => new Set((profile?.mayCollect ?? []).map((l) => l.childId)),
    [profile],
  );
  const free = useMemo(
    () => kids.filter((k) => !linkedIds.has(k.id)).sort((a, b) => a.name.localeCompare(b.name)),
    [kids, linkedIds],
  );
  const roomName = (id: string | null) => rooms.find((r) => r.id === id)?.name ?? null;

  const chip = (tone: 'good' | 'warn' | 'bad' | 'neutral', text: string) => {
    const c = toneColors[tone];
    return <span className="v2p-pill" style={{ background: c.bg, color: c.fg }}>{text}</span>;
  };

  return (
    <DetailPanel
      label={t('v2.people.pfLabel', { name: person.name })}
      onClose={onClose}
      head={(
        <div className="v2p-pf__head">
          <Avatar name={person.name} size={52} />
          <div>
            <div className="v2p-pf__name">{person.name}</div>
            <div className="v2p-muted">{typeLabel(t, person.type)}</div>
          </div>
        </div>
      )}
    >
      {error && <div className="v2p-error" role="alert">{error}</div>}

      {!profile && !failed && <div className="v2p-muted">{t('v2.people.pfLoading')}</div>}
      {!profile && failed && <div className="v2p-error" role="alert">{t('v2.people.pfFailed')}</div>}

      {profile && !editing && (
        <>
          <dl className="v2p-pf__facts">
            <dt>{t('v2.people.pfFamily')}</dt>
            <dd>{profile.family ? t('v2.people.familyOf', { f: profile.family }) : t('v2.people.pfNoFamily')}</dd>
            {isChild && (
              <>
                <dt>{t('v2.people.pfRoom')}</dt>
                <dd>{roomName(profile.roomId) ?? t('v2.people.pfNoRoom')}</dd>
              </>
            )}
            {isAdult && (
              <>
                <dt>{t('v2.people.pfRelation')}</dt>
                <dd>{relationLabel(t, profile.relation) || t('v2.people.pfNoRelation')}</dd>
                <dt>{t('v2.people.pfPhones')}</dt>
                <dd>
                  {profile.phones.length === 0
                    ? t('v2.people.pfNoPhones')
                    : profile.phones.map((p) => <div key={p} dir="ltr" style={{ textAlign: 'start' }}>{p}</div>)}
                  <div className="v2p-hint">{t('v2.people.phoneSavedNote')}</div>
                </dd>
              </>
            )}
            <dt>{t('v2.people.pfFaces')}</dt>
            <dd>{photosText(person, t)}</dd>
          </dl>
          {(isChild || isAdult) && (
            <button type="button" className="v2p-btn v2p-btn--plain v2p-btn--sm" onClick={startEdit}>
              {t('v2.people.edit')}
            </button>
          )}
        </>
      )}

      {profile && editing && (
        <div className="v2p-pf__form">
          <label className="v2p-field">
            {t('v2.people.familyName')}
            <input
              className="v2p-input"
              value={family}
              onChange={(e) => setFamily(e.target.value)}
              placeholder={t('v2.people.familyPh')}
            />
          </label>
          {isChild && (
            <label className="v2p-field">
              {t('v2.people.roomLabel')}
              {rooms.length === 0 ? (
                <span className="v2p-hint">{t(roomsFailed ? 'v2.people.roomsFailed' : 'v2.people.noRooms')}</span>
              ) : (
                <select className="v2p-input" value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                  <option value="">{t('v2.people.pfNoRoom')}</option>
                  {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                </select>
              )}
            </label>
          )}
          {isAdult && (
            <>
              <label className="v2p-field">
                {t('v2.people.relationLabel')}
                <select
                  className="v2p-input"
                  value={relation}
                  onChange={(e) => setRelation(e.target.value as Relation | '')}
                >
                  <option value="">{t('v2.people.pfNoRelation')}</option>
                  {RELATIONS.map((r) => <option key={r} value={r}>{relationLabel(t, r)}</option>)}
                </select>
              </label>
              <PhoneFields phones={phones} onChange={setPhones} />
            </>
          )}
          <div className="v2p-pf__btns">
            <button type="button" className="v2p-btn v2p-btn--sm" disabled={busy} onClick={saveProfile}>
              {t('v2.people.saveProfile')}
            </button>
            <button
              type="button"
              className="v2p-btn v2p-btn--plain v2p-btn--sm"
              disabled={busy}
              onClick={() => setEditing(false)}
            >
              {t('v2.people.closeEdit')}
            </button>
          </div>
        </div>
      )}

      {profile && isAdult && (
        <section className="v2p-pf__sec">
          <h3 className="v2p-pf__h">{t('v2.people.pfMayCollect')}</h3>
          {profile.mayCollect.length === 0 && (
            <div className="v2p-muted">{t('v2.people.pfNoChildren')}</div>
          )}
          {profile.mayCollect.map((l) => {
            const state = linkState(l.validUntil, today);
            const typed = dates[l.childId];
            const shown = typed ?? l.validUntil ?? '';
            const changed = typed !== undefined && typed !== (l.validUntil ?? '') && typed !== '';
            return (
              <div key={l.childId} className="v2p-pf__link">
                <div className="v2p-pf__linktop">
                  <button type="button" className="v2p-link" onClick={() => onOpen(l.childId)}>
                    {l.childName}
                  </button>
                  {chip(linkTone(state), linkText(t, language, l.validUntil, today))}
                </div>
                <div className="v2p-pf__linkedit">
                  <input
                    type="date"
                    className="v2p-input v2p-input--sm"
                    aria-label={t('v2.people.linkDate')}
                    value={shown}
                    onChange={(e) => setDates((d) => ({ ...d, [l.childId]: e.target.value }))}
                  />
                  <button
                    type="button"
                    className="v2p-link"
                    disabled={busy || !changed}
                    onClick={() => void run(
                      () => setChildLink(person.id, l.childId, typed || null),
                      () => setDates((d) => { const { [l.childId]: _gone, ...rest } = d; return rest; }),
                    )}
                  >
                    {t('v2.people.linkSave')}
                  </button>
                  {l.validUntil && (
                    <button
                      type="button"
                      className="v2p-link"
                      disabled={busy}
                      onClick={() => void run(() => setChildLink(person.id, l.childId, null))}
                    >
                      {t('v2.people.linkClear')}
                    </button>
                  )}
                  <button
                    type="button"
                    className="v2p-link v2p-link--quiet"
                    disabled={busy}
                    onClick={() => void run(() => removeChildLink(person.id, l.childId))}
                  >
                    {t('v2.people.linkRemove')}
                  </button>
                </div>
              </div>
            );
          })}

          <div className="v2p-pf__add">
            <div className="v2p-pf__h2">{t('v2.people.linkAddTitle')}</div>
            {kids.length === 0 && <div className="v2p-muted">{t('v2.people.linkNoKids')}</div>}
            {kids.length > 0 && free.length === 0 && (
              <div className="v2p-muted">{t('v2.people.linkNoMore')}</div>
            )}
            {free.length > 0 && (
              <div className="v2p-pf__linkedit">
                <select
                  className="v2p-input v2p-input--sm"
                  aria-label={t('v2.people.linkPick')}
                  value={addChild}
                  onChange={(e) => setAddChild(e.target.value)}
                >
                  <option value="">{t('v2.people.linkPick')}</option>
                  {free.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
                </select>
                <input
                  type="date"
                  className="v2p-input v2p-input--sm"
                  aria-label={t('v2.people.untilOpt')}
                  value={addUntil}
                  onChange={(e) => setAddUntil(e.target.value)}
                />
                <button
                  type="button"
                  className="v2p-btn v2p-btn--sm"
                  disabled={busy || !addChild}
                  onClick={() => void run(
                    () => setChildLink(person.id, addChild, addUntil || null),
                    () => { setAddChild(''); setAddUntil(''); },
                  )}
                >
                  {t('v2.people.linkAdd')}
                </button>
              </div>
            )}
          </div>
        </section>
      )}

      {profile && isChild && (
        <section className="v2p-pf__sec">
          <h3 className="v2p-pf__h">{t('v2.people.pfCollectedBy', { name: person.name })}</h3>
          {profile.collectedBy.length === 0 && (
            <div className="v2p-muted">{t('v2.people.pfNoAdults')}</div>
          )}
          {profile.collectedBy.map((a) => {
            const state = linkState(a.validUntil, today);
            return (
              <div key={a.adultId} className="v2p-pf__link">
                <div className="v2p-pf__linktop">
                  <button type="button" className="v2p-link" onClick={() => onOpen(a.adultId)}>
                    {a.adultName}
                  </button>
                  {chip(linkTone(state), linkText(t, language, a.validUntil, today))}
                </div>
                {a.relation && <div className="v2p-muted">{relationLabel(t, a.relation)}</div>}
              </div>
            );
          })}
        </section>
      )}
    </DetailPanel>
  );
}

/** Up to three phone numbers. Saved only; the line under them says so. */
export function PhoneFields({ phones, onChange }: {
  phones: string[];
  onChange: (next: string[]) => void;
}) {
  const t = useT();
  const shown = phones.length === 0 ? [''] : phones;
  return (
    <div className="v2p-field">
      {t('v2.people.pfPhones')}
      {shown.map((p, i) => (
        // eslint-disable-next-line react/no-array-index-key
        <div key={i} className="v2p-pf__phone">
          <input
            className="v2p-input"
            dir="ltr"
            inputMode="tel"
            aria-label={t('v2.people.phoneLabel')}
            placeholder={t('v2.people.phonePh')}
            value={p}
            onChange={(e) => onChange(shown.map((x, j) => (j === i ? e.target.value : x)))}
          />
          {shown.length > 1 && (
            <button
              type="button"
              className="v2p-link v2p-link--quiet"
              onClick={() => onChange(shown.filter((_, j) => j !== i))}
            >
              {t('v2.people.linkRemove')}
            </button>
          )}
        </div>
      ))}
      {shown.length < MAX_PHONES && (
        <button
          type="button"
          className="v2p-link"
          style={{ alignSelf: 'flex-start' }}
          onClick={() => onChange([...shown, ''])}
        >
          {t('v2.people.phoneAdd')}
        </button>
      )}
      <span className="v2p-hint">{t('v2.people.phonesHelp')}</span>
    </div>
  );
}
