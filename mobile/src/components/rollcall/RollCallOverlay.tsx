import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import {
  clockText, doorLine, elapsedSeconds, groupNotOut, notOutOf, outOf,
} from '@/app/rollcallView';
import { useRollCall } from '@/app/useRollCall';
import { formatClock, formatCount, formatTime } from '@/services/format';
import type { RollCall, RollMember } from '@/services/wire';
import '@/styles/nursery/rollcall.css';
import { AddPerson } from './AddPerson';
import { ExitTiles, RollCallViews, useRollCameras } from './RollCallCameras';

/** The emergency roll call, over every screen while one runs (spec 038 slice 4
 *  on the console; spec 039 on the phone). Put it once, inside the app frame:
 *  it draws nothing until a call exists, and then it covers the whole screen,
 *  tab bar included, whether the call was started here or on another screen.
 *
 *  Two lists: not out yet, by the child's own room with staff last, and out
 *  safely, each with how they got there. A face at a door moves someone across
 *  by itself; anyone else is moved by a tap that names who did it. "Not out
 *  yet" means not seen at a door and not marked: it never says "inside", and
 *  a hand mark never reads as automatic. */
export function RollCallOverlay() {
  const { call, final, endedElsewhere } = useRollCall();
  const body = call ? <Running call={call} />
    : final ? <Final call={final} />
    : endedElsewhere ? <EndedElsewhere />
    : null;
  return body ? createPortal(body, document.body) : null;
}

function useNow(running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    setNow(Date.now());
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [running]);
  return now;
}

/** Closing the summary while still on the start screen would only show that
 *  screen again; go home instead. */
function useCloseSummary(): () => void {
  const { closeFinal } = useRollCall();
  const navigate = useNavigate();
  const here = useLocation().pathname;
  return () => {
    closeFinal();
    if (here === '/evacuation') navigate('/', { replace: true });
  };
}

function WalkIcon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M13 4a1 1 0 1 0 2 0 1 1 0 0 0-2 0M10 21l2-6 3 3v3M8 12l3-4 3 2 3 1M12 15l-2-3" />
    </svg>
  );
}

function Running({ call }: { call: RollCall }) {
  const { language, t } = useLanguage();
  const { busy, actionError, pollError, mark, add, end, clearActionError } = useRollCall();
  const now = useNow(true);
  const rolls = useRollCameras();
  const [target, setTarget] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [ending, setEnding] = useState(false);

  const notOut = notOutOf(call);
  const out = outOf(call);
  const groups = groupNotOut(t, notOut);
  const children = notOut.filter((m) => m.kind === 'child').length;
  const staff = notOut.length - children;
  const pct = call.members.length ? Math.round((out.length / call.members.length) * 100) : 0;
  const line = doorLine(call);
  const n = (v: number) => formatCount(v, language);

  async function tap(m: RollMember) {
    await mark(m.personId, true);
    setTarget(null);
  }

  const people = (
    <div className="rc__card">
      <div className="rc__colhead rc__colhead--red">{t('v2.rollcall.listNotOut', { n: n(notOut.length) })}</div>
      {notOut.length === 0 && <div className="rc__pad rc__muted">{t('v2.rollcall.listEmptyNotOut')}</div>}
      {groups.map((g) => (
        <div key={g.key} className="rc__group">
          <div className="rc__grouphead">{g.label} · {n(g.members.length)}</div>
          {g.members.map((m) => (
            <NotOutRow
              key={m.personId} member={m} asking={target === m.personId} busy={busy}
              onAsk={() => { clearActionError(); setTarget(m.personId); }}
              onCancel={() => setTarget(null)}
              onYes={() => void tap(m)}
            />
          ))}
        </div>
      ))}
      <div className="rc__addrow">
        {adding ? (
          <AddPerson call={call} busy={busy} onClose={() => setAdding(false)} onAdd={(id) => void add(id)} />
        ) : (
          <button type="button" className="rc__btn" onClick={() => setAdding(true)}>
            + {t('v2.rollcall.add')}
          </button>
        )}
      </div>

      <div className="rc__colhead rc__colhead--green">{t('v2.rollcall.listOut', { n: n(out.length) })}</div>
      {out.length === 0 && <div className="rc__pad rc__muted">{t('v2.rollcall.listEmptyOut')}</div>}
      {out.map((m) => (
        <OutRow key={m.personId} member={m} busy={busy} onUndo={() => void mark(m.personId, false)} />
      ))}
    </div>
  );

  return (
    <div className="rc" role="dialog" aria-modal="true" aria-label={t('v2.rollcall.title')}>
      <div className="rc__band">
        <div className="rc__bandtop">
          <span className="rc__bandicon"><WalkIcon /></span>
          <div className="rc__bandmain">
            <div className="rc__title">
              {t('v2.rollcall.title')}
              <span className="rc__pulse" aria-hidden="true" />
            </div>
            <div className="rc__sub">
              {t('v2.rollcall.startedLine', { who: call.startedBy, t: formatTime(call.startedAt, language) })}
            </div>
          </div>
        </div>
        <div className="rc__bandrow">
          <div className="rc__timer">
            <span className="rc__timerlabel">{t('v2.rollcall.running')}</span>
            <span className="rc__time" dir="ltr">{clockText(elapsedSeconds(call, now))}</span>
          </div>
          <button type="button" className="rc__end" onClick={() => { clearActionError(); setEnding(true); }}>
            {t('v2.rollcall.end')}
          </button>
        </div>
      </div>

      {ending && (
        <div className="rc__confirm" role="alert">
          <span>
            {call.members.length === 0
              ? t('v2.rollcall.endEmpty')
              : notOut.length === 0
              ? t('v2.rollcall.endAllOut')
              : t('v2.rollcall.endNotOut', { n: n(notOut.length) })}
          </span>
          <div className="rc__confirmrow">
            <button type="button" className="rc__btn rc__btn--red" disabled={busy} onClick={() => void end()}>
              {busy ? t('v2.rollcall.ending') : t('v2.rollcall.endYes')}
            </button>
            <button type="button" className="rc__btn" onClick={() => setEnding(false)}>
              {t('v2.rollcall.endKeep')}
            </button>
          </div>
        </div>
      )}

      <div className="rc__stats">
        <div className={`rc__stat${notOut.length > 0 ? ' rc__stat--red' : ' rc__stat--green'}`}>
          <div className="rc__statnum">{n(notOut.length)}</div>
          <div className="rc__statlabel">{t('v2.rollcall.statNotOut')}</div>
          <div className="rc__statnote">
            {notOut.length === 0
              ? t('v2.rollcall.statNobody')
              : t('v2.rollcall.statNotOutChips', { c: n(children), s: n(staff) })}
          </div>
        </div>
        <div className="rc__stat rc__stat--green">
          <div className="rc__statnum">
            {t('v2.rollcall.statOutOf', { a: n(out.length), b: n(call.members.length) })}
          </div>
          <div className="rc__statlabel">{t('v2.rollcall.statOut')}</div>
          <div className="rc__bar" aria-hidden="true"><div style={{ width: `${pct}%` }} /></div>
        </div>
        {call.unknownSeen > 0 && (
          <div className="rc__stat">
            <div className="rc__statnum">{n(call.unknownSeen)}</div>
            <div className="rc__statlabel">{t('v2.rollcall.statUnknown')}</div>
            <div className="rc__statnote">{t('v2.rollcall.statUnknownNote')}</div>
          </div>
        )}
      </div>

      <div className="rc__body">
        {actionError && (
          <div className="rc__error" role="alert">{t('v2.rollcall.actionFailed', { reason: actionError })}</div>
        )}
        {pollError && (
          <div className="rc__warn" role="status">{t('v2.rollcall.pollFailed', { reason: pollError })}</div>
        )}
        {call.staffNote && (
          <div className="rc__warn" role="status">{t('v2.rollcall.staffNote')}</div>
        )}

        {line.kind === 'none' && <div className="rc__warn">{t('v2.rollcall.doorsNone')}</div>}
        {line.kind === 'off' && (
          <div className="rc__warn">{t('v2.rollcall.doorsNoReason')} {t('v2.rollcall.doorsByHand')}</div>
        )}
        {line.kind === 'on' && line.online.length > 0 && (
          <div className="rc__muted">{t('v2.rollcall.doorsReading', { names: line.online.join(', ') })}</div>
        )}
        {line.kind === 'on' && line.offline.length > 0 && (
          <div className="rc__warn">{t('v2.rollcall.doorsOffline', { names: line.offline.join(', ') })}</div>
        )}

        <ExitTiles call={call} cameras={rolls.cameras} />

        <RollCallViews
          call={call}
          rolls={rolls}
          peopleLabel={t(notOut.length > 0 ? 'v2.rollcall.listNotOut' : 'v2.rollcall.listOut', {
            n: n(notOut.length > 0 ? notOut.length : out.length),
          })}
          people={people}
        />
      </div>
    </div>
  );
}

function kindText(t: ReturnType<typeof useLanguage>['t'], m: RollMember): string {
  return t(m.kind === 'staff' ? 'v2.rollcall.kindStaff' : 'v2.rollcall.kindChild');
}

function NotOutRow({ member: m, asking, busy, onAsk, onCancel, onYes }: {
  member: RollMember; asking: boolean; busy: boolean;
  onAsk: () => void; onCancel: () => void; onYes: () => void;
}) {
  const { language, t } = useLanguage();
  // Decided by seenToday alone: a time is a bonus, never the test.
  const staff = m.kind === 'staff';
  const seen = !m.seenToday
    ? t(staff ? 'v2.rollcall.notSeenStaff' : 'v2.rollcall.notSeenChild')
    : m.lastSeenAt
      ? t('v2.rollcall.lastSeen', { t: formatTime(m.lastSeenAt, language) })
      : t(staff ? 'v2.rollcall.seenStaff' : 'v2.rollcall.seenChild');
  if (asking) {
    return (
      <div className="rc__row rc__row--ask">
        <span className="rc__ask">{t('v2.rollcall.markAsk', { name: m.name })}</span>
        <div className="rc__askrow">
          <button type="button" className="rc__btn rc__btn--red" disabled={busy} onClick={onYes}>
            {t('v2.rollcall.markYes')}
          </button>
          <button type="button" className="rc__btn" onClick={onCancel}>{t('v2.rollcall.cancel')}</button>
        </div>
      </div>
    );
  }
  return (
    <button type="button" className="rc__row rc__row--tap" title={t('v2.rollcall.tapToMark')} onClick={onAsk}>
      <span className="rc__box" aria-hidden="true" />
      <span className="rc__who">
        <span className="rc__name">{m.name} <span className="rc__kind">· {kindText(t, m)}</span></span>
        <span className="rc__muted">{seen}</span>
      </span>
    </button>
  );
}

function OutRow({ member: m, busy, onUndo }: { member: RollMember; busy: boolean; onUndo: () => void }) {
  const { t } = useLanguage();
  const at = formatClock(m.outAt) ?? '';
  const how = m.outHow === 'face'
    ? (m.outCamera
      ? t('v2.rollcall.howFace', { camera: m.outCamera, t: at })
      : t('v2.rollcall.howFaceNoCamera', { t: at }))
    : m.outHow === 'hand'
      ? t('v2.rollcall.howHand', { who: m.outBy ?? '', t: at })
      : t('v2.rollcall.howPicked');
  return (
    <div className="rc__row">
      <span className="rc__box rc__box--on" aria-hidden="true">✓</span>
      <span className="rc__who">
        <span className="rc__name">{m.name} <span className="rc__kind">· {kindText(t, m)}</span></span>
        <span className="rc__muted" dir="auto">{how}</span>
      </span>
      {m.outHow === 'hand' && (
        <button type="button" className="rc__btn" disabled={busy} onClick={onUndo}>
          {t('v2.rollcall.undo')}
        </button>
      )}
    </div>
  );
}

/** A call that ended on another screen and whose list this account may not
 *  read: a plain notice and a way to the incident, never a made-up summary. */
function EndedElsewhere() {
  const { t } = useLanguage();
  const { closeFinal } = useRollCall();
  const close = useCloseSummary();
  return (
    <div className="rc" role="dialog" aria-modal="true" aria-label={t('v2.rollcall.finalTitle')}>
      <div className="rc__band rc__band--done">
        <div className="rc__bandtop">
          <span className="rc__bandicon"><WalkIcon /></span>
          <div className="rc__bandmain">
            <div className="rc__title">{t('v2.rollcall.finalTitle')}</div>
            <div className="rc__sub">{t('v2.rollcall.endedElsewhere')}</div>
          </div>
        </div>
        <div className="rc__bandrow">
          <button type="button" className="rc__end" onClick={close}>{t('v2.rollcall.finalClose')}</button>
        </div>
      </div>
      <div className="rc__body">
        <div className="rc__addrow">
          <Link className="rc__btn" to="/incidents" onClick={closeFinal}>
            {t('v2.rollcall.finalIncident')}
          </Link>
        </div>
      </div>
    </div>
  );
}

/** What this phone sees after it ends the call: how it ended, and who was not
 *  marked out. The same record is in Incidents. */
function Final({ call }: { call: RollCall }) {
  const { language, t } = useLanguage();
  const { closeFinal } = useRollCall();
  const close = useCloseSummary();
  const notOut = notOutOf(call);
  const out = call.members.length - notOut.length;
  const seconds = elapsedSeconds(call, Date.now());
  const groups = groupNotOut(t, notOut);
  const n = (v: number) => formatCount(v, language);

  return (
    <div className="rc" role="dialog" aria-modal="true" aria-label={t('v2.rollcall.finalTitle')}>
      <div className="rc__band rc__band--done">
        <div className="rc__bandtop">
          <span className="rc__bandicon"><WalkIcon /></span>
          <div className="rc__bandmain">
            <div className="rc__title">{t('v2.rollcall.finalTitle')}</div>
            <div className="rc__sub rc__sub--wrap">
              {t('v2.rollcall.finalLine', {
                who: call.endedBy ?? call.startedBy,
                t: formatTime(call.endedAt, language),
                d: clockText(seconds),
              })}
            </div>
          </div>
        </div>
        <div className="rc__bandrow">
          <button type="button" className="rc__end" onClick={close}>{t('v2.rollcall.finalClose')}</button>
        </div>
      </div>
      <div className="rc__body">
        <div className="rc__stats rc__stats--flow">
          <div className={`rc__stat${notOut.length > 0 ? ' rc__stat--red' : ' rc__stat--green'}`}>
            <div className="rc__statnum">
              {t('v2.rollcall.statOutOf', { a: n(out), b: n(call.members.length) })}
            </div>
            <div className="rc__statlabel">{t('v2.rollcall.statOut')}</div>
            <div className="rc__statnote">
              {call.members.length === 0
                ? t('v2.rollcall.finalEmpty')
                : notOut.length === 0
                ? t('v2.rollcall.finalAllOut')
                : t('v2.rollcall.finalNotOut', { n: n(notOut.length) })}
            </div>
          </div>
        </div>
        {groups.length > 0 && (
          <div className="rc__card">
            {groups.map((g) => (
              <div key={g.key} className="rc__group">
                <div className="rc__grouphead">{g.label} · {n(g.members.length)}</div>
                {g.members.map((m) => (
                  <div key={m.personId} className="rc__row">
                    <span className="rc__box" aria-hidden="true" />
                    <span className="rc__who">
                      <span className="rc__name">{m.name} <span className="rc__kind">· {kindText(t, m)}</span></span>
                    </span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
        <div className="rc__addrow">
          <Link
            className="rc__btn"
            to={`/incidents?incident=${encodeURIComponent(`rollcall:${call.id}`)}`}
            onClick={closeFinal}
          >
            {t('v2.rollcall.finalIncident')}
          </Link>
        </div>
      </div>
    </div>
  );
}
