import { ApiError, post } from '@/services/http';
import { SITE } from '@/app/siteLinks';

/** Google and GitHub on the box's own sign-in page (spec 047).
 *
 *  They only return people to vision-guard.org, so the page leaves for the
 *  website and comes back to `#/open?box=<id>&token=<access token>`, where the
 *  Open page signs in. The id is kept in this tab: a link somebody else made
 *  has an id this tab never asked for, and is refused. Same file in web/ and
 *  mobile/. */
export type Provider = 'google' | 'github';
export type StartProblem = 'not_linked' | 'address' | 'too_many' | 'offline' | 'refused';

const KEY = 'vg.signin.box';

/** Leaves the page when it works; otherwise says why it could not. */
export async function startWebsiteSignIn(provider: Provider, language: string): Promise<StartProblem> {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  const back = `${window.location.origin}${import.meta.env.BASE_URL}`;
  try {
    const answer = await post<{ reason: StartProblem | null }>('/auth/website/start', { id, back });
    if (answer.reason) return answer.reason;
    sessionStorage.setItem(KEY, id);
  } catch (error) {
    return error instanceof ApiError && error.offline ? 'offline' : 'refused';
  }
  const ask = new URLSearchParams({ r: id, provider, lang: language, from: back });
  window.location.assign(`${SITE}/account/box.html?${ask.toString()}`);
  // The browser is leaving; the buttons stay busy until it has.
  return new Promise(() => {});
}

/** True once, for the sign-in this tab itself started. */
export function claimWebsiteSignIn(id: string): boolean {
  try {
    const mine = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY);
    return !!mine && mine === id;
  } catch {
    return false;
  }
}
