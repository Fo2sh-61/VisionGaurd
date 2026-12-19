/** Digital zoom on a camera picture: the arithmetic, with no React in it.
 *
 *  Nothing here asks the camera for anything. The picture the browser already
 *  has is drawn bigger and slid around, so a zoomed view costs the engine
 *  exactly what an unzoomed one does. It cannot show detail the camera did not
 *  send; it only makes what it did send easier to see.
 *
 *  A view is three numbers: how far in (`zoom`, 1 = the whole picture) and
 *  which point of the picture sits in the middle of where the picture used to
 *  be (`cx`, `cy`, fractions of the picture). Every overlay is a fraction of
 *  the picture too, so drawing them against `zoomedRect` keeps each box on the
 *  person it belongs to at any zoom (frame.ts explains why that matters).
 *
 *  Shared byte-for-byte with mobile/ (tools/check_parity.py). Checked by
 *  `npm run check:zoom`. */

import type { PictureRect } from './frame';

/** All the way out: the whole picture, as before zoom existed. */
export const ZOOM_MIN = 1;
/** All the way in. Past this a camera picture is mostly blur. */
export const ZOOM_MAX = 8;
/** Where a double-click or double-tap goes. */
export const ZOOM_DOUBLE = 2.5;
/** One press of a button or of + / -. */
export const ZOOM_STEP = 1.5;

export interface ZoomView {
  zoom: number;
  /** The point of the picture at the middle of the unzoomed picture's place,
   *  as a fraction of its width (0 left, 1 right). */
  cx: number;
  /** The same, down the picture's height. */
  cy: number;
}

export const ZOOM_NONE: ZoomView = { zoom: 1, cx: 0.5, cy: 0.5 };

const clamp = (value: number, low: number, high: number) =>
  Math.min(high, Math.max(low, value));

/** Whether a view is zoomed in at all. A hair over 1 still counts as out, so
 *  a pinch that ends at 1.004 does not leave a reset button behind. */
export function isZoomed(view: ZoomView): boolean {
  return view.zoom > 1.01;
}

/** The view made legal: zoom within its limits, and the centre kept where the
 *  picture still covers all of its unzoomed place, so a pan can never drag the
 *  picture away and leave an empty frame. All the way out is always the plain
 *  view, centred. */
export function clampView(view: ZoomView): ZoomView {
  const zoom = clamp(Number.isFinite(view.zoom) ? view.zoom : 1, ZOOM_MIN, ZOOM_MAX);
  if (zoom <= 1.01) return ZOOM_NONE;
  const half = 1 / (2 * zoom);
  return {
    zoom,
    cx: clamp(Number.isFinite(view.cx) ? view.cx : 0.5, half, 1 - half),
    cy: clamp(Number.isFinite(view.cy) ? view.cy : 0.5, half, 1 - half),
  };
}

/** Where the whole picture is drawn at this view, in the same pixels as
 *  `base` (the unzoomed picture inside its frame, from `pictureRect`). Mostly
 *  outside the frame when zoomed in; the frame clips it. */
export function zoomedRect(base: PictureRect, view: ZoomView): PictureRect {
  const width = base.width * view.zoom;
  const height = base.height * view.zoom;
  return {
    left: base.left + base.width / 2 - view.cx * width,
    top: base.top + base.height / 2 - view.cy * height,
    width,
    height,
  };
}

/** Zoom to `zoom`, keeping the picture's point under `(x, y)` (frame pixels)
 *  exactly where it is: the pointer, the middle of a pinch, or the middle of
 *  the frame for a button. */
export function zoomAt(
  base: PictureRect,
  view: ZoomView,
  zoom: number,
  x: number,
  y: number,
): ZoomView {
  if (base.width <= 0 || base.height <= 0) return view;
  const target = clamp(zoom, ZOOM_MIN, ZOOM_MAX);
  const now = zoomedRect(base, view);
  // The picture fraction under the anchor now...
  const u = (x - now.left) / now.width;
  const v = (y - now.top) / now.height;
  // ...and the centre that puts the same fraction under it at the new zoom.
  const width = base.width * target;
  const height = base.height * target;
  const left = x - u * width;
  const top = y - v * height;
  return clampView({
    zoom: target,
    cx: (base.left + base.width / 2 - left) / width,
    cy: (base.top + base.height / 2 - top) / height,
  });
}

/** Slide the picture by `(dx, dy)` frame pixels, the way a drag moves it. */
export function panBy(base: PictureRect, view: ZoomView, dx: number, dy: number): ZoomView {
  if (base.width <= 0 || base.height <= 0) return view;
  return clampView({
    zoom: view.zoom,
    cx: view.cx - dx / (base.width * view.zoom),
    cy: view.cy - dy / (base.height * view.zoom),
  });
}

/** Put the picture's point `(cx, cy)` (fractions) in the middle, as a click on
 *  the mini-map does. Clamped like any other move. */
export function centreOn(view: ZoomView, cx: number, cy: number): ZoomView {
  return clampView({ zoom: view.zoom, cx, cy });
}

/** The part of the picture that can be seen through a frame `frameWidth` x
 *  `frameHeight`, as fractions of the picture: the box on the mini-map. */
export function visiblePart(
  base: PictureRect,
  view: ZoomView,
  frameWidth: number,
  frameHeight: number,
): { x: number; y: number; w: number; h: number } {
  const rect = zoomedRect(base, view);
  if (rect.width <= 0 || rect.height <= 0) return { x: 0, y: 0, w: 1, h: 1 };
  const x0 = clamp(-rect.left / rect.width, 0, 1);
  const y0 = clamp(-rect.top / rect.height, 0, 1);
  const x1 = clamp((frameWidth - rect.left) / rect.width, 0, 1);
  const y1 = clamp((frameHeight - rect.top) / rect.height, 0, 1);
  return { x: x0, y: y0, w: Math.max(0, x1 - x0), h: Math.max(0, y1 - y0) };
}

/** How much one wheel event zooms. Trackpads send many small deltas and mice
 *  a few large ones; both come out as a smooth, proportional step. */
export function wheelFactor(deltaY: number, deltaMode: number): number {
  const pixels = deltaMode === 1 ? deltaY * 16 : deltaMode === 2 ? deltaY * 400 : deltaY;
  return Math.exp(-clamp(pixels, -200, 200) * 0.0018);
}
