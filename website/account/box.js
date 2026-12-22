// Google / GitHub for a VG box's own sign-in page (spec 047). The box's page opens this one with
// the id of a sign-in it started; this goes to Google or GitHub, comes back, and returns to the box.
//
// The address to return to is NEVER taken from this page's own address: the database gives it
// (`signin_back`), as the box itself said it, and only to a person assigned to that box.
// `from` is used for one thing: a plain "Back" link that carries nothing.
// Its own sign-in, kept in this tab only: the one this browser has on the website is not touched.
(() => {
  'use strict';
  const C = window.VG_ACCOUNT, W = window.VG_WORDS;
  const q = new URLSearchParams(location.search);
  const lang = q.get('lang') === 'ar' ? 'ar' : 'en';
  const t = key => W[lang][key] || W.en[key] || key;
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
  document.title = t('signIn') + ' — VisionGuard';

  const KEEP = 'vg-box-from';
  const id = q.get('r') || '', provider = q.get('provider'), code = q.get('code');
  const failed = q.has('error') || new URLSearchParams(location.hash.slice(1)).has('error');

  // Only a box's kind of address: this machine, a home network, a name on it, or our own site.
  // The same list is in the database (005_box_signin.sql) and in the box (box_signin.py).
  function boxAddress(text) {
    try {
      const u = new URL(text || '');
      const h = u.hostname;
      const near = h === 'localhost' || h.endsWith('.local') || (!h.includes('.') && !h.includes(':'))
        || /^(127|10)(\.\d+){3}$/.test(h) || /^192\.168(\.\d+){2}$/.test(h) || /^172\.(1[6-9]|2\d|3[01])(\.\d+){2}$/.test(h)
        || /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d+){2}$/.test(h);
      if ((u.protocol === 'http:' || u.protocol === 'https:') && (near || u.origin === C.appOrigin) && !u.username) return u.origin + u.pathname;
    } catch (e) { /* no address: no link */ }
    return '';
  }
  function show(title, text, go) {
    document.getElementById('vga-h1').textContent = title;
    document.getElementById('vga-lead').textContent = text;
    const box = document.getElementById('vga-actions');
    box.replaceChildren();
    const back = text && !go && boxAddress(sessionStorage.getItem(KEEP));
    if (go) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'vga-btn1'; b.textContent = t('next'); b.addEventListener('click', go);
      box.append(b);
    }
    if (!back) return;
    const a = document.createElement('a');
    a.className = 'vga-btn1'; a.href = back; a.textContent = t('backToSignIn');
    box.append(a);
  }

  async function run() {
    const client = window.supabase.createClient(C.url, C.key, {
      auth: { flowType: 'pkce', detectSessionInUrl: false, autoRefreshToken: false,
              persistSession: true, storageKey: 'vg-box-signin', storage: window.sessionStorage },
    });
    if (!/^[0-9a-f]{32}$/.test(id)) return show(t('boxFailedTitle'), t('boxBadLink'));

    if (!code && !failed) {                               // from the box: go to Google / GitHub
      if (provider !== 'google' && provider !== 'github') return show(t('boxFailedTitle'), t('boxBadLink'));
      sessionStorage.setItem(KEEP, q.get('from') || '');
      show(t('toProvider'), '');
      const { error } = await client.auth.signInWithOAuth({
        provider, options: { redirectTo: location.origin + location.pathname + '?r=' + id + '&lang=' + lang },
      });
      if (error) throw error;
      return;
    }

    // back from them: the one-time code leaves the address at once
    history.replaceState(null, '', location.pathname + '?r=' + id + '&lang=' + lang);
    if (failed) return show(t('boxFailedTitle'), t('providerFailed'));
    show(t('boxOpening'), '');
    const { data, error } = await client.auth.exchangeCodeForSession(code);
    if (error) throw error;
    const token = data.session.access_token;
    const { vg_site: site, vg_super: developer } = data.session.user.app_metadata || {};
    const answer = await client.rpc('signin_back', { p_id: id });
    // Nothing is left signed in here. Two seconds at most; the token itself still opens the box.
    await Promise.race([client.auth.signOut({ scope: 'local' }), new Promise(ok => setTimeout(ok, 2000))]).catch(() => {});
    if (answer.error) throw answer.error;
    const back = boxAddress(answer.data);
    if (back) {
      const go = () => location.replace(back + '#/open?box=' + id + '&token=' + token);
      // The developer's sign-in opens every site, so the developer sees where it goes first.
      return developer === true ? show(t('boxCheckTitle'), '\u2066' + back + '\u2069', go) : go();
    }
    if (site) return show(t('boxFailedTitle'), t('boxOtherSite'));
    show(t('boxReadyTitle'), t('boxNotAssigned'));
  }
  run().catch(() => show(t('boxFailedTitle'), t('providerFailed')));
})();
