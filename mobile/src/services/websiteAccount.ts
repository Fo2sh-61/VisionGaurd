/** The website's own account code, borrowed by the installed app (spec 036).
 *
 *  The app is served from the website (www.vision-guard.org/app/), so the
 *  website's sign-in - its dialog, bot check, Google and GitHub, and the saved
 *  sign-in - runs here unchanged. Nothing is copied: the same four files the
 *  website's pages load are loaded from `/account/`. On Android the saved
 *  sign-in is the one the person already has on the website; an iPhone's
 *  installed app keeps its own, so there they sign in once.
 *
 *  Only for an app served from the website. On the site's own computer the
 *  app keeps its own sign-in form. */

export interface SiteRow {
  site_id: string;
  name?: string | null;
  state?: 'online' | 'offline' | 'never' | string | null;
  since?: string | null;
  relay_url?: string | null;
  fingerprint?: string | null;
}

interface Claims { owner: boolean; site: string; role: string; allowed: boolean }

export interface WebsiteAccount {
  init(): Promise<void>;
  openDialog(mode?: 'in' | 'up'): Promise<void>;
  freshToken(): Promise<string>;
  claims(): Claims;
  person(): { name: string; email: string } | null;
  state(): { ready: boolean };
  onChange(fn: (changed: boolean) => void): void;
  config: { url: string; key: string };
}

declare global {
  interface Window { VGAccount?: WebsiteAccount }
}

const FILES = ['config.js', 'words.js', 'vendor/supabase.js', 'account.js'];
let loading: Promise<WebsiteAccount> | null = null;

/** True when this app is the one served from the website. */
export const servedFromWebsite = (): boolean => (import.meta.env.BASE_URL ?? '/') !== '/';

export function loadWebsiteAccount(): Promise<WebsiteAccount> {
  if (window.VGAccount) return Promise.resolve(window.VGAccount);
  if (loading) return loading;
  const base = `${window.location.origin}/account/`;
  loading = FILES.reduce<Promise<void>>((before, file) => before.then(() => new Promise<void>((ok, fail) => {
    const script = document.createElement('script');
    script.src = base + file;
    script.onload = () => ok();
    script.onerror = () => fail(new Error(file));
    document.head.appendChild(script);
  })), Promise.resolve())
    .then(() => {
      if (!window.VGAccount) throw new Error('account.js');
      return window.VGAccount;
    })
    .catch((error: unknown) => {
      loading = null;
      throw error;
    });
  return loading;
}

/** The person's site (or, for the owner, every site), as the website's Console page asks. */
export async function fetchSites(account: WebsiteAccount): Promise<SiteRow[]> {
  const token = await account.freshToken();
  if (!token) throw Object.assign(new Error('no session'), { status: 401 });
  const name = account.claims().owner ? 'owner_sites' : 'my_site';
  const response = await fetch(`${account.config.url}/rest/v1/rpc/${name}`, {
    method: 'POST',
    headers: { apikey: account.config.key, Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: '{}',
  });
  if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status });
  const data: unknown = await response.json();
  return (Array.isArray(data) ? data : data ? [data] : []) as SiteRow[];
}

/** The same `#/open` fragment the website's Console page builds (spec 035
 *  contract), so the app's existing Open page does the pairing and sign-in. */
export function openHash(row: SiteRow, token: string): string {
  const app = `${window.location.origin}${import.meta.env.BASE_URL}`;
  const siteLink = `${app}#site=${encodeURIComponent(row.relay_url ?? '')}&fp=${row.fingerprint ?? ''}`;
  return `#/open?link=${encodeURIComponent(siteLink)}&token=${token}`;
}
