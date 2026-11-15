/** Ask VisionGuard: the chat panel docked on the right of Home.
 *
 *  Answers stay in the chat. Each one can carry a button that opens the page
 *  behind it, with the question's filters already applied — the same deep link
 *  the engine returns, never one built here.
 *
 *  **Every sentence is built here from what the engine sent**: the query it
 *  ran, its parameters, its figures and its rows. The engine writes no prose
 *  and neither does the model that read the question. A question it could not
 *  place, or a subsystem that is off, comes back as a note code, worded from
 *  the catalogue like every other note.
 *
 *  The plan (Premium / Limited) and the token meter come from the engine
 *  (`/ask/usage`, then from each answer). If the plan cannot be read, no plan
 *  is shown at all: a chip or a meter we cannot vouch for would be invented.
 *
 *  It draws into the shell's right-hand slot, like a DetailPanel, so the page
 *  keeps its own scroll beside it. */

import { useContext, useEffect, useState, type KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useSite } from '@/app/SiteContext';
import { useLanguage, type Translate } from '@/app/LanguageContext';
import {
  type ChatMessage, newChat, refreshUsage, send, upsell, useAskChat,
} from '@/app/askChat';
import { NAV } from '@/app/navigation';
import { Plate } from '@/components/Plate';
import { DetailSlotContext } from '@/components/v2/DetailPanel';
import { isKnownKey, type Language, type MessageKey } from '@/i18n';
import { SUGGESTED_QUESTIONS } from '@/services/content';
import {
  formatCount, formatMetric, formatShortDate, formatTime,
} from '@/services/format';
import { noteSentence } from '@/services/notes';
import type { AttentionItem, ToolId } from '@/types';
import type * as W from '@/services/wire';

/** How many evidence rows an answer draws. The rest are on the page. */
const ROWS_SHOWN = 6;

/** The meter turns amber when less than this share of the day is left. */
const LOW_SHARE = 0.15;

/** A brief row asks this when clicked. Kinds no question covers open the
 *  item's own page instead — an answer to a different question is not one. */
const BRIEF_QUESTION: Partial<Record<ToolId, MessageKey>> = {
  attendance: 'ask.q.absent',
  intrusion: 'ask.q.lab',
  cameras: 'v2.home.askQCameras',
  // Not vehicles or system: a blacklisted car, an expired permit and a full
  // disk each need their own answer, and "how many cars came in" is not it.
  // Those rows open the item itself.
};

function briefKey(hour: number): MessageKey {
  if (hour < 12) return 'v2.home.askBrief';
  if (hour < 18) return 'v2.home.askBriefAfternoon';
  return 'v2.home.askBriefEvening';
}

/** The name of the page a deep link opens, or null for one the menu lacks. */
function pageName(to: string, t: Translate): string | null {
  const path = to.split(/[?#]/)[0];
  const entry = NAV.find((n) => path === n.path || path.startsWith(`${n.path}/`));
  return entry ? t(`nav.${entry.id}.label` as MessageKey) : null;
}

interface Worded {
  text: string;
  stats: { n: string; l: string; tone: string }[];
  rows: { k: string; v: string }[];
  more: number;
  plate: string | null;
  note: string | null;
  open: string | null;
}

const TONE: Record<string, string> = {
  info: 'var(--tx)', warn: 'var(--am)', critical: 'var(--rd)',
};

function wordAnswer(a: W.AskAnswer, t: Translate, lang: Language): Worded {
  const out: Worded = {
    text: '', stats: [], rows: [], more: 0, plate: null, note: null, open: a.deepLink,
  };

  if (a.outcome !== 'answered') {
    // The engine's own reason is the whole answer. The allowance is a
    // figure, so it gets its digits grouped like every other figure.
    if (a.note?.code === 'ask.quota_spent') {
      out.text = t('note.ask.quota_spent', {
        allowance: formatCount(Number(a.note.args.allowance ?? 0), lang),
      });
    } else {
      out.text = noteSentence(t, a.note) ?? t('ask.noMatch');
    }
    return out;
  }

  const query = a.understood?.query ?? '';
  const p = a.understood?.params ?? {};
  const n = a.rows.length;
  const args = {
    n: formatCount(n, lang),
    date: p.date ? formatShortDate(p.date, lang) : '',
    subject: p.subject ?? '',
    person: p.person ?? '',
    group: p.group ?? '',
    place: p.place ?? '',
  };
  const zeroKey = `v2.home.a.${query}0`;
  const key = n === 0 && isKnownKey(zeroKey) ? zeroKey : `v2.home.a.${query}`;
  out.text = t((isKnownKey(key) ? key : 'v2.home.a.other') as MessageKey, args);

  out.stats = a.headline.map((m) => {
    const s = formatMetric(m, lang);
    return { n: s.value, l: s.label, tone: TONE[m.severity ?? 'info'] ?? 'var(--tx)' };
  });
  out.rows = a.rows.slice(0, ROWS_SHOWN).map((r) => ({
    k: r.label,
    v: [
      r.at ? formatTime(r.at, lang) : '',
      // "3" is a gate number, not a camera anybody could find by name.
      r.camera && r.camera !== r.label && !/^\d+$/.test(r.camera) ? r.camera : '',
      r.confidence !== null && r.confidence !== undefined
        ? `${formatCount(Math.round(r.confidence * 100), lang)}%` : '',
    ].filter(Boolean).join(' · ') || '—',
  }));
  out.more = Math.max(0, n - ROWS_SHOWN);
  if ((query === 'vehicle_passes' || query === 'vehicle_registered') && p.plate && n > 0) {
    out.plate = a.rows[0].label;
  }
  // Words that left the site, said under the answer rather than instead of it.
  out.note = noteSentence(t, a.note);
  return out;
}

export function AskPanel({ brief, briefReady, briefLine }: {
  /** Home's "Needs your attention" items, newest first. */
  brief: AttentionItem[];
  /** The feed can be vouched for. Otherwise `briefLine` says why not. */
  briefReady: boolean;
  briefLine: string;
}) {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const slot = useContext(DetailSlotContext);
  const chat = useAskChat();
  const { site } = useSite();
  const [question, setQuestion] = useState('');
  const [briefAt, setBriefAt] = useState(() => new Date());
  const isAdmin = account.role === 'admin';
  const firstName = account.name.split(' ')[0];

  useEffect(() => { void refreshUsage(); }, []);
  const briefIds = brief.map((b) => b.id).join('|');
  useEffect(() => { setBriefAt(new Date()); }, [briefIds]);

  const usage = chat.usage;
  const limited = usage?.plan === 'limited' && usage.allowance !== null;
  const allowance = limited ? usage.allowance ?? 0 : 0;
  const left = limited ? Math.max(0, allowance - usage.used) : 0;
  const spent = limited && left <= 0;
  const fmt = (n: number) => formatCount(n, language);

  function ask(text: string, shown?: string) {
    // While an answer is on its way the question waits in the box rather
    // than vanishing.
    if (chat.busy || !text.trim()) return;
    setQuestion('');
    void send(text, shown);
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') ask(question);
  }

  const shownBrief = brief.slice(0, 3);
  const briefQuestions = shownBrief
    .map((b) => BRIEF_QUESTION[b.to])
    .filter((q): q is MessageKey => Boolean(q));
  // The suggestions the brief did not already ask. An IT account never sees
  // attendance ones: the engine would only refuse them.
  const starters = SUGGESTED_QUESTIONS
    .filter((q) => isAdmin || q !== 'ask.q.absent')
    .filter((q) => !briefQuestions.includes(q))
    .slice(0, 3);

  const empty = chat.messages.length === 0 && !chat.busy;
  const plan = usage === null ? null : limited ? 'limited' : 'unlimited';
  const footNote = plan === 'limited'
    ? t('v2.home.askNoteL', { m: fmt(allowance) })
    : plan === 'unlimited' ? t('v2.home.askNoteU') : t('v2.home.askNoteBare');

  const panel = (
    <aside className="ask" aria-label={t('v2.home.askTitle')}>
      <div className="ask__card">
        <div className="ask__head">
          <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 24, height: 24 }} />
          <span className="ask__title">{t('v2.home.askTitle')}</span>
          {plan && (
            <span
              className={`ask__plan ask__plan--${plan}`}
              title={plan === 'limited'
                ? t('v2.home.askNoteL', { m: fmt(allowance) }) : t('v2.home.askPremiumT')}
            >
              {t(plan === 'limited' ? 'v2.home.askLimited' : 'v2.home.askPremium')}
            </span>
          )}
          <span style={{ flex: 1 }} />
          {!empty && (
            <button
              type="button"
              className="ask__new"
              title={t('v2.home.askNew')}
              aria-label={t('v2.home.askNew')}
              onClick={newChat}
              disabled={chat.busy}
            >
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 20h9" />
                <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
              </svg>
            </button>
          )}
        </div>

        {/* column-reverse keeps the newest message in view */}
        <div className="ask__log" role="log" aria-live="polite">
          <div className={`ask__thread${empty ? ' ask__thread--empty' : ''}`}>
            {empty && (
              <>
                <div className="ask__hero">
                  <span aria-hidden="true" className="vg-orb vg-orb-lg vg-orb-live" style={{ width: 46, height: 46 }} />
                  <div className="ask__hello vg-grad">{t('v2.home.askHeroT', { name: firstName })}</div>
                  <div className="ask__heroq">{t('v2.home.askHeroQ')}</div>
                  <div className="ask__heros">{t('v2.home.askHeroS')}</div>
                </div>

                <div className="ask__brief">
                  <div className="ask__briefhead">
                    <span>{t(briefKey(briefAt.getHours()))}</span>
                    <span>
                      {formatTime({
                        utc: briefAt.toISOString(),
                        tzOffsetMinutes: site?.tzOffsetMinutes ?? -briefAt.getTimezoneOffset(),
                      }, language)}
                    </span>
                  </div>
                  {!briefReady ? (
                    <div className="ask__briefrow ask__briefrow--static">{briefLine}</div>
                  ) : shownBrief.length === 0 ? (
                    <div className="ask__briefrow ask__briefrow--static">
                      <span className="ask__dot" style={{ background: 'var(--ac)' }} />
                      {t('v2.home.askBriefCalm')}
                    </div>
                  ) : shownBrief.map((item) => {
                    const q = BRIEF_QUESTION[item.to];
                    const dot = item.tone === 'bad' ? 'var(--rd)'
                      : item.tone === 'warn' ? 'var(--am)' : 'var(--ac)';
                    return (
                      <button
                        type="button"
                        key={item.id}
                        className="ask__briefrow vg-brief"
                        disabled={chat.busy || (Boolean(q) && spent)}
                        onClick={() => (q ? ask(t(q)) : navigate(item.link, { state: { autoRun: true } }))}
                      >
                        <span className="ask__dot" style={{ background: dot }} />
                        <span className="ask__brieftext">
                          {item.said ? `${item.title}: ${item.said}` : item.title}
                          {item.time ? ` · ${item.time}` : ''}
                        </span>
                        <Chevron />
                      </button>
                    );
                  })}
                </div>

                <div className="ask__starters">
                  {starters.map((q) => (
                    <button
                      type="button"
                      key={q}
                      className="ask__starter"
                      disabled={chat.busy || spent}
                      onClick={() => ask(t(q))}
                    >
                      <span>{t(q)}</span>
                      <Chevron />
                    </button>
                  ))}
                </div>
              </>
            )}

            {chat.messages.map((m) => (
              <Message
                key={m.id}
                message={m}
                t={t}
                language={language}
                allowance={allowance}
                onOpen={(to) => navigate(to, { state: { autoRun: true } })}
              />
            ))}

            {chat.busy && (
              <div className="ask__typing" aria-label={t('v2.home.askThinking')}>
                <span aria-hidden="true" className="vg-orb vg-orb-busy vg-orb-live" style={{ width: 22, height: 22 }} />
                <span className="vg-shimmer">{t('v2.home.askThinking')}…</span>
              </div>
            )}
          </div>
        </div>

        <div className="ask__foot">
          {limited && (
            <div className="ask__meter" title={footNote}>
              <span>{t('v2.home.askAllowance')}</span>
              <span
                className="ask__bar"
                role="meter"
                aria-valuemin={0}
                aria-valuemax={allowance}
                aria-valuenow={left}
                aria-label={t('v2.home.askLeft', { n: fmt(left), m: fmt(allowance) })}
              >
                <i
                  style={{
                    width: `${Math.round((left / allowance) * 100)}%`,
                    background: left / allowance < LOW_SHARE ? 'var(--am)' : 'var(--ac)',
                  }}
                />
              </span>
              <span className="ask__left">{t('v2.home.askLeft', { n: fmt(left), m: fmt(allowance) })}</span>
            </div>
          )}
          {limited && usage.countedInMemory && (
            <div className="ask__memory" role="status">{t('v2.home.askMemory')}</div>
          )}

          {spent ? (
            <div className="ask__out">
              <span>
                <b>{t('v2.home.askOutT', { m: fmt(allowance) })}</b>
                <small>{t('v2.home.askOutS')}</small>
              </span>
              <button type="button" onClick={upsell}>{t('v2.home.askUpgrade')}</button>
            </div>
          ) : (
            <div className="ask__box vg-ask-box">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={onKey}
                placeholder={t('v2.home.askPh')}
                aria-label={t('v2.home.askTitle')}
              />
              <button
                type="button"
                className={`ask__send${question.trim() ? ' ask__send--on' : ''}`}
                title={t('v2.home.askSend')}
                aria-label={t('v2.home.askSend')}
                disabled={chat.busy}
                onClick={() => ask(question)}
              >
                <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
                </svg>
              </button>
            </div>
          )}
          <div className="ask__note">{footNote}</div>
        </div>
      </div>
    </aside>
  );

  return slot ? createPortal(panel, slot) : panel;
}

function Chevron() {
  return (
    <svg className="vg-chev" aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 6l6 6-6 6" />
    </svg>
  );
}

function Message({ message, t, language, allowance, onOpen }: {
  message: ChatMessage;
  t: Translate;
  language: Language;
  allowance: number;
  onOpen: (to: string) => void;
}) {
  if (message.who === 'me') {
    return <div className="ask__me vg-msg">{message.text}</div>;
  }

  let w: Worded;
  if (message.kind === 'answer') {
    w = wordAnswer(message.answer, t, language);
  } else if (message.kind === 'upsell') {
    w = {
      text: t('v2.home.askUpsell'),
      stats: [],
      rows: [
        { k: t('v2.home.askUpNow'), v: t('v2.home.askUpNowV', { m: formatCount(allowance, language) }) },
        { k: t('v2.home.askUpWith'), v: t('v2.home.askUpWithV') },
      ],
      more: 0, plate: null, note: null, open: null,
    };
  } else {
    w = {
      text: t('ask.engineUnreachable'), stats: [], rows: [], more: 0,
      plate: null, note: null, open: null,
    };
  }

  const page = w.open ? pageName(w.open, t) : null;

  return (
    <div className="ask__bot vg-msg">
      <span aria-hidden="true" className="vg-orb" style={{ width: 22, height: 22 }} />
      <div className="ask__body">
        <div>{w.text}</div>
        {w.plate && <div><Plate display={w.plate} compact latin /></div>}
        {w.stats.length > 0 && (
          <div className="ask__stats" style={{ gridTemplateColumns: `repeat(${w.stats.length}, minmax(0, 1fr))` }}>
            {w.stats.map((s) => (
              <div className="vg-stat" key={`${s.l}${s.n}`}>
                <b style={{ color: s.tone }}>{s.n}</b>
                <span>{s.l}</span>
              </div>
            ))}
          </div>
        )}
        {w.rows.length > 0 && (
          <div className="ask__rows">
            {w.rows.map((r, i) => (
              // Two rows can share a label (one camera seen twice); the index
              // keeps them apart.
              // eslint-disable-next-line react/no-array-index-key
              <div className="vg-row" key={`${r.k}${i}`}>
                <span>{r.k}</span>
                <span>{r.v}</span>
              </div>
            ))}
          </div>
        )}
        {w.more > 0 && (
          <div className="ask__more">{t('v2.home.askMore', { n: formatCount(w.more, language) })}</div>
        )}
        {w.note && <div className="ask__more">{w.note}</div>}
        {w.open && (
          <button type="button" className="ask__openbtn" onClick={() => onOpen(w.open!)}>
            {page ? t('v2.home.askOpenIn', { screen: page }) : t('v2.home.askOpen')}
          </button>
        )}
      </div>
    </div>
  );
}
