// The Console page (spec 035, P35-FR-005, scenarios 6-8). It exists for people whose signed
// token carries a site (vg_site) or the owner flag (vg_super); everybody else gets plain words
// and no data call. Nothing here opens by itself: the console opens only when a button is pressed.
(() => {
  'use strict';
  const A = window.VGAccount, el = A.el, t = A.t;
  const C = A.config;

  const lang = document.getElementById('vga-lang');
  lang.href = 'console.html' + (A.lang === 'ar' ? '' : '?lang=ar');
  lang.textContent = A.lang === 'ar' ? 'English' : 'العربية';
  document.getElementById('vga-logo').href = A.siteHome();
  document.title = t('consoleTitle') + ' — VisionGuard';
  document.getElementById('vga-h1').textContent = t('consoleTitle');
  const acct = document.getElementById('vga-acct');
  const body = document.getElementById('vga-body');
  const lead = document.getElementById('vga-lead');

  let rows = [];          // what the server said about the site(s)
  let picked = null;      // the owner's choice, by site id
  let failure = '';       // a plain sentence, or ''
  let loading = false;
  let pending = false;    // claims changed while a call was running: ask again after it
  let loadedFor = '';     // which kind of call was made last

  // ---- times: the server sends an ISO time; the viewer's own zone, HH:MM (and the day when not today)
  const two = n => String(n).padStart(2, '0');
  function clock(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return '';
    const hm = two(d.getHours()) + ':' + two(d.getMinutes());
    const now = new Date();
    if (d.toDateString() === now.toDateString()) return hm;
    return d.getDate() + '/' + (d.getMonth() + 1) + ' ' + hm;
  }

  // ---- the call: POST <url>/rest/v1/rpc/<name>, apikey = publishable key, Authorization = the person's token
  async function rpc(name) {
    const token = await A.freshToken();
    if (!token) throw Object.assign(new Error('no session'), { status: 401 });
    const r = await fetch(C.url + '/rest/v1/rpc/' + name, {
      method: 'POST',
      headers: { apikey: C.key, Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: '{}',
    });
    if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { status: r.status });
    const data = await r.json();
    return Array.isArray(data) ? data : (data ? [data] : []);
  }

  async function load() {
    const c = A.claims();
    if (!A.person() || !c.allowed) return;
    if (loading) { pending = true; return; }
    loading = true; pending = false; failure = '';
    render();
    try {
      rows = await rpc(c.owner ? 'owner_sites' : 'my_site');
      loadedFor = c.owner ? 'owner' : 'site';
      if (c.owner && !rows.some(r => r.site_id === picked)) picked = rows.length === 1 ? rows[0].site_id : null;
    } catch (e) {
      rows = [];
      failure = e.status === 401 || e.status === 403 ? t('consoleExpired') : t('consoleLoadFailed');
    }
    loading = false;
    render();
    if (pending) load();
  }

  // ---- the two Open addresses, exactly as the contract says
  // site link = https://www.vision-guard.org/console/#site=<encoded relay url>&fp=<fingerprint>
  // open      = https://www.vision-guard.org/console/#/open?link=<encoded site link>&token=<access token>
  function openAddress(row, which, token) {
    const siteLink = C.appOrigin + '/' + which + '/#site=' + encodeURIComponent(row.relay_url) + '&fp=' + row.fingerprint;
    return C.appOrigin + '/' + which + '/#/open?link=' + encodeURIComponent(siteLink) + '&token=' + token;
  }
  async function open(row, which) {
    const token = await A.freshToken();
    if (!token) return;
    location.assign(openAddress(row, which, token));
  }

  // a touch phone or tablet; a PC never sees the install link (spec 036, P36-FR-004)
  function phone() {
    try { return matchMedia('(pointer: coarse)').matches; } catch (e) { return false; }
  }

  function roleWords(row) {
    if (A.claims().owner) return t('roleOwner');
    return row.role === 'admin' ? t('roleAdmin') : row.role === 'it' ? t('roleIt') : (row.role || '');
  }

  function detail(row) {
    const card = el('div', { class: 'vga-card' });
    card.append(el('h2', null, row.name || row.site_id));
    const status = el('div', { class: 'vga-row' });
    status.append(el('b', null, t('consoleStatus')));
    const online = row.state === 'online', offline = row.state === 'offline';
    const words = online ? t('statusOnline')
      : offline ? (row.since ? t('statusOffline', { time: clock(row.since) }) : t('statusOfflineNoTime'))
      : t('statusNever');
    status.append(el('span', { class: 'vga-pill vga-pill--' + (online ? 'online' : offline ? 'offline' : 'never') }, words));
    card.append(status);
    if (row.as_of && row.state !== 'never') {
      const r = el('div', { class: 'vga-row' });
      r.append(el('b', null, ''), el('span', null, t('lastReport', { time: clock(row.as_of) })));
      card.append(r);
    }
    const role = el('div', { class: 'vga-row' });
    role.append(el('b', null, t('consoleRole')), el('span', null, roleWords(row)));
    card.append(role);

    if (online && row.relay_url && row.fingerprint) {
      const b = el('div', { class: 'vga-btnrow' });
      const o = el('button', { type: 'button', class: 'vga-btn1' }, t('open'));
      o.addEventListener('click', () => open(row, 'console'));
      const p = el('button', { type: 'button', class: 'vga-btn2' }, t('openPhone'));
      p.addEventListener('click', () => open(row, 'app'));
      b.append(o, p);
      card.append(b);
      // Spec 036: on a phone, a quiet way to the install card after its one-time offer.
      // It opens the phone app in this tab and asks it to show the card again.
      if (phone()) {
        const i = el('a', { href: '#', class: 'vga-installlink' }, t('installPhone'));
        i.addEventListener('click', e => {
          e.preventDefault();
          try { sessionStorage.setItem('vg.install.ask', '1'); } catch (x) { /* storage blocked: the app still opens */ }
          open(row, 'app');
        });
        card.append(i);
      }
    } else {
      // no button, only the reason
      card.append(el('p', { class: 'vga-note' }, online ? t('noRelayNote') : offline ? t('offlineNote') : t('neverNote')));
    }
    return card;
  }

  function render() {
    const p = A.person(), c = A.claims();
    acct.replaceChildren();
    body.replaceChildren();
    if (p) {
      const out = el('a', { href: '#' }, t('signOut'));
      out.addEventListener('click', e => { e.preventDefault(); A.signOut(); });
      acct.append(out);
    }
    lead.textContent = '';
    if (!A.state().ready) return;
    if (!p) {
      lead.textContent = t('consoleSignInFirst');
      const b = el('button', { type: 'button', class: 'vga-btn1' }, t('signIn'));
      b.addEventListener('click', () => A.openDialog());
      body.append(b);
      return;
    }
    if (!c.allowed) { lead.textContent = t('consoleNotAllowed'); return; }
    lead.textContent = t('consoleIntro');
    if (loading && !rows.length) { body.append(el('p', { class: 'vga-note' }, t('consoleLoading'))); return; }
    if (failure) body.append(el('p', { class: 'vga-msg vga-msg--err' }, failure));

    if (c.owner) {
      if (rows.length) {
        body.append(el('p', { class: 'vga-note' }, t('consolePick')));
        const list = el('div', { class: 'vga-sites' });
        rows.forEach(r => {
          const b = el('button', { type: 'button', class: 'vga-sitebtn', 'aria-pressed': String(r.site_id === picked) });
          const online = r.state === 'online', never = r.state !== 'online' && r.state !== 'offline';
          b.append(el('span', null, r.name || r.site_id),
            el('span', { class: 'vga-pill vga-pill--' + (online ? 'online' : never ? 'never' : 'offline') },
              online ? t('statusOnline') : never ? t('statusNever') : t('statusOfflineNoTime')));
          b.addEventListener('click', () => { picked = r.site_id; render(); });
          list.append(b);
        });
        body.append(list);
        const row = rows.find(r => r.site_id === picked);
        if (row) body.append(detail(row));
      } else if (!failure && loadedFor) body.append(el('p', { class: 'vga-note' }, t('consoleNoRows')));
    } else if (rows.length) {
      body.append(detail(rows[0]));
    } else if (!failure && loadedFor) {
      body.append(el('p', { class: 'vga-note' }, t('consoleNoRows')));
    }
    if (!loading) {
      const again = el('button', { type: 'button', class: 'vga-btn2' }, t('consoleRefresh'));
      again.addEventListener('click', load);
      body.append(again);
    }
  }

  // (re)load when the person or their claims change, and once a minute while the page is in view
  A.onChange(changed => { if (changed) { rows = []; picked = null; loadedFor = ''; } render(); if (changed || (!loadedFor && !loading)) load(); });
  A.init();
  setInterval(() => { if (!document.hidden) load(); }, 60000);
})();
