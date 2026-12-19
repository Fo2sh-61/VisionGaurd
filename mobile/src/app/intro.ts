/*  The VG start-up intro, every time the app is opened.
 *
 *  The VG drop icon floats in from above the screen, lands with a soft
 *  squash and bounce, and radar rings ripple out from it. The name rises
 *  under it, and a gentle loading line glides until the app is ready.
 *  When it is, the line fills, the intro drifts up and dissolves, and the
 *  app fades in underneath — one continuous crossfade, no jump.
 *
 *  It is a plain DOM overlay laid over the app, so React starts underneath
 *  it at the same moment and nothing waits for it.
 *
 *  - How long: at least MIN_MS so the landing is seen, then until the page
 *    has loaded and the app has drawn something, never longer than MAX_MS
 *    (an engine that is down gets its own honest notice in the app; the
 *    intro must never hide that).
 *  - Once per opening: sessionStorage, so a refresh in the same window does
 *    not replay it; a fresh launch does.
 *  - The phone app also plays it each time it is brought back from the
 *    phone's recent apps (`{ onReturn: true }`, owner, 7 Dec 2026): opening
 *    VG always looks the same, whether it was closed or only put aside.
 *    The console does not: on a computer, switching windows is not opening.
 *  - Sound plays by itself, no prompt: an app added to the home screen (and
 *    an installed console) may play sound on open. It goes through the Web
 *    Audio engine, decoded before the landing so it starts exactly on it.
 *    Where a browser still holds sound back (a plain browser tab, iPhone),
 *    the intro plays silent, and the first touch during it releases the
 *    sound (a finger releases it as it lifts). Never an error, never a question.
 *  - Light or dark follows the mode this device was left in (the same
 *    'vg.dark' the app keeps; the phone's own setting when never chosen).
 *  - Until the intro starts, index.html paints the intro's dark colour
 *    (#vg-pre), so the phone's own start screen, the page and the intro are
 *    one dark, unbroken background.
 *  - Nothing skips it: a tap, click or key does nothing (the owner's choice).
 *    Reduced-motion users never see it.
 *  - Where the sound comes from: public/intro/CREDITS.txt.
 *
 *  The console and the phone app each hold an identical copy of this file.
 */

const PLAYED_KEY = 'vg.intro.played';
const LAND_MS = 1350; // the icon touches down; the sound starts here
const MIN_MS = 4000; // the owner's minimum: 4 s, long enough to see the line glide
const MAX_MS = 10000;
const FILL_MS = 420; // the loading line fills once the app is ready
const FADE_MS = 750; // then the intro and the app crossfade
const EASE = 'cubic-bezier(.22,1,.36,1)';

const CSS = `
.vgi{position:fixed;inset:0;z-index:2147483000;overflow:hidden;cursor:pointer;
  background:radial-gradient(ellipse at 50% 45%,#12231e 0%,#0a1311 60%,#070c0b 100%);
  display:grid;place-items:center;font-family:inherit;user-select:none}
.vgi--out{transition:opacity ${FADE_MS}ms ${EASE} 150ms;opacity:0;pointer-events:none}
.vgi--out .vgi__stage{transition:transform ${FADE_MS}ms ${EASE},opacity 380ms ease-out;
  transform:translateY(calc(-3vh - 14px)) scale(.96);opacity:0}
.vgi--out .vgi__drop img,.vgi--out .vgi__ring{animation-play-state:paused}
.vgi__stage{display:flex;flex-direction:column;align-items:center;gap:30px;transform:translateY(-3vh)}
.vgi__target{position:relative;width:min(32vw,132px);aspect-ratio:1}

/* Radar: one ripple on landing, then a slow calm pulse while loading. */
.vgi__ring{position:absolute;left:50%;top:50%;width:100%;aspect-ratio:1;border-radius:50%;
  border:1.5px solid rgba(95,191,152,.5);transform:translate(-50%,-50%) scale(.9);opacity:0}
.vgi__ring--land{border-width:2px;border-color:rgba(159,230,198,.8);
  animation:vgi-ripple 1.3s ${LAND_MS}ms cubic-bezier(.15,.6,.3,1) forwards}
.vgi__ring--1{animation:vgi-ripple 2.7s ${LAND_MS + 500}ms ease-out infinite}
.vgi__ring--2{animation:vgi-ripple 2.7s ${LAND_MS + 1400}ms ease-out infinite}
.vgi__ring--3{animation:vgi-ripple 2.7s ${LAND_MS + 2300}ms ease-out infinite}

/* The drop: floats down from above the screen, squashes, bounces, settles,
   then breathes softly while the app loads. */
.vgi__drop{position:absolute;inset:0;transform-origin:50% 100%;
  transform:translateY(-75vh) rotate(-14deg) scale(.85);opacity:0;
  animation:vgi-fall 1.15s .2s cubic-bezier(.33,0,.25,1) forwards,
            vgi-bounce .85s ${LAND_MS}ms linear forwards}
.vgi__drop img{width:100%;height:100%;display:block;
  filter:drop-shadow(0 10px 24px rgba(0,0,0,.45));
  animation:vgi-breathe 3.2s ${LAND_MS + 900}ms ease-in-out infinite}
.vgi__shadow{position:absolute;left:12%;right:12%;bottom:-16%;height:10%;border-radius:50%;
  background:radial-gradient(closest-side,rgba(0,0,0,.55),transparent);
  transform:scaleX(.2);opacity:0;
  animation:vgi-shadow 1.15s .2s cubic-bezier(.33,0,.25,1) forwards}

.vgi__name{font-size:clamp(26px,6vw,44px);font-weight:700;letter-spacing:.02em;line-height:1;
  direction:ltr;opacity:0;transform:translateY(10px);
  animation:vgi-rise .7s ${LAND_MS + 350}ms cubic-bezier(.2,.8,.2,1) forwards}
.vgi__name .v{color:#E6EEE8}
.vgi__name .g{color:#5FBF98}

/* Loading: a bar that fills, bright mint on a lit track, with a soft light
 * sliding over it. It reaches 90% by MIN_MS and fills the rest once the
 * app is ready. Meant to read clearly on a dim phone screen in dark mode. */
.vgi__load{position:relative;width:min(60vw,240px);height:6px;border-radius:6px;overflow:hidden;
  background:rgba(230,238,232,.2);box-shadow:inset 0 0 0 1px rgba(230,238,232,.14),0 0 14px rgba(95,191,152,.25);
  opacity:0;animation:vgi-show .5s ${LAND_MS + 350}ms ease-out forwards}
.vgi__load b{position:absolute;inset:0;border-radius:6px;transform-origin:left;transform:scaleX(0);
  background:linear-gradient(90deg,#5FBF98,#A6F0D0);
  animation:vgi-progress ${MIN_MS - LAND_MS - 350}ms ${LAND_MS + 350}ms cubic-bezier(.3,.7,.4,1) forwards}
.vgi--done .vgi__load b{animation:vgi-finish ${FILL_MS}ms ${EASE} forwards}
.vgi--done .vgi__load i{opacity:0;transition:opacity .25s}
.vgi__load i{position:absolute;top:0;bottom:0;width:40%;left:-40%;
  background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,255,255,.75) 50%,rgba(255,255,255,0));
  animation:vgi-glide 1.4s ${LAND_MS + 350}ms cubic-bezier(.45,0,.55,1) infinite}

/* Light mode: same motion, daylight colours. */
.vgi--light{background:radial-gradient(ellipse at 50% 45%,#ffffff 0%,#eef3ef 60%,#e2eae4 100%)}
.vgi--light .vgi__name .v{color:#1F5444}
.vgi--light .vgi__name .g{color:#2F7560}
.vgi--light .vgi__ring{border-color:rgba(47,117,96,.38)}
.vgi--light .vgi__ring--land{border-color:rgba(47,117,96,.7)}
.vgi--light .vgi__drop img{filter:drop-shadow(0 10px 22px rgba(31,84,68,.22))}
.vgi--light .vgi__shadow{background:radial-gradient(closest-side,rgba(31,84,68,.28),transparent)}
.vgi--light .vgi__load{background:rgba(31,84,68,.16);box-shadow:inset 0 0 0 1px rgba(31,84,68,.1)}
.vgi--light .vgi__load i{background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,255,255,.7) 50%,rgba(255,255,255,0))}
.vgi--light .vgi__load b{background:linear-gradient(90deg,#43917A,#2F7560);box-shadow:0 0 10px rgba(47,117,96,.3)}
/* The bar and its light are painted on canvases (paintBar): Samsung Internet's
 * dark mode repaints every CSS colour, even on a page that asks it not to, and
 * tells the page nothing, but leaves canvas pixels alone (measured on a Galaxy
 * S26, 19 Dec 2026). The CSS colours above stay as the fallback. */
.vgi__load b,.vgi__load i{overflow:hidden}
.vgi__load canvas{display:block;width:100%;height:100%}
.vgi--canvas .vgi__load b,.vgi--canvas .vgi__load i{background:none}

@keyframes vgi-fall{
  0%{opacity:0;transform:translateY(-75vh) rotate(-14deg) scale(.85)}
  15%{opacity:1}
  70%{transform:translateY(-6vh) rotate(5deg) scale(.97)}
  100%{opacity:1;transform:translateY(0) rotate(0) scale(1)}}
@keyframes vgi-bounce{
  0%{transform:none}
  14%{transform:scale(1.16,.82)}
  38%{transform:translateY(-16%) scale(.94,1.07)}
  60%{transform:translateY(0) scale(1.05,.95)}
  78%{transform:translateY(-4%) scale(.99,1.01)}
  100%{transform:none}}
@keyframes vgi-shadow{0%{opacity:0;transform:scaleX(.2)}100%{opacity:1;transform:scaleX(1)}}
@keyframes vgi-breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.035)}}
@keyframes vgi-ripple{0%{opacity:.9;transform:translate(-50%,-50%) scale(.9)}
  100%{opacity:0;transform:translate(-50%,-50%) scale(3.4)}}
@keyframes vgi-rise{to{opacity:1;transform:none}}
@keyframes vgi-show{to{opacity:1}}
@keyframes vgi-glide{0%{left:-40%}100%{left:100%}}
@keyframes vgi-progress{to{transform:scaleX(.9)}}
@keyframes vgi-finish{from{transform:scaleX(.9)}to{transform:scaleX(1)}}
`;

function alreadyPlayed(): boolean {
  try {
    if (sessionStorage.getItem(PLAYED_KEY)) return true;
    sessionStorage.setItem(PLAYED_KEY, '1');
  } catch {
    /* Storage blocked: play it, there is no way to remember. */
  }
  return false;
}

/** Light or dark, as the app will open: the device's saved choice, else
 *  the phone's or computer's own setting. Mirrors ThemeContext. */
function isDark(): boolean {
  // Samsung Internet's dark mode repaints the page and hides that it does
  // (it reports prefers-color-scheme: light), turning the light intro grey
  // with both halves of the name the same mint. Its repainting keeps light
  // words and the canvas bar, so there the dark intro is the one that always
  // looks as designed (owner's choice, 19 Dec 2026).
  if (/SamsungBrowser/.test(navigator.userAgent)) return true;
  try {
    const saved = localStorage.getItem('vg.dark');
    if (saved !== null) return saved === '1';
  } catch {
    /* storage blocked: follow the device */
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? true;
}

/** Paints the loading bar and its sliding light onto their canvases, in this
 *  mode's colours (the same as the CSS ones). Any failure keeps the CSS look. */
function paintBar(root: HTMLElement, dark: boolean): void {
  try {
    const [bar, light] = Array.from(root.querySelectorAll<HTMLCanvasElement>('.vgi__load canvas'));
    const paint = (c: HTMLCanvasElement, stops: [number, string][]) => {
      c.width = 240;
      c.height = 6;
      const x = c.getContext('2d');
      if (!x) throw new Error('no canvas');
      const g = x.createLinearGradient(0, 0, 240, 0);
      for (const [at, colour] of stops) g.addColorStop(at, colour);
      x.fillStyle = g;
      x.fillRect(0, 0, 240, 6);
    };
    paint(bar, dark ? [[0, '#5FBF98'], [1, '#A6F0D0']] : [[0, '#43917A'], [1, '#2F7560']]);
    const glow = dark ? 'rgba(255,255,255,.75)' : 'rgba(255,255,255,.7)';
    paint(light, [[0, 'rgba(255,255,255,0)'], [0.5, glow], [1, 'rgba(255,255,255,0)']]);
    root.classList.add('vgi--canvas');
  } catch {
    /* no canvas: the CSS colours show instead */
  }
}

/** The page has loaded and the app has drawn something under the intro. */
function appReady(): boolean {
  const root = document.getElementById('root');
  return document.readyState === 'complete' && !!root && root.childElementCount > 0;
}

const BACK_AFTER_MS = 1000; // a blink of the screen is not an opening
let showing = false;

/** Plays the intro over the app once per opening and, with `onReturn`,
 *  again whenever the app comes back to the screen. Returns at once. */
export function playIntro(options: { onReturn?: boolean } = {}): void {
  if (typeof document === 'undefined') return;
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
  if (alreadyPlayed()) document.getElementById('vg-pre')?.remove();
  else show();
  if (!options.onReturn) return;
  let hiddenAt = 0;
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      hiddenAt = Date.now();
      return;
    }
    if (hiddenAt && Date.now() - hiddenAt >= BACK_AFTER_MS) show();
  });
}

function show(): void {
  if (showing) return;
  showing = true;
  const pre = document.getElementById('vg-pre');

  const base = import.meta.env.BASE_URL;
  const style = document.createElement('style');
  style.textContent = CSS;
  document.head.appendChild(style);

  const root = document.createElement('div');
  const dark = isDark();
  root.className = dark ? 'vgi' : 'vgi vgi--light';
  root.setAttribute('role', 'presentation');
  root.setAttribute('aria-hidden', 'true');
  root.innerHTML = `
    <div class="vgi__stage">
      <div class="vgi__target">
        <div class="vgi__ring vgi__ring--land"></div>
        <div class="vgi__ring vgi__ring--1"></div>
        <div class="vgi__ring vgi__ring--2"></div>
        <div class="vgi__ring vgi__ring--3"></div>
        <div class="vgi__shadow"></div>
        <div class="vgi__drop"><img src="${base}logo.svg" alt="" draggable="false"></div>
      </div>
      <div class="vgi__name"><span class="v">Vision</span><span class="g">Guard</span></div>
      <div class="vgi__load"><b><canvas></canvas></b><i><canvas></canvas></i></div>
    </div>`;
  document.body.appendChild(root);
  paintBar(root, dark);
  pre?.remove(); // the intro now paints the same dark itself

  // The phone's status bar matches the intro while it plays.
  const themeMeta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  const appTheme = themeMeta?.content;
  if (themeMeta) themeMeta.content = dark ? '#0a1311' : '#eef3ef';

  // The app draws underneath but stays invisible until the crossfade, so the
  // first thing seen after the intro is a finished screen, not one loading.
  const app = document.getElementById('root');
  if (app) app.style.opacity = '0';

  const sound = startSound(`${base}intro/vg-intro.mp3`, LAND_MS);

  const started = performance.now();
  let done = false;
  // Nothing skips it: a tap or key does nothing (6 Dec 2026, the owner's
  // call). It ends only when the app is ready, after MIN_MS.
  const finish = () => {
    if (done) return;
    done = true;
    window.clearInterval(readyTimer);
    // Otherwise the sound rings out on its own: cutting it would be the one
    // abrupt thing in the whole exit.
    root.classList.add('vgi--done');
    window.setTimeout(() => {
      if (themeMeta && appTheme) themeMeta.content = appTheme;
      root.classList.add('vgi--out');
      if (app) {
        // A beat after the logo has cleared, so the two never overlap.
        app.style.transition = `opacity ${FADE_MS}ms ${EASE} 280ms`;
        app.style.opacity = '1';
      }
    }, FILL_MS);
    window.setTimeout(() => {
      root.remove();
      style.remove();
      showing = false;
      if (app) {
        app.style.removeProperty('transition');
        app.style.removeProperty('opacity');
      }
    }, FILL_MS + FADE_MS + 320);
  };
  const readyTimer = window.setInterval(() => {
    const elapsed = performance.now() - started;
    if ((elapsed >= MIN_MS && appReady()) || elapsed >= MAX_MS) finish();
  }, 200);
  // Where the browser held the sound back, a touch releases it. Nothing
  // else happens on a touch: the intro carries on. A finger counts as
  // permission only when it lifts (pointerup), a mouse when it presses: on
  // pointerdown alone a phone never released the sound (seen on a Galaxy
  // S26, 19 Dec 2026).
  for (const type of ['pointerdown', 'pointerup', 'keydown'] as const) {
    root.addEventListener(type, () => void sound.unlock());
  }
}

type Sound = {
  /** True when this touch released held-back sound. */
  unlock: () => boolean;
  stop: (fadeMs: number) => void;
};

/** Plays the sound `atMs` from now. Two ways, because phones differ in
 *  which one they let start by itself: first an ordinary <audio> element,
 *  and if the browser refuses that, Web Audio. If both are held back, the
 *  first touch releases it (no prompt, the intro carries on). */
function startSound(url: string, atMs: number): Sound {
  const element = new Audio(url);
  element.preload = 'auto';
  element.volume = 0.85;
  const web = startWebAudio(url);
  let viaElement = false;
  let stopped = false;

  window.setTimeout(() => {
    if (stopped) return;
    element.play().then(
      () => {
        viaElement = true;
        web.cancel();
      },
      () => web.due(), // refused: try Web Audio, which may be allowed
    );
  }, atMs);

  return {
    unlock: () => (viaElement ? false : web.unlock()),
    stop: (fadeMs) => {
      stopped = true;
      if (!viaElement) {
        element.pause();
        web.stop(fadeMs);
        return;
      }
      const from = element.volume;
      const t0 = performance.now();
      const step = window.setInterval(() => {
        const k = Math.min(1, (performance.now() - t0) / fadeMs);
        element.volume = from * (1 - k);
        if (k >= 1) {
          window.clearInterval(step);
          element.pause();
        }
      }, 30);
    },
  };
}

type WebSound = Sound & { due: () => void; cancel: () => void };

/** Decodes the sound now; plays it through Web Audio once `due()` is called. */
function startWebAudio(url: string): WebSound {
  const none: WebSound = { unlock: () => false, stop: () => {}, due: () => {}, cancel: () => {} };
  const Ctx: typeof AudioContext | undefined =
    window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctx) return none;
  let ctx: AudioContext;
  try {
    ctx = new Ctx();
  } catch {
    return none;
  }
  const gain = ctx.createGain();
  gain.gain.value = 0.85;
  gain.connect(ctx.destination);

  let buffer: AudioBuffer | undefined;
  let due = false;
  let playing = false;
  let stopped = false;
  let held = false; // the browser held sound back and no touch has released it yet

  const play = () => {
    if (!buffer || !due || playing || stopped) return;
    if (ctx.state !== 'running') {
      held = true;
      ctx.resume().then(play, () => {}); // resolves at once where sound is allowed
      return;
    }
    playing = true;
    held = false;
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(gain);
    src.onended = () => void ctx.close().catch(() => {});
    src.start();
  };

  fetch(url)
    .then((r) => r.arrayBuffer())
    .then((data) => ctx.decodeAudioData(data))
    .then((decoded) => {
      buffer = decoded;
      play();
    })
    .catch(() => {
      /* No sound file: the intro plays silent. */
    });

  return {
    due: () => {
      due = true;
      held = true; // until it really starts, a touch may release it
      play();
    },
    cancel: () => {
      stopped = true;
      void ctx.close().catch(() => {});
    },
    unlock: () => {
      if (!held || playing || stopped) return false;
      ctx.resume().then(play, () => {});
      return true;
    },
    stop: (fadeMs) => {
      stopped = true;
      if (!playing) {
        void ctx.close().catch(() => {});
        return;
      }
      gain.gain.setTargetAtTime(0, ctx.currentTime, fadeMs / 4000);
      window.setTimeout(() => void ctx.close().catch(() => {}), fadeMs + 100);
    },
  };
}
