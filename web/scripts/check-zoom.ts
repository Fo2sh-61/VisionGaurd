/** Checks for services/zoom.ts — the digital zoom on an opened camera view.
 *
 *  Run with `npm run check:zoom`.
 *
 *  What matters most: a point of the picture stays under the pointer while
 *  zooming, a pan can never slide the picture off its place, and an overlay
 *  drawn against `zoomedRect` lands on the same pixel as the picture under it.
 *
 *  Same shape as check-api.ts: there is no test runner in this app yet. */

let pass = 0, fail = 0;
const near = (a: number, b: number) => Math.abs(a - b) < 1e-6;
const ok = (name: string, cond: boolean, detail = '') => {
  if (cond) { pass++; } else { fail++; console.log(`FAIL ${name}${detail ? `\n  ${detail}` : ''}`); }
};

const Z = await import('../src/services/zoom');

// A 16:9 picture letterboxed in a 1000 x 700 frame (pictureRect's output).
const base = { left: 0, top: 68.75, width: 1000, height: 562.5 };
const frameW = 1000, frameH = 700;

// ---- unzoomed is exactly the fitted picture --------------------------------
const none = Z.zoomedRect(base, Z.ZOOM_NONE);
ok('1x draws the picture where it always was', JSON.stringify(none) === JSON.stringify(base));
ok('1x is not zoomed', !Z.isZoomed(Z.ZOOM_NONE));

// ---- zoom keeps the point under the pointer -------------------------------
const fractionAt = (v: ReturnType<typeof Z.clampView>, x: number, y: number) => {
  const r = Z.zoomedRect(base, v);
  return [(x - r.left) / r.width, (y - r.top) / r.height];
};
{
  const x = 700, y = 300;
  const before = fractionAt(Z.ZOOM_NONE, x, y);
  const v = Z.zoomAt(base, Z.ZOOM_NONE, 2.5, x, y);
  const after = fractionAt(v, x, y);
  ok('zoom 2.5x is 2.5x', near(v.zoom, 2.5));
  ok('the point under the pointer stays under it', near(before[0], after[0]) && near(before[1], after[1]),
    `${before} -> ${after}`);
  // ...and again from an already zoomed view.
  const v2 = Z.zoomAt(base, v, 4, 300, 500);
  const b2 = fractionAt(v, 300, 500), a2 = fractionAt(v2, 300, 500);
  ok('and from an already zoomed view', near(b2[0], a2[0]) && near(b2[1], a2[1]), `${b2} -> ${a2}`);
}

// ---- limits ---------------------------------------------------------------
ok('never past 8x', Z.zoomAt(base, Z.ZOOM_NONE, 50, 500, 350).zoom === Z.ZOOM_MAX);
ok('never under 1x, and 1x is centred', JSON.stringify(Z.zoomAt(base, { zoom: 3, cx: 0.2, cy: 0.8 }, 0.2, 10, 10)) === JSON.stringify(Z.ZOOM_NONE));
ok('NaN is read as whole', JSON.stringify(Z.clampView({ zoom: NaN, cx: NaN, cy: NaN })) === JSON.stringify(Z.ZOOM_NONE));

// ---- a pan cannot leave an empty frame ----------------------------------------
{
  const v = Z.zoomAt(base, Z.ZOOM_NONE, 2, 500, 350);
  const far = Z.panBy(base, v, 100000, -100000);
  const r = Z.zoomedRect(base, far);
  ok('dragged right as far as it goes, the left edge stops at the fitted edge', near(r.left, base.left));
  ok('dragged up as far as it goes, the bottom edge stops at the fitted edge',
    near(r.top + r.height, base.top + base.height));
  const moved = Z.panBy(base, v, -40, 25);
  const r0 = Z.zoomedRect(base, v), r1 = Z.zoomedRect(base, moved);
  ok('a small drag moves the picture by exactly the drag', near(r1.left - r0.left, -40) && near(r1.top - r0.top, 25));
  ok('panning at 1x does nothing', JSON.stringify(Z.panBy(base, Z.ZOOM_NONE, 50, 50)) === JSON.stringify(Z.ZOOM_NONE));
}

// ---- an overlay drawn against the zoomed rect sits on the same pixel ---------
{
  const v = Z.zoomAt(base, Z.ZOOM_NONE, 3, 640, 210);
  const r = Z.zoomedRect(base, v);
  // A box at 40% / 30% of the picture: where the zoomed picture puts that point
  // must equal 3x its distance from the zoom anchor's picture point.
  const px = r.left + 0.4 * r.width, py = r.top + 0.3 * r.height;
  const unzoomedPx = base.left + 0.4 * base.width, unzoomedPy = base.top + 0.3 * base.height;
  ok('a box scales about the anchor, by the zoom', near(px - 640, 3 * (unzoomedPx - 640)) && near(py - 210, 3 * (unzoomedPy - 210)));
}

// ---- the mini-map box -----------------------------------------------------
{
  const whole = Z.visiblePart(base, Z.ZOOM_NONE, frameW, frameH);
  ok('1x: the whole picture is visible', near(whole.x, 0) && near(whole.y, 0) && near(whole.w, 1) && near(whole.h, 1));
  const v = Z.centreOn({ zoom: 4, cx: 0.5, cy: 0.5 }, 0.5, 0.5);
  const part = Z.visiblePart(base, v, frameW, frameH);
  ok('4x: a quarter of the width is visible', near(part.w, 0.25), JSON.stringify(part));
  ok('4x centred: the box is centred', near(part.x + part.w / 2, 0.5) && near(part.y + part.h / 2, 0.5));
  const corner = Z.centreOn(v, 0, 0);
  ok('the mini-map cannot centre past the corner', near(corner.cx, 1 / 8) && near(corner.cy, 1 / 8));
}

// ---- wheel ----------------------------------------------------------------
ok('wheel up zooms in', Z.wheelFactor(-100, 0) > 1);
ok('wheel down zooms out', Z.wheelFactor(100, 0) < 1);
ok('a huge wheel jump is capped', Z.wheelFactor(-100000, 0) === Z.wheelFactor(-200, 0));
ok('a line-mode wheel step is a real step', Z.wheelFactor(-3, 1) > 1.05);

console.log(`zoom: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
