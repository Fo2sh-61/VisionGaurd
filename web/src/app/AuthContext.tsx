/** Who is signed in — according to the engine, not according to this browser.
 *
 *  What this replaces, in full:
 *
 *      localStorage.setItem('vg.role', 'admin')
 *
 *  That was the whole authorisation system. Two accounts were hard-coded in
 *  this file, `signIn(role)` took the role as an argument, and the email and
 *  password on the sign-in form were collected and thrown away. Typing that
 *  one line into a browser console made you an administrator of a system
 *  holding face data for children.
 *
 *  Now the account comes from `/auth/me` and nowhere else. Nothing about it is
 *  stored in this browser, so there is nothing to edit: changing anything here
 *  changes what the console *draws*, and the engine still refuses the request.
 *  The role is a hint for the interface, never a permission.
 *
 *  The session survives a refresh through an HttpOnly cookie the engine sets.
 *  A script cannot read it, which is the point — the token this file holds is
 *  in memory only and is expected to be lost on reload.
 */

import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState,
  type ReactNode,
} from 'react';
import {
  createFirstAdmin as apiCreateFirstAdmin, getMe, getSetup, signIn as apiSignIn, signInWithWebsite, signOut as apiSignOut,
} from '@/services/api';
import { clearChat } from '@/app/askChat';
import { ApiError, setUnauthorisedHandler } from '@/services/http';
import type { Language } from '@/i18n';
import type { OpenCredential } from '@/services/format';
import type { Instant } from '@/services/wire';
import type { Role } from '@/types';

export interface Account {
  id: string;
  name: string;
  role: Role;
  initials: string;
  email: string;
  /** Which language this person reads the console in. Held by the engine,
   *  because the gate station is shared and a browser-wide setting would
   *  hand the next guard the previous guard's language. */
  language: Language;
  /** DEV-SIGNIN: temporary. The built-in account `VG_DEV_SIGNIN` signs in -
   *  no password, this computer only. Every page says so while it is true. */
  devSignIn: boolean;
  /** Pages the developer console turned off for this role on this site
   *  (spec 032): cameras, zones, stations, plates, health. The server refuses
   *  their data; this only keeps them out of the navigation. */
  hiddenPages?: string[];
  /** When this person last changed their own password, with the site's
   *  offset; null or absent when never. */
  passwordChangedAt?: Instant | null;
}

interface AuthValue {
  account: Account | null;
  /** True until we have asked the engine whether a session exists. Rendering
   *  the sign-in form during this moment would flash it at somebody who is
   *  already signed in, on every refresh. */
  checking: boolean;
  /** Why the engine could not tell us yet - null when it answered or we have
   *  not yet failed. While set, `checking` stays true: an engine that is still
   *  starting is not the same as "nobody is signed in". We retry on our own. */
  unreachable: string | null;
  /** Ask again now instead of waiting for the next automatic try. */
  retryNow: () => void;
  signIn: (email: string, password: string, remember?: boolean) => Promise<void>;
  /** True while the box has no account at all: the one-time "Create the
   *  administrator" page is shown instead of sign-in (first start). */
  needsAdmin: boolean;
  /** Why accounts are not running, when the engine said so; else null. */
  setupReason: string | null;
  /** This box is linked to the website, so Google / GitHub can work (spec 047). */
  websiteSignIn: boolean;
  /** Create the first administrator and sign in as them. Throws the engine's
   *  own words when it refuses (weak password, already set up). */
  createFirstAdmin: (name: string, email: string, password: string, remember?: boolean) => Promise<void>;
  /** Opened from the website: sign in with its access token (spec 035) or
   *  one-time ticket (spec 033).
   *  Resolves with the site's own words when it refuses, null once signed in.
   *  The role is whatever the site's account has, never what the page says. */
  signInWithWebsite: (credential: OpenCredential) => Promise<string | null>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [checking, setChecking] = useState(true);
  const [needsAdmin, setNeedsAdmin] = useState(false);
  const [setupReason, setSetupReason] = useState<string | null>(null);
  const [websiteSignIn, setWebsiteSignIn] = useState(false);

  // Ask the engine who we are. On a fresh load this is what turns the cookie
  // back into a session. Only a 401 means nobody is signed in. Anything else -
  // the engine still starting, a 500, a time-out - means we do not know yet:
  // keep waiting, say why, and ask again every three seconds. `attemptId`
  // makes a late answer to an old request harmless, so tries never stack.
  const [unreachable, setUnreachable] = useState<string | null>(null);
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const attemptId = useRef(0);

  const attempt = useCallback(() => {
    if (retryTimer.current) clearTimeout(retryTimer.current);
    retryTimer.current = null;
    const mine = ++attemptId.current;
    // First start: with no account at all there is nobody to ask about, and
    // the one-time setup page is the answer. Asked before /auth/me.
    getSetup()
      .then((setup) => {
        if (mine !== attemptId.current) return null;
        setNeedsAdmin(setup.needsAdmin);
        setSetupReason(setup.reason ?? null);
        setWebsiteSignIn(setup.websiteSignIn ?? false);
        if (setup.needsAdmin) {
          setAccount(null);
          setUnreachable(null);
          setChecking(false);
          return null;
        }
        return getMe();
      })
      .then((me) => {
        if (me === null || mine !== attemptId.current) return;
        setAccount(me);
        setUnreachable(null);
        setChecking(false);
      })
      .catch((err: unknown) => {
        if (mine !== attemptId.current) return;
        if (err instanceof ApiError && err.status === 401) {
          setAccount(null);
          setUnreachable(null);
          setChecking(false);
          return;
        }
        setUnreachable(err instanceof Error && err.message ? err.message : 'unknown error');
        retryTimer.current = setTimeout(attempt, 3000);
      });
  }, []);

  useEffect(() => {
    attempt();
    return () => {
      attemptId.current++;
      if (retryTimer.current) clearTimeout(retryTimer.current);
      retryTimer.current = null;
    };
  }, [attempt]);

  // One place decides what a 401 means. Without this a session that expires
  // mid-shift leaves every page showing "could not load" and no way to guess
  // that signing in again is the fix.
  useEffect(() => {
    setUnauthorisedHandler(() => setAccount(null));
    return () => setUnauthorisedHandler(null);
  }, []);

  // Nobody signed in - signed out, or the session ended: the Ask conversation
  // goes with them, so the next person on this screen starts a clean one.
  useEffect(() => {
    if (!account) clearChat();
  }, [account]);

  const signIn = useCallback(async (email: string, password: string, remember = false) => {
    // Throws on bad credentials; the form shows the engine's message rather
    // than inventing one, so "email or password is wrong" stays a single
    // answer and cannot become a way to test whether an account exists.
    const me = await apiSignIn(email, password, remember);
    setAccount(me);
  }, []);

  const createFirstAdmin = useCallback(async (
    name: string, email: string, password: string, remember = false,
  ) => {
    try {
      const me = await apiCreateFirstAdmin(name, email, password, remember);
      attemptId.current++;
      setNeedsAdmin(false);
      setAccount(me);
    } catch (caught) {
      // 409: somebody else finished setup first. Ask again, so this page
      // gives way to sign-in instead of staying up.
      if (caught instanceof ApiError && caught.status === 409) attempt();
      throw caught;
    }
  }, [attempt]);

  const openWithWebsite = useCallback(async (credential: OpenCredential) => {
    const outcome = await signInWithWebsite(credential);
    if ('refused' in outcome) return outcome.refused;
    // The first /auth/me may still be failing or retrying (this app was not
    // paired when it started). Its late answer must not undo this sign-in.
    attemptId.current++;
    if (retryTimer.current) clearTimeout(retryTimer.current);
    retryTimer.current = null;
    setAccount(outcome.account);
    setUnreachable(null);
    setChecking(false);
    return null;
  }, []);

  const signOut = useCallback(async () => {
    // Clear locally first: if the network call fails, the operator has still
    // left the console, which is what they asked for. The server-side row is
    // what actually ends the session, and it is attempted regardless.
    setAccount(null);
    try {
      await apiSignOut();
    } catch {
      /* already gone, or unreachable — either way this browser is signed out */
    }
  }, []);

  const value = useMemo(
    () => ({
      account, checking, unreachable, retryNow: attempt, signIn,
      needsAdmin, setupReason, websiteSignIn, createFirstAdmin,
      signInWithWebsite: openWithWebsite, signOut,
    }),
    [account, checking, unreachable, attempt, signIn, needsAdmin, setupReason,
      websiteSignIn, createFirstAdmin, openWithWebsite, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}

/** Inside the signed-in shell the account always exists — this saves the null checks. */
export function useAccount(): Account {
  const { account } = useAuth();
  if (!account) throw new Error('useAccount used outside a signed-in route');
  return account;
}
