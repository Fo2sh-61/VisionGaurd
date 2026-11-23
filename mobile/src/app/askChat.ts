/** The Ask conversation on Home, kept while the console is open.
 *
 *  Module state rather than component state, because the design keeps the
 *  conversation when somebody leaves Home and comes back. A reload starts a
 *  new chat; the chat before it is saved on the box under the signed-in
 *  account after every answer (spec 031 part 3, Mohamed 22 Nov 2026) and can
 *  be opened again from the past-chats sidebar. Only that account's last 10
 *  are kept.
 *
 *  Only what the engine answered is kept, unworded. The sentences are built at
 *  render, so switching language rewords the whole conversation at once.
 *
 *  **Replies are read in context by the engine** (Mohamed, 18 Nov 2026): every
 *  question goes with the last 10 exchanges the engine answered (what was
 *  asked, and Ask's own closing question, never a result), so "yes" or "cars"
 *  is understood against the conversation. What is typed is sent as typed.
 *  The history is built here, from the open chat; nothing is stored anywhere. */

import { useSyncExternalStore } from 'react';
import {
  ask as askEngine, deleteAskChat, getAskChat, getAskChats, getAskUsage, saveAskChat,
} from '@/services/api';
import { ApiError } from '@/services/http';
import type * as W from '@/services/wire';

export type ChatMessage =
  /** `asked` is what went to the engine when it differs from what the
   *  bubble shows — a brief row asking in other words. */
  | { id: number; who: 'me'; text: string; asked?: string }
  /** The engine's answer, as it came. */
  | { id: number; who: 'bot'; kind: 'answer'; answer: W.AskAnswer }
  /** What Premium changes. Static wording, no engine call. */
  | { id: number; who: 'bot'; kind: 'upsell' }
  /** The request itself failed: the console cannot reach the engine. */
  | { id: number; who: 'bot'; kind: 'unreachable' }
  /** The engine was reached but no answer came inside the client's time limit. */
  | { id: number; who: 'bot'; kind: 'slow' }
  /** The engine answered with an error status. `detail` is its own message,
   *  if it gave one; nothing is made up. */
  | { id: number; who: 'bot'; kind: 'refused'; status: number; detail?: string };

interface ChatState {
  messages: ChatMessage[];
  busy: boolean;
  /** The plan and today's use: from `/ask/usage`, then from each answer. */
  usage: W.AskUsage | null;
  /** `/ask/usage` could not be read, so the plan is not known. */
  usageFailed: boolean;
  /** This chat's id on the box (spec 031 part 3): it is saved under it after
   *  every answer, so it can be opened again from the past-chats sidebar. */
  chatId: string;
  /** Your past chats, newest first; null until read. */
  chats: W.AskChatSummary[] | null;
  /** The list could not be read or a save failed: the sidebar says so. */
  chatsFailed: boolean;
}

function newChatId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

let state: ChatState = {
  messages: [], busy: false, usage: null, usageFailed: false,
  chatId: newChatId(), chats: null, chatsFailed: false,
};
let nextId = 1;
/** Bumped by `clearChat`: an answer that lands after it belongs to nobody on
 *  this screen any more, so it is dropped. */
let generation = 0;
const listeners = new Set<() => void>();

function set(patch: Partial<ChatState>) {
  state = { ...state, ...patch };
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function useAskChat(): ChatState {
  return useSyncExternalStore(subscribe, () => state);
}

/** Read the plan and today's use. Called when the panel opens. */
export async function refreshUsage(): Promise<void> {
  try {
    set({ usage: await getAskUsage(), usageFailed: false });
  } catch {
    set({ usageFailed: true });
  }
}

/** The earlier exchanges the engine answered, oldest first, as the engine's
 *  `history`: what was asked, and Ask's own closing question. Never a result,
 *  a figure or a row. An exchange whose request failed is left out: the
 *  engine never saw it. Strings are clipped to the engine's limits. */
const HISTORY_EXCHANGES = 10;
const ASKED_MAX = 500;
const SAID_MAX = 400;

export function historyOf(messages: ChatMessage[]): W.AskHistoryItem[] {
  const out: W.AskHistoryItem[] = [];
  for (let i = 0; i + 1 < messages.length; i++) {
    const me = messages[i];
    const bot = messages[i + 1];
    if (me.who !== 'me' || bot.who !== 'bot' || bot.kind !== 'answer') continue;
    out.push({
      asked: (me.asked ?? me.text).slice(0, ASKED_MAX),
      // The model's reply when it wrote one (spec 031), else its closing
      // question: what Ask last said, so "yes" and "and yesterday?" are read
      // against it.
      said: (bot.answer.reply ?? bot.answer.say)?.slice(0, SAID_MAX) ?? null,
    });
  }
  return out.slice(-HISTORY_EXCHANGES);
}

/** The "Yes" chip under the newest answer: it asks what the guard sees on the
 *  chip, as a normal question, so it reads exactly as if typed. */
export function acceptClosing(label: string): void {
  void send(label);
}

/** What a failed request means. Only a real network failure is "unreachable":
 *  http.ts reports a time-out as status 0 too, but its message ends "timed
 *  out", and an error status means the engine was reached. */
function failure(error: unknown):
  | { kind: 'unreachable' } | { kind: 'slow' }
  | { kind: 'refused'; status: number; detail?: string } {
  if (error instanceof ApiError) {
    if (error.status === 0) {
      return error.message.endsWith('timed out') ? { kind: 'slow' } : { kind: 'unreachable' };
    }
    // A validation error's detail is a list, not a sentence: show the status alone.
    const detail = typeof error.detail === 'string' && error.detail ? error.detail : undefined;
    return { kind: 'refused', status: error.status, ...(detail ? { detail } : {}) };
  }
  return { kind: 'unreachable' };
}

/** Ask one question, with the earlier exchanges. `shown` is what the user's
 *  bubble says, when a brief row asks on their behalf in other words. */
export async function send(question: string, shown?: string): Promise<void> {
  const typed = question.trim();
  if (!typed || state.busy) return;
  const text = typed;
  const bubble = shown ?? typed;
  const history = historyOf(state.messages);
  const mine = generation;
  set({
    busy: true,
    messages: [
      ...state.messages,
      { id: nextId++, who: 'me', text: bubble, ...(text !== bubble ? { asked: text } : {}) },
    ],
  });
  try {
    const answer = await askEngine(text, history);
    if (mine !== generation) return;
    set({
      messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'answer', answer }],
      usage: answer.usage ?? state.usage,
    });
    void saveChat();
  } catch (error) {
    if (mine !== generation) return;
    set({ messages: [...state.messages, { id: nextId++, who: 'bot', ...failure(error) }] });
  } finally {
    if (mine === generation) set({ busy: false });
  }
}

/** Say what Premium changes, once in a row. */
export function upsell(): void {
  if (state.busy) return; // a row between a question and its answer would drop that exchange from the history
  const last = state.messages[state.messages.length - 1];
  if (last && last.who === 'bot' && last.kind === 'upsell') return;
  set({ messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'upsell' }] });
}

/** A clean chat with a new id. The one before stays in your past chats. */
export function newChat(): void {
  if (state.busy) return;
  set({ messages: [], chatId: newChatId() });
}

/** Forget everything: the conversation, an answer still on its way, the
 *  plan read for this account and its list of past chats. Called when nobody
 *  is signed in any more, so the next person on a shared screen (a gate
 *  tablet, a guard's phone) never reads the last person's questions (spec 030
 *  review, 16 Nov 2026). The chats stay on the box, under their owner. */
export function clearChat(): void {
  generation += 1;
  set({
    messages: [], busy: false, usage: null, usageFailed: false,
    chatId: newChatId(), chats: null, chatsFailed: false,
  });
}

// -- past chats (spec 031 part 3) -------------------------------------------

/** Read your past chats for the sidebar. */
export async function loadChats(): Promise<void> {
  try {
    set({ chats: await getAskChats(), chatsFailed: false });
  } catch {
    set({ chatsFailed: true });
  }
}

/** Save the open chat on the box, then refresh the list. Called after every
 *  answer. A failed save is said in the sidebar, never silently dropped. */
async function saveChat(): Promise<void> {
  const { chatId, messages } = state;
  if (!messages.some((m) => m.who === 'me')) return;
  const mine = generation;
  try {
    await saveAskChat(chatId, messages);
    if (mine === generation) await loadChats();
  } catch {
    if (mine === generation) set({ chatsFailed: true });
  }
}

/** Open a past chat and carry on from where it stopped. */
export async function openChat(id: string): Promise<void> {
  if (state.busy || id === state.chatId) return;
  const mine = generation;
  try {
    const chat = await getAskChat(id);
    if (mine !== generation) return;
    // Fresh ids, so they never collide with messages already on screen.
    const messages = (chat.messages as ChatMessage[]).map((m) => ({ ...m, id: nextId++ }));
    set({ messages, chatId: chat.id, chatsFailed: false });
  } catch {
    set({ chatsFailed: true });
  }
}

/** Delete one of your past chats. Deleting the open one starts a new chat. */
export async function deleteChat(id: string): Promise<void> {
  try {
    await deleteAskChat(id);
    if (id === state.chatId) newChat();
    await loadChats();
  } catch {
    set({ chatsFailed: true });
  }
}

/** How full Ask's memory of this chat is (P31-FR-024): what the engine said
 *  with its last answer, for the next question. Null before any answer. */
export function memoryOf(messages: ChatMessage[]): W.AskMemory | null {
  const last = [...messages].reverse().find(
    (m): m is Extract<ChatMessage, { kind: 'answer' }> => m.who === 'bot' && m.kind === 'answer');
  return last?.answer.memory ?? null;
}
