/** Ask's memory ring and past-chats sidebar (spec 031 part 3).
 *
 *  Mohamed, 22 Nov 2026: a percentage of how much of the chat Ask can still
 *  hold, so the person can start a new chat before the start is forgotten;
 *  and past chats in an openable sidebar inside the chat, as in other chat
 *  apps, kept on the box per account (last 10).
 *
 *  Shared byte-for-byte with mobile/ - the class prefix (`ask` / `pask`) is
 *  the only difference, and it is a prop. */

import { useEffect } from 'react';
import type { Translate } from '@/app/LanguageContext';
import {
  deleteChat, loadChats, memoryOf, newChat, openChat, useAskChat, type ChatMessage,
} from '@/app/askChat';
import type { Language } from '@/i18n';
import { formatCount, formatShortDate } from '@/services/format';

/** The button that opens and closes the sidebar. */
export function ChatsButton({ open, onToggle, t, cls }: {
  open: boolean; onToggle: () => void; t: Translate; cls: string;
}) {
  const label = t(open ? 'v2.home.askChatsClose' : 'v2.home.askChatsOpen');
  return (
    <button type="button" className={`${cls}__chatsbtn`} aria-expanded={open}
      title={label} aria-label={label} onClick={onToggle}>
      <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 6h16M4 12h10M4 18h16" />
      </svg>
    </button>
  );
}

/** Past chats, newest first, with New chat at the top. Inside the chat:
 *  slides in from the start edge (right in Arabic), closed by its button,
 *  by Escape, or - on the phone - by a tap outside it. */
export function ChatsSidebar({ open, onClose, t, lang, cls }: {
  open: boolean; onClose: () => void; t: Translate; lang: Language; cls: string;
}) {
  const chat = useAskChat();

  useEffect(() => { if (open) void loadChats(); }, [open]);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;
  const chats = chat.chats ?? [];
  return (
    <>
      <div className={`${cls}__chatsback`} onClick={onClose} aria-hidden="true" />
      <nav className={`${cls}__chats`} aria-label={t('v2.home.askChats')}>
        <div className={`${cls}__chatshead`}>
          <span>{t('v2.home.askChats')}</span>
        </div>
        <button type="button" className={`${cls}__chatnew`} disabled={chat.busy}
          onClick={() => { newChat(); onClose(); }}>
          + {t('v2.home.askNewChat')}
        </button>
        {chat.chatsFailed && <div className={`${cls}__chatsnote`}>{t('v2.home.askChatsFailed')}</div>}
        {chat.chats !== null && chats.length === 0 && !chat.chatsFailed && (
          <div className={`${cls}__chatsnote`}>{t('v2.home.askChatsEmpty')}</div>
        )}
        <ul className={`${cls}__chatlist`}>
          {chats.map((c) => (
            <li key={c.id} className={c.id === chat.chatId ? `${cls}__chat ${cls}__chat--on` : `${cls}__chat`}>
              <button type="button" className={`${cls}__chatopen`} disabled={chat.busy}
                aria-current={c.id === chat.chatId ? 'true' : undefined}
                onClick={() => { void openChat(c.id); onClose(); }}>
                <span className={`${cls}__chattitle`}>{c.title || t('v2.home.askUntitled')}</span>
                <span className={`${cls}__chatday`}>{formatShortDate(c.updatedAt.slice(0, 10), lang)}</span>
              </button>
              <button type="button" className={`${cls}__chatdel`}
                title={t('v2.home.askDeleteChat')} aria-label={t('v2.home.askDeleteChat')}
                onClick={() => { if (window.confirm(t('v2.home.askDeleteConfirm'))) void deleteChat(c.id); }}>
                <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                  <path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12" />
                </svg>
              </button>
            </li>
          ))}
        </ul>
        <div className={`${cls}__chatsfoot`}>{t('v2.home.askChatsKeep')}</div>
      </nav>
    </>
  );
}

function levelOf(messages: ChatMessage[]) {
  const memory = memoryOf(messages);
  if (!memory) return null;
  const p = Math.max(0, Math.min(100, memory.percent));
  return { p, forgetting: memory.forgetting,
    level: memory.forgetting ? 'full' : p >= 80 ? 'high' : 'ok' } as const;
}

/** How full Ask's memory of this chat is, inside the input box. Amber from
 *  80%, red once the start is being forgotten. Nothing before the first
 *  answer: there is nothing to remember yet. */
export function MemoryRing({ messages, t, lang, cls }: {
  messages: ChatMessage[]; t: Translate; lang: Language; cls: string;
}) {
  const m = levelOf(messages);
  if (!m) return null;
  const r = 8;
  const c = 2 * Math.PI * r;
  const label = t('v2.home.askMemPct', { p: formatCount(m.p, lang) });
  return (
    <span className={`${cls}__mem ${cls}__mem--${m.level}`} title={label} role="img" aria-label={label}>
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
        <circle cx="11" cy="11" r={r} className={`${cls}__memtrack`} />
        <circle cx="11" cy="11" r={r} className={`${cls}__memfill`}
          strokeDasharray={`${(c * m.p) / 100} ${c}`} transform="rotate(-90 11 11)" />
      </svg>
      <span className={`${cls}__mempct`}>{formatCount(m.p, lang)}%</span>
    </span>
  );
}

/** Above the input, from 80%: the warning in words, and New chat. */
export function MemoryNote({ messages, t, cls }: {
  messages: ChatMessage[]; t: Translate; cls: string;
}) {
  const m = levelOf(messages);
  if (!m || m.level === 'ok') return null;
  return (
    <div className={`${cls}__memnote ${cls}__memnote--${m.level}`} role="status">
      <span>{t(m.forgetting ? 'v2.home.askMemoryForget' : 'v2.home.askMemoryFull')}</span>
      <button type="button" onClick={() => newChat()}>{t('v2.home.askNewChat')}</button>
    </div>
  );
}
