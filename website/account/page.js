// The plain account page (account/index.html): the same sign-in as the dialog, for people who
// land here directly (and for the header link when scripts could not load in place).
// Signing in here stays here: nothing redirects; a link goes back to the website.
(() => {
  'use strict';
  const A = window.VGAccount, el = A.el, t = A.t;
  const other = A.lang === 'ar' ? '' : '?lang=ar';
  const lang = document.getElementById('vga-lang');
  lang.href = 'index.html' + other;
  lang.textContent = A.lang === 'ar' ? 'English' : 'العربية';
  document.getElementById('vga-logo').href = A.siteHome();
  document.title = t('pageTitle') + ' — VisionGuard';
  document.getElementById('vga-h1').textContent = t('pageTitle');

  function render() {
    const p = A.person(), c = A.claims();
    const box = document.getElementById('vga-actions');
    box.replaceChildren();
    const lead = document.getElementById('vga-lead');
    if (!p) {
      lead.textContent = t('pageSignedOut');
      const b = el('button', { type: 'button', class: 'vga-btn1' }, t('signIn'));
      b.addEventListener('click', () => A.openDialog());
      const b2 = el('button', { type: 'button', class: 'vga-btn2' }, t('signUp'));
      b2.addEventListener('click', () => A.openDialog('up'));
      box.append(b, b2);
    } else {
      lead.textContent = t('signedInAs', { email: p.email }) + '. ' + (c.allowed ? '' : t('pageNoConsole') + ' ') + t('pageSignedIn');
      if (c.allowed) box.append(el('a', { href: A.consoleUrl(), class: 'vga-btn1' }, t('console')));
      const o = el('button', { type: 'button', class: 'vga-btn2' }, t('signOut'));
      o.addEventListener('click', () => A.signOut());
      box.append(o);
    }
    box.append(el('a', { href: A.siteHome(), class: 'vga-btn2' }, t('backToSite')));
  }
  A.onChange(render);
  // The link in the box's email: straight to "Forgot password?".
  const forgot = new URLSearchParams(location.search).has('forgot');
  A.init().then(() => { render(); if (forgot) A.openDialog('forgot'); });
})();
