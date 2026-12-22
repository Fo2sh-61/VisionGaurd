// Sign-up and sign-in inside the normal site (spec 035, P35-FR-001/002/013). No framework.
//
// - Never redirects: the dialog opens over the page the person is on and closes on success.
// - Server text only ever goes in through textContent, never innerHTML.
// - The access token is never logged and never put in an address (the Console page builds the
//   one documented fragment itself, on a click).
// - Signed out, the site behaves as before: the header link opens the dialog, nothing else changes.
(() => {
  'use strict';
  if (window.VGAccount) return;

  const C = window.VG_ACCOUNT;
  const W = window.VG_WORDS;
  const BASE = (document.currentScript && document.currentScript.src || '').replace(/[^/]*$/, '');
  const ownPage = !!document.documentElement.dataset.vgAccountPage;
  // The sign-up form inside the VG app (embed.html): makes an account, keeps no sign-in, and does
  // not touch the one this browser may already have.
  const embedded = document.documentElement.dataset.vgAccountPage === 'embed';
  const query = new URLSearchParams(location.search);
  const lang = ownPage ? (query.get('lang') === 'ar' ? 'ar' : 'en') : (document.documentElement.lang === 'ar' ? 'ar' : 'en');
  if (ownPage) {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
  }
  const t = (key, vars) => {
    let s = (W[lang] && W[lang][key]) || W.en[key] || key;
    for (const k in vars || {}) s = s.split('{' + k + '}').join(vars[k]);
    return s;
  };

  // ---- small DOM helper: text only, never HTML
  const el = (tag, props, text) => {
    const n = document.createElement(tag);
    for (const k in props || {}) {
      if (k === 'class') n.className = props[k];
      else if (k === 'dataset') Object.assign(n.dataset, props[k]);
      else n.setAttribute(k, props[k]);
    }
    if (text != null) n.textContent = text;
    return n;
  };

  // ---- session state
  const state = { session: null, ready: false };
  const listeners = new Set();
  let client = null;
  let started = null;

  function decode(token) {
    try {
      const b = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
      const bytes = Uint8Array.from(atob(b + '='.repeat((4 - b.length % 4) % 4)), c => c.charCodeAt(0));
      return JSON.parse(new TextDecoder().decode(bytes));
    } catch (e) { return {}; }
  }
  // what the signed token says; the page only shows it, the box re-checks it itself
  function claims() {
    const s = state.session;
    const app = (s && decode(s.access_token).app_metadata) || {};
    const owner = app.vg_super === true;
    const site = typeof app.vg_site === 'string' && app.vg_site ? app.vg_site : '';
    return { owner, site, role: app.vg_role || '', allowed: owner || !!site };
  }
  function person() {
    const u = state.session && state.session.user;
    if (!u) return null;
    const meta = u.user_metadata || {};
    const email = u.email || '';
    // Google gives name / full_name, GitHub name (may be empty) / user_name
    const pick = ['name', 'full_name', 'user_name'].map(k => meta[k]).find(v => typeof v === 'string' && v.trim());
    const name = (pick && pick.trim()) || email.split('@')[0] || '?';
    return { name, email, initial: (Array.from(name)[0] || '?').toUpperCase() };
  }
  function setSession(s) {
    const before = JSON.stringify([state.session && state.session.user && state.session.user.id, claims()]);
    state.session = s || null;
    state.ready = true;
    const after = JSON.stringify([state.session && state.session.user && state.session.user.id, claims()]);
    renderAll();
    listeners.forEach(fn => { try { fn(before !== after); } catch (e) { /* a listener must not break the others */ } });
  }

  function init() {
    if (started) return started;
    // pkce: a Google / GitHub sign-in comes back as ?code=… (a one-time code, useless without the
    // verifier kept in this browser), never as a token in the address
    client = window.supabase.createClient(C.url, C.key, {
      auth: { persistSession: !embedded, autoRefreshToken: !embedded, detectSessionInUrl: !embedded, flowType: 'pkce' },
    });
    started = (async () => {
      try {
        const { data } = await client.auth.getSession();
        setSession(data && data.session);
      } catch (e) { setSession(null); }
      returnFromProvider();
      // the callback must not wait on the client (it would deadlock), so it only records
      client.auth.onAuthStateChange((event, session) => { setSession(session); });
      refresh();
      setInterval(refresh, 5 * 60 * 1000);
      document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - lastRefresh > 60000) refresh(); });
    })();
    return started;
  }

  // Back from Google / GitHub: take the code and any error out of the address at once, so it is
  // never bookmarked or shared, and say plainly if the provider refused.
  let providerError = '';
  function returnFromProvider() {
    const q = new URLSearchParams(location.search);
    const h = new URLSearchParams(location.hash.slice(1));
    const failed = q.get('error') || h.get('error');
    if (!q.has('code') && !failed) return;
    ['code', 'error', 'error_code', 'error_description', 'state'].forEach(k => q.delete(k));
    const rest = q.toString();
    history.replaceState(history.state, '', location.pathname + (rest ? '?' + rest : ''));
    if (failed && !state.session) {
      providerError = t('providerFailed');
      openDialog('in');
    }
  }

  // A new assignment shows without signing out: the token is renewed on load, after sign-in and
  // every 5 minutes, and the new claims are what the page reads.
  let lastRefresh = 0;
  async function refresh() {
    if (!state.session) return;
    lastRefresh = Date.now();
    try { await client.auth.refreshSession(); } catch (e) { /* offline: keep what we have */ }
  }
  // a token that is good for at least another minute, for the Console page
  async function freshToken() {
    await init();
    const { data } = await client.auth.getSession();
    const s = data && data.session;
    return s ? s.access_token : '';
  }

  // ---- header: initial in a circle + name + small menu (replaces the quiet link, never the page)
  const consoleUrl = () => BASE + 'console.html' + (lang === 'ar' ? '?lang=ar' : '');
  const accountUrl = () => BASE + (lang === 'ar' ? '?lang=ar' : '');
  const siteHome = () => BASE + '../' + (lang === 'ar' ? 'ar/' : '');

  function widgetFor(link) {
    const p = person();
    const c = claims();
    const inline = !!link.closest('.vg-ph');
    const wrap = el('span', { class: 'vga-w' + (inline ? ' vga-w--inline' : ''), dataset: { vgaWidget: '1' } });
    const items = [];
    const who = el('div', { class: 'vga-who' });
    who.append(el('strong', null, p.name), el('span', null, p.email));
    items.push(who);
    if (c.allowed) items.push(el('a', { href: consoleUrl(), class: 'vga-item' }, t('console')));
    const out = el('button', { type: 'button', class: 'vga-item' }, t('signOut'));
    out.addEventListener('click', signOut);
    items.push(out);

    if (inline) {
      const head = el('div', { class: 'vga-head' });
      head.append(el('span', { class: 'vga-dot', 'aria-hidden': 'true' }, p.initial), el('span', { class: 'vga-name' }, p.name));
      wrap.append(head, ...items);
      return wrap;
    }
    const btn = el('button', { type: 'button', class: 'vga-btn', 'aria-haspopup': 'true', 'aria-expanded': 'false', 'aria-label': t('account') });
    btn.append(el('span', { class: 'vga-dot', 'aria-hidden': 'true' }, p.initial), el('span', { class: 'vga-name' }, p.name));
    const menu = el('div', { class: 'vga-menu', hidden: '' });
    menu.append(...items);
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const open = menu.hidden;
      closeMenus();
      menu.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
    });
    wrap.append(btn, menu);
    return wrap;
  }
  function closeMenus() {
    document.querySelectorAll('.vga-menu').forEach(m => {
      m.hidden = true;
      const b = m.previousSibling;
      if (b && b.setAttribute) b.setAttribute('aria-expanded', 'false');
    });
  }
  document.addEventListener('click', e => { if (!e.target.closest('.vga-w')) closeMenus(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeMenus(); });

  function renderHeader() {
    document.querySelectorAll('[data-vga-widget]').forEach(n => n.remove());
    const links = document.querySelectorAll('a.vg-signin');
    links.forEach(a => { a.hidden = !!state.session; });
    if (!state.session) return;
    links.forEach(a => a.after(widgetFor(a)));
  }

  // a small line near the download buttons; the section stays visible to everyone
  function renderWelcome() {
    document.querySelectorAll('.vga-welcome').forEach(n => n.remove());
    const p = person();
    if (!p) return;
    document.querySelectorAll('#apps p, #m-apps p').forEach(para => {
      if (para.previousElementSibling && para.previousElementSibling.tagName === 'H2') {
        para.after(el('p', { class: 'vga-welcome' }, t('welcome', { name: p.name })));
      }
    });
  }

  function renderAll() { renderHeader(); renderWelcome(); }

  // ---- sign-out
  async function signOut() {
    closeMenus();
    try { await client.auth.signOut(); } catch (e) { /* fall through: forget the session here at least */ }
    setSession(null);
  }

  // ---- the bot check (Cloudflare Turnstile). It is invisible: it starts by itself as soon as the
  // dialog opens and shows itself only when Cloudflare really needs a click. A check passes once,
  // so a fresh one starts quietly after every attempt and the person never waits or clicks for it.
  let tsLoad = null;
  const loadTurnstile = () => window.turnstile ? Promise.resolve() : (tsLoad || (tsLoad = new Promise((ok, no) => {
    const s = el('script', { src: 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit', async: '' });
    s.onload = () => ok();
    s.onerror = () => { tsLoad = null; no(new Error('turnstile')); };
    document.head.appendChild(s);
  })));

  // ---- the dialog
  let dlg = null;
  const ui = { mode: 'in', widget: null, token: '', waiters: [] };

  function giveToken(tok) {
    ui.token = tok || '';
    ui.waiters.splice(0).forEach(fn => fn(ui.token));
  }
  // A token from the background check; waits up to 12 seconds for it, '' if it never came.
  function botToken() {
    if (ui.token) return Promise.resolve(ui.token);
    return new Promise(done => {
      const timer = setTimeout(() => done(''), 12000);
      ui.waiters.push(tok => { clearTimeout(timer); done(tok); });
    });
  }
  function freshBot() {
    ui.token = '';
    if (ui.widget != null && window.turnstile) { try { window.turnstile.reset(ui.widget); } catch (e) { /* keeps the old widget */ } }
  }
  async function startBot() {
    if (ui.widget != null) return;                      // started once and reused
    try {
      await loadTurnstile();
      if (ui.widget != null) return;
      ui.widget = window.turnstile.render(ui.bot, {
        sitekey: C.turnstile,
        language: lang,
        theme: 'light',
        size: 'flexible',
        appearance: 'interaction-only',
        callback: giveToken,
        'expired-callback': () => { ui.token = ''; },
        'error-callback': () => giveToken(''),
        'before-interactive-callback': () => ui.bot.classList.add('vga-bot--on'),
        'after-interactive-callback': () => ui.bot.classList.remove('vga-bot--on'),
      });
    } catch (e) {
      giveToken('');
    }
  }

  function say(text, kind) {
    ui.msg.textContent = text || '';
    ui.msg.className = 'vga-msg' + (kind ? ' vga-msg--' + kind : '');
  }

  function build() {
    const d = el('dialog', { class: 'vga-dlg', dir: lang === 'ar' ? 'rtl' : 'ltr', lang, 'aria-labelledby': 'vga-title' });
    const pad = el('div', { class: 'vga-pad' });
    const close = el('button', { type: 'button', class: 'vga-x', 'aria-label': t('close') }, '×');

    // the owner's logo, the same as the site's header
    const mark = el('img', { class: 'vga-mark', src: BASE + '../assets/logo.svg', alt: '', width: '40', height: '40' });
    ui.title = el('h2', { id: 'vga-title', class: 'vga-title' });
    ui.sub = el('p', { class: 'vga-sub' });

    const tabs = el('div', { class: 'vga-tabs', role: 'tablist' });
    ui.tabIn = el('button', { type: 'button', class: 'vga-tab', role: 'tab' }, t('signIn'));
    ui.tabUp = el('button', { type: 'button', class: 'vga-tab', role: 'tab' }, t('signUp'));
    tabs.append(ui.tabIn, ui.tabUp);
    ui.tabIn.addEventListener('click', () => setMode('in'));
    ui.tabUp.addEventListener('click', () => setMode('up'));

    // Continue with Google / GitHub, above the email form, in both tabs
    const prov = el('div', { class: 'vga-prov' });
    ui.provBtns = PROVIDERS.map(p => {
      const b = el('button', { type: 'button', class: 'vga-pbtn', dataset: { provider: p.id } });
      b.append(icon(p.paths), el('span', null, t(p.word)));
      b.addEventListener('click', () => withProvider(p.id));
      prov.append(b);
      return b;
    });
    const or = el('div', { class: 'vga-or' });
    or.append(el('span', null, t('orEmail')));

    const form = el('form', { novalidate: '' });
    const field = (id, label, type, ac) => {
      const w = el('label', { class: 'vga-f' });
      w.append(el('span', null, label));
      const i = el('input', { id, type, autocomplete: ac, required: '' });
      w.append(i);
      return [w, i];
    };
    const [codeW, codeI] = field('vga-code', t('code'), 'text', 'one-time-code');
    codeI.setAttribute('dir', 'ltr'); codeI.setAttribute('inputmode', 'numeric'); codeI.setAttribute('maxlength', '10');
    const [nameW, nameI] = field('vga-name', t('name'), 'text', 'name');
    const [mailW, mailI] = field('vga-email', t('email'), 'email', 'email');
    const [passW, passI] = field('vga-pass', t('password'), 'password', 'current-password');
    mailI.setAttribute('dir', 'ltr'); passI.setAttribute('dir', 'ltr');
    mailI.setAttribute('inputmode', 'email'); mailI.setAttribute('autocapitalize', 'off'); mailI.setAttribute('spellcheck', 'false');

    // password with a Show / Hide button inside the field
    const passBox = el('span', { class: 'vga-pw' });
    passBox.append(passI);
    const show = el('button', { type: 'button', class: 'vga-show', 'aria-pressed': 'false' }, t('show'));
    show.addEventListener('click', () => {
      const on = passI.type === 'password';
      passI.type = on ? 'text' : 'password';
      show.textContent = on ? t('hide') : t('show');
      show.setAttribute('aria-pressed', String(on));
      passI.focus();
    });
    passBox.append(show);
    passW.append(passBox);

    ui.tabs = tabs; ui.prov = prov; ui.or = or;
    ui.nameW = nameW; ui.name = nameI; ui.mailW = mailW; ui.email = mailI; ui.passW = passW; ui.pass = passI;
    ui.codeW = codeW; ui.code = codeI;
    // Under the password: "Forgot password?". Under the code: "Send another code". Else hidden.
    ui.link = el('button', { type: 'button', class: 'vga-link' });
    ui.link.addEventListener('click', () => ui.mode === 'code' ? submit(true) : setMode('forgot'));
    ui.back = el('button', { type: 'button', class: 'vga-link' }, t('backToSignIn'));
    ui.back.addEventListener('click', () => { if (!busy) setMode('in'); });
    ui.bot = el('div', { class: 'vga-bot' });
    ui.msg = el('p', { class: 'vga-msg', role: 'alert' });
    ui.go = el('button', { type: 'submit', class: 'vga-go' });
    form.append(nameW, mailW, codeW, passW, ui.link, ui.bot, ui.msg, ui.go, ui.back);

    // "By continuing, you agree to our Terms and Privacy Policy", as every big sign-in page says.
    // The links open in a new tab, so the half-filled form is not lost.
    const terms = ui.terms = el('p', { class: 'vga-fine vga-terms' });
    const page = (file, key) => el('a', { href: siteHome() + file, target: '_blank', rel: 'noopener' }, t(key));
    t('agree').split(/(\{terms\}|\{privacy\})/).forEach((part) => {
      if (part === '{terms}') terms.append(page('terms.html', 'termsLink'));
      else if (part === '{privacy}') terms.append(page('privacy.html', 'privacyLink'));
      else if (part) terms.append(part);
    });
    const fine = el('p', { class: 'vga-fine' }, t('botNote'));
    pad.append(close, mark, ui.title, ui.sub, tabs, prov, or, form, terms, fine);
    d.append(pad);
    close.addEventListener('click', () => d.close());
    d.addEventListener('click', e => { if (e.target === d) d.close(); });
    // The right code signs in. Leaving before the new password is saved must not stay signed in.
    d.addEventListener('close', () => { if (ui.mode === 'fresh') { setMode('in'); signOut(); } });
    form.addEventListener('submit', e => { e.preventDefault(); submit(); });
    document.body.append(d);
    return d;
  }

  // The two providers. The marks are each company's own logo, drawn as their brand pages show them.
  const PROVIDERS = [
    { id: 'google', word: 'withGoogle', paths: [
      ['#4285F4', 'M23.5 12.27c0-.85-.08-1.67-.22-2.45H12v4.64h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.09 3.57-5.16 3.57-8.81z'],
      ['#34A853', 'M12 24c3.24 0 5.96-1.07 7.95-2.92l-3.87-3c-1.08.72-2.45 1.15-4.08 1.15-3.13 0-5.79-2.11-6.74-4.96H1.27v3.1A12 12 0 0 0 12 24z'],
      ['#FBBC05', 'M5.26 14.27a7.2 7.2 0 0 1 0-4.54v-3.1H1.27a12 12 0 0 0 0 10.74l3.99-3.1z'],
      ['#EA4335', 'M12 4.77c1.76 0 3.35.61 4.6 1.8l3.43-3.43A11.97 11.97 0 0 0 1.27 6.63l3.99 3.1C6.21 6.88 8.87 4.77 12 4.77z'],
    ] },
    { id: 'github', word: 'withGithub', paths: [
      ['currentColor', 'M12 .3a12 12 0 0 0-3.8 23.38c.6.12.83-.26.83-.57L9 21.07c-3.34.72-4.04-1.61-4.04-1.61-.55-1.39-1.34-1.76-1.34-1.76-1.08-.74.09-.73.09-.73 1.2.09 1.84 1.24 1.84 1.24 1.07 1.83 2.8 1.3 3.49 1 .1-.78.42-1.31.76-1.61-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.14-.3-.54-1.52.1-3.18 0 0 1-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.28-1.55 3.29-1.23 3.29-1.23.64 1.66.24 2.88.12 3.18a4.65 4.65 0 0 1 1.23 3.22c0 4.61-2.8 5.63-5.48 5.92.42.36.81 1.1.81 2.22l-.01 3.29c0 .31.2.69.82.57A12 12 0 0 0 12 .3'],
    ] },
  ];
  function icon(paths) {
    const NS = 'http://www.w3.org/2000/svg';
    const s = document.createElementNS(NS, 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', '20'); s.setAttribute('height', '20');
    s.setAttribute('aria-hidden', 'true'); s.setAttribute('focusable', 'false');
    paths.forEach(([fill, d]) => {
      const p = document.createElementNS(NS, 'path');
      p.setAttribute('fill', fill); p.setAttribute('d', d);
      s.append(p);
    });
    return s;
  }

  // Leaves for Google / GitHub and comes back to this same page (with ?code=…, see
  // returnFromProvider). No bot check: the provider's own sign-in is the check.
  async function withProvider(provider) {
    if (busy) return;
    busy = true;
    ui.provBtns.forEach(b => { b.disabled = true; });
    say(t('toProvider'));
    try {
      await init();
      const back = location.origin + location.pathname + location.search;
      const { error } = await client.auth.signInWithOAuth({ provider, options: { redirectTo: back } });
      if (error) throw error;
      // the browser is leaving; nothing more to do here
    } catch (e) {
      say(plain(e), 'err');
      busy = false;
      ui.provBtns.forEach(b => { b.disabled = false; });
    }
  }

  function setMode(mode) {
    ui.mode = mode;
    const up = mode === 'up';
    const [title, sub, go] = {
      in: ['dlgInTitle', 'dlgInSub', 'signIn'],
      up: ['dlgUpTitle', 'dlgUpSub', 'createAccount'],
      forgot: ['forgotTitle', 'forgotSub', 'sendCode'],
      code: ['codeTitle', 'codeSub', 'next'],
      fresh: ['freshTitle', 'freshSub', 'savePassword'],
    }[mode];
    ui.title.textContent = t(title);
    ui.sub.textContent = t(sub, { email: ui.email.value.trim() });
    ui.go.textContent = t(go);
    const signing = up || mode === 'in';
    [ui.tabs, ui.prov, ui.or, ui.terms].forEach(n => { n.hidden = !signing; });
    ui.mailW.hidden = !signing && mode !== 'forgot';
    ui.codeW.hidden = mode !== 'code';
    ui.passW.hidden = !signing && mode !== 'fresh';
    ui.link.hidden = embedded || (mode !== 'in' && mode !== 'code');   // the app has its own
    ui.link.textContent = t(mode === 'code' ? 'sendAgain' : 'forgotLink');
    ui.back.hidden = mode !== 'forgot' && mode !== 'code';
    ui.code.value = '';
    if (!signing) ui.pass.value = '';
    ui.tabIn.setAttribute('aria-selected', String(!up));
    ui.tabUp.setAttribute('aria-selected', String(up));
    ui.nameW.hidden = !up;
    ui.name.required = up;
    ui.pass.setAttribute('autocomplete', up || mode === 'fresh' ? 'new-password' : 'current-password');
    say('');
    if (dlg && dlg.open) (mode === 'code' ? ui.code : mode === 'fresh' ? ui.pass : up ? ui.name : ui.email).focus();
  }

  function plain(error) {
    // too many tries, wrong password, taken email... the server's code decides the words; in
    // English the server's own sentence is shown when it is one we have no entry for
    const status = error && error.status;
    if (error && (error.name === 'AuthRetryableFetchError' || status === 0 || status >= 500)) return t('unavailable');
    const code = error && error.code;
    if (code && W.en['err_' + code]) return t('err_' + code);
    if (lang === 'en' && error && error.message) return error.message;
    return t('err_generic');
  }

  let busy = false;
  // Forgot password, one small form at a time: the email, the code that arrives, a new password.
  // Returns the next form, or '' when it is finished. An email with no account is told so, here.
  async function forgotStep(again) {
    const email = ui.email.value.trim();
    if (ui.mode === 'forgot' || again) {
      const known = await client.rpc('has_account', { p_email: email });     // null or an error: cannot say
      if (known.data === false) throw Object.assign(new Error('no account'), { code: 'no_account' });
      const captchaToken = await botToken();
      if (!captchaToken) throw new Error('bot');
      const { error } = await client.auth.resetPasswordForEmail(email, { captchaToken });
      if (error) throw error;
      return 'code';
    }
    if (ui.mode === 'code') {
      const { error } = await client.auth.verifyOtp({ email, token: ui.code.value.replace(/\D/g, ''), type: 'recovery' });
      if (error) throw error;
      return 'fresh';
    }
    const { error } = await client.auth.updateUser({ password: ui.pass.value });
    if (error) throw error;
    return '';
  }
  async function forgotSubmit(again) {
    if (ui.mode === 'forgot' && !ui.email.value.trim()) return say(t('needEmail'), 'err');
    if (ui.mode === 'code' && !again && ui.code.value.replace(/\D/g, '').length < 6) return say(t('needCode'), 'err');
    if (ui.mode === 'fresh' && !ui.pass.value) return say(t('needPassword'), 'err');
    busy = true;
    const label = ui.go.textContent;
    ui.go.disabled = ui.link.disabled = true; ui.go.textContent = t('working'); say('');
    let next = null, problem = '';
    try {
      await init();
      next = await forgotStep(again);
    } catch (e) {
      problem = e.message === 'bot' ? t('botFailed') : plain(e);
    }
    busy = false;
    ui.go.disabled = ui.link.disabled = false; ui.go.textContent = label;
    if (ui.mode === 'forgot' || again) freshBot();
    if (problem) return say(problem, 'err');
    if (next) { setMode(next); if (again) say(t('sentAgain')); return; }
    setMode('in');
    dlg.close();            // the code signed them in: they are where they were going
    refresh();
  }

  async function submit(again) {
    if (busy) return;
    if (ui.mode !== 'in' && ui.mode !== 'up') return forgotSubmit(again === true);
    const up = ui.mode === 'up';
    const name = ui.name.value.trim(), email = ui.email.value.trim(), password = ui.pass.value;
    if (up && !name) return say(t('needName'), 'err');
    if (!email) return say(t('needEmail'), 'err');
    if (!password) return say(t('needPassword'), 'err');
    busy = true;
    const label = ui.go.textContent;
    ui.go.disabled = true; ui.go.textContent = t('working'); say('');
    try {
      // the background check has usually finished long before this click
      const captchaToken = await botToken();
      if (!captchaToken) { say(t('botFailed'), 'err'); return; }
      await init();
      const res = up
        ? await client.auth.signUp({ email, password, options: { captchaToken, data: { name } } })
        : await client.auth.signInWithPassword({ email, password, options: { captchaToken } });
      if (res.error) { say(plain(res.error), 'err'); return; }
      if (!res.data || !res.data.session) { say(t('confirmNeeded'), 'err'); return; }
      ui.pass.value = '';
      setSession(res.data.session);
      dlg.close();
      refresh();
    } catch (e) {
      say(t('unavailable'), 'err');
    } finally {
      busy = false;
      ui.go.disabled = false; ui.go.textContent = label;
      freshBot();       // a check passes once: the next one starts quietly in the background
    }
  }

  async function openDialog(mode) {
    await init();
    if (!dlg) dlg = build();
    setMode(mode || 'in');
    if (providerError) { say(providerError, 'err'); providerError = ''; }
    if (!dlg.open) dlg.showModal();
    ui.email.focus();
    startBot();         // not awaited: nobody waits for it
  }

  // the header link, once this code is here
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a.vg-signin');
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    openDialog();
  });

  window.VGAccount = {
    init, openDialog, signOut, t, lang, claims, person, freshToken, refresh,
    config: C, consoleUrl, accountUrl, siteHome, el,
    state: () => state,
    onChange: fn => { listeners.add(fn); if (state.ready) fn(false); },
  };
  if (!document.querySelector('link[data-vga-css]')) {
    const l = el('link', { rel: 'stylesheet', href: BASE + 'account.css', 'data-vga-css': '1' });
    document.head.appendChild(l);
  }
})();
