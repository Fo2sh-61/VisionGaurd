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
    const name = (typeof meta.name === 'string' && meta.name.trim()) || email.split('@')[0] || '?';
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
    client = window.supabase.createClient(C.url, C.key, {
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false },
    });
    started = (async () => {
      try {
        const { data } = await client.auth.getSession();
        setSession(data && data.session);
      } catch (e) { setSession(null); }
      // the callback must not wait on the client (it would deadlock), so it only records
      client.auth.onAuthStateChange((event, session) => { setSession(session); });
      refresh();
      setInterval(refresh, 5 * 60 * 1000);
      document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - lastRefresh > 60000) refresh(); });
    })();
    return started;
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

    // the same little mark as the site's header
    const mark = el('div', { class: 'vga-mark', 'aria-hidden': 'true' });
    mark.append(el('div', { class: 'vga-mark-dot' }));
    ui.title = el('h2', { id: 'vga-title', class: 'vga-title' });
    ui.sub = el('p', { class: 'vga-sub' });

    const tabs = el('div', { class: 'vga-tabs', role: 'tablist' });
    ui.tabIn = el('button', { type: 'button', class: 'vga-tab', role: 'tab' }, t('signIn'));
    ui.tabUp = el('button', { type: 'button', class: 'vga-tab', role: 'tab' }, t('signUp'));
    tabs.append(ui.tabIn, ui.tabUp);
    ui.tabIn.addEventListener('click', () => setMode('in'));
    ui.tabUp.addEventListener('click', () => setMode('up'));

    const form = el('form', { novalidate: '' });
    const field = (id, label, type, ac) => {
      const w = el('label', { class: 'vga-f' });
      w.append(el('span', null, label));
      const i = el('input', { id, type, autocomplete: ac, required: '' });
      w.append(i);
      return [w, i];
    };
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

    ui.nameW = nameW; ui.name = nameI; ui.email = mailI; ui.pass = passI;
    ui.bot = el('div', { class: 'vga-bot' });
    ui.msg = el('p', { class: 'vga-msg', role: 'alert' });
    ui.go = el('button', { type: 'submit', class: 'vga-go' });
    form.append(nameW, mailW, passW, ui.bot, ui.msg, ui.go);

    const fine = el('p', { class: 'vga-fine' }, t('botNote'));
    pad.append(close, mark, ui.title, ui.sub, tabs, form, fine);
    d.append(pad);
    close.addEventListener('click', () => d.close());
    d.addEventListener('click', e => { if (e.target === d) d.close(); });
    form.addEventListener('submit', e => { e.preventDefault(); submit(); });
    document.body.append(d);
    return d;
  }

  function setMode(mode) {
    ui.mode = mode;
    const up = mode === 'up';
    ui.title.textContent = up ? t('dlgUpTitle') : t('dlgInTitle');
    ui.sub.textContent = up ? t('dlgUpSub') : t('dlgInSub');
    ui.go.textContent = up ? t('createAccount') : t('signIn');
    ui.tabIn.setAttribute('aria-selected', String(!up));
    ui.tabUp.setAttribute('aria-selected', String(up));
    ui.nameW.hidden = !up;
    ui.name.required = up;
    ui.pass.setAttribute('autocomplete', up ? 'new-password' : 'current-password');
    say('');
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
  async function submit() {
    if (busy) return;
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
