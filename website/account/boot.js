// The only account code every page carries (spec 035). It is tiny: the sign-in code
// (about 230 KB with supabase-js) is fetched only when a person already has a session
// on this browser, or when they press "Sign in". Signed-out visitors who never touch it
// download nothing more, and the Cloudflare check loads later still, when the dialog opens.
(() => {
  'use strict';
  const base = document.currentScript.src.replace(/boot\.js[^/]*$/, '');
  let loading = null;
  const load = () => loading || (loading = ['config.js', 'words.js', 'vendor/supabase.js', 'account.js'].reduce(
    (before, file) => before.then(() => new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = base + file;
      s.onload = ok;
      s.onerror = () => no(new Error(file));
      document.head.appendChild(s);
    })), Promise.resolve()).catch(e => { loading = null; throw e; }));

  // Until the full code is there, "Sign in" opens the dialog once it has loaded. If it cannot
  // load at all, the link works as the plain page it is.
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a.vg-signin');
    if (!a || window.VGAccount || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    load().then(() => window.VGAccount.openDialog(), () => { location.href = a.href; });
  });

  let hasSession = false;
  try { hasSession = Object.keys(localStorage).some(k => /^sb-.+-auth-token$/.test(k)); } catch (e) { /* storage blocked */ }
  // Back from Google / GitHub (?code=… or ?error=…): the full code must load now to finish the
  // sign-in. Without this the visitor lands signed out and the code sits unused in the address.
  const q = new URLSearchParams(location.search);
  const back = q.has('code') || q.has('error') || /(^|[#&])error=/.test(location.hash);
  if (hasSession || back) load().then(() => window.VGAccount.init(), () => {});
})();
