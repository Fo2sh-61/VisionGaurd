// The sign-up form as the VG app shows it, in a frame on its own Sign up page (spec 044).
// It is the website's own dialog, so the account, the words and the bot check are the same ones,
// and the box never sees the password. The page around it is told three things and nothing
// personal: the form is ready, how tall it is, and that the account was made.
// The sign-in itself is not kept (account.js: `embedded`): only the account is made here.
(() => {
  'use strict';
  const A = window.VGAccount;
  if (new URLSearchParams(location.search).get('theme') === 'dark') document.documentElement.classList.add('vga-dark');
  // Any box may show this form, at any address, so there is no one origin to name.
  const tell = (type, more) => window.parent.postMessage(Object.assign({ source: 'vg-signup', type }, more), '*');

  let done = false;
  A.onChange(() => {
    if (done || !A.person()) return;
    done = true;
    tell('done');
    A.signOut();
  });

  A.openDialog('up').then(() => {
    const dlg = document.querySelector('.vga-dlg');
    // Here the form is the page: Escape must not leave an empty frame.
    dlg.addEventListener('cancel', e => e.preventDefault());
    dlg.addEventListener('close', () => { if (!done) dlg.showModal(); });
    const pad = dlg.querySelector('.vga-pad');
    const size = () => tell('height', { height: Math.ceil(pad.getBoundingClientRect().height) });
    new ResizeObserver(size).observe(pad);
    size();
    tell('ready');
  });
})();
