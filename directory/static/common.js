/* Shared helpers for sign-in.html, sites.html and boxes.html.
   No framework. Server text only ever reaches the page through textContent. */
(function () {
  'use strict';

  // Where the console lives; the site's link and the one-time ticket go after the #.
  var CONSOLE_URL = 'https://www.vision-guard.org/console/';

  function words() { return window.VG_WORDS[window.VG_WORDS.lang] || window.VG_WORDS.en; }

  // t('offlineSince', {time: '14:02'}) -> "Offline since 14:02"
  function t(id, vars) {
    var s = words()[id];
    if (s === undefined) s = window.VG_WORDS.en[id];
    if (s === undefined) return id;
    return String(s).replace(/\{(\w+)\}/g, function (m, k) {
      return vars && vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : m;
    });
  }

  // h('div', {class: 'x'}, 'text', childNode) -> element; strings become text nodes.
  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.indexOf('on') === 0) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c === null || c === undefined || c === false) continue;
      el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    }
    return el;
  }

  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); }

  // Read a field whichever way the server spells it: pick(row, 'asOf', 'as_of').
  function pick(o) {
    if (!o) return undefined;
    for (var i = 1; i < arguments.length; i++) {
      if (o[arguments[i]] !== undefined) return o[arguments[i]];
    }
    return undefined;
  }

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  // An engine Instant is { utc, tzOffsetMinutes }: the moment and the site's own offset.
  // Shift by that offset and read the UTC fields, so the browser's zone never matters.
  // Gives "14:02", or "27 Nov 14:02" when it is not the same day at that offset. null -> null.
  function shifted(inst, ms) {
    var off = pick(inst, 'tzOffsetMinutes', 'tz_offset_minutes');
    return new Date(ms + (typeof off === 'number' ? off : 0) * 60000);
  }
  function formatTime(inst) {
    if (!inst || !inst.utc) return null;
    var ms = Date.parse(inst.utc);
    if (isNaN(ms)) return null;
    var d = shifted(inst, ms), now = shifted(inst, Date.now());
    var hm = pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
    var same = d.getUTCFullYear() === now.getUTCFullYear() && d.getUTCMonth() === now.getUTCMonth() &&
      d.getUTCDate() === now.getUTCDate();
    return same ? hm : d.getUTCDate() + ' ' + MONTHS[d.getUTCMonth()] + ' ' + hm;
  }

  // fetch JSON from the same origin. Always resolves {ok, status, body}; a network
  // failure gives status 0 so a page can say "could not reach" in plain words.
  function api(method, path, data) {
    var opt = { method: method, credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (data !== undefined) {
      opt.headers['Content-Type'] = 'application/json';
      opt.body = JSON.stringify(data);
    }
    return fetch(path, opt).then(function (r) {
      return r.text().then(function (txt) {
        var body = null;
        try { body = txt ? JSON.parse(txt) : null; } catch (e) { body = null; }
        return { ok: r.ok, status: r.status, body: body };
      });
    }, function () { return { ok: false, status: 0, body: null }; });
  }

  // The server's own plain reason, when it sent one.
  function reasonOf(res) {
    var b = res && res.body;
    if (!b) return null;
    var r = b.reason || b.message || b.detail || b.refused || b.error;
    return typeof r === 'string' && r ? r : null;
  }

  function goSignIn() { window.location.href = 'sign-in.html'; }

  function signOut() {
    return api('POST', '/auth/logout').then(goSignIn, goSignIn);
  }

  function copyButton(getText, statusEl) {
    return h('button', {
      type: 'button', class: 'btn btn-quiet', text: t('copy'),
      onclick: function () {
        var done = function () { statusEl.textContent = t('copied'); };
        var fail = function () { statusEl.textContent = t('copyFailed'); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(getText()).then(done, fail);
        else fail();
      }
    });
  }

  window.VG = {
    CONSOLE_URL: CONSOLE_URL, t: t, h: h, clear: clear, pick: pick, formatTime: formatTime,
    api: api, reasonOf: reasonOf, goSignIn: goSignIn, signOut: signOut, copyButton: copyButton
  };
})();
