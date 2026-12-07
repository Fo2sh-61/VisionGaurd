import { useCallback, useEffect, useRef, useState } from 'react';
import type { CSSProperties, PointerEvent as ReactPointerEvent, RefObject } from 'react';
import { useT } from '@/app/LanguageContext';
import type { PictureRect } from '@/services/frame';
import {
  ZOOM_DOUBLE,
  ZOOM_MAX,
  ZOOM_NONE,
  ZOOM_STEP,
  centreOn,
  isZoomed,
  panBy,
  visiblePart,
  wheelFactor,
  zoomAt,
  type ZoomView,
} from '@/services/zoom';

/** Digital zoom and pan on an opened camera view (CameraFrame's `zoom`).
 *
 *  Wheel zooms toward the pointer, a double-click (or double-tap) goes to
 *  2.5x and back, the buttons and the + / - keys step, 0 resets, and a drag
 *  slides the picture once it is zoomed. Two fingers pinch. All of it is the
 *  browser drawing the picture it already has bigger: the engine is asked for
 *  nothing extra. The arithmetic is in services/zoom.ts. */

/** How far a press may wander and still be a click, not a drag. */
const DRAG_SLOP_PX = 5;
/** Two taps this close in time and place are a double-tap. */
const DOUBLE_TAP_MS = 300;
const DOUBLE_TAP_PX = 30;

/** Elements the zoom controls own. A press there is a button press, never the
 *  start of a pan. */
const UI_ATTR = 'data-zoom-ui';

function isOwnUi(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest(`[${UI_ATTR}]`) !== null;
}

/** A key typed into a field is text, not a zoom. */
function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
}

export interface ZoomPan {
  view: ZoomView;
  zoomed: boolean;
  /** True while a drag is moving the picture, for the cursor. */
  dragging: boolean;
  zoomIn: () => void;
  zoomOut: () => void;
  reset: () => void;
  jump: (cx: number, cy: number) => void;
}

/** The zoom state of one frame, and every gesture that changes it.
 *
 *  `base` is where the unzoomed picture sits inside the frame (pictureRect).
 *  `resetKey` changing - another camera - puts the view back to the whole
 *  picture. With `enabled` false nothing is listened to and the view stays
 *  whole, so a frame that did not ask for zoom behaves exactly as before. */
export function useZoomPan(
  frameRef: RefObject<HTMLElement | null>,
  base: PictureRect,
  enabled: boolean,
  resetKey: string,
): ZoomPan {
  const [view, setView] = useState<ZoomView>(ZOOM_NONE);
  const [dragging, setDragging] = useState(false);

  // The handlers below are attached once and read the latest of these.
  const latest = useRef({ view, base });
  latest.current = { view, base };

  const apply = useCallback((next: (now: ZoomView, base: PictureRect) => ZoomView) => {
    const { view: now, base: b } = latest.current;
    const updated = next(now, b);
    latest.current.view = updated;
    setView(updated);
  }, []);

  // Another camera, or zoom switched off: start from the whole picture.
  useEffect(() => {
    latest.current.view = ZOOM_NONE;
    setView(ZOOM_NONE);
  }, [resetKey, enabled]);

  const middle = (b: PictureRect) => [b.left + b.width / 2, b.top + b.height / 2] as const;
  const zoomIn = useCallback(
    () => apply((v, b) => zoomAt(b, v, v.zoom * ZOOM_STEP, ...middle(b))),
    [apply],
  );
  const zoomOut = useCallback(
    () => apply((v, b) => zoomAt(b, v, v.zoom / ZOOM_STEP, ...middle(b))),
    [apply],
  );
  const reset = useCallback(() => apply(() => ZOOM_NONE), [apply]);
  const jump = useCallback((cx: number, cy: number) => apply((v) => centreOn(v, cx, cy)), [apply]);

  // Keys: + / - step, 0 resets. Not while typing, and not with Ctrl or Cmd,
  // which is the browser's own page zoom and stays the browser's.
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
      if (e.key === '+' || e.key === '=') zoomIn();
      else if (e.key === '-' || e.key === '_') zoomOut();
      else if (e.key === '0') reset();
      else return;
      e.preventDefault();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [enabled, zoomIn, zoomOut, reset]);

  // Pointer, wheel and touch, attached natively: a wheel or touch listener
  // that can cancel the page's own scroll has to be non-passive, which React's
  // are not.
  useEffect(() => {
    const element = frameRef.current;
    if (!enabled || !element) return;

    const local = (clientX: number, clientY: number) => {
      const box = element.getBoundingClientRect();
      return [clientX - box.left, clientY - box.top] as const;
    };

    // A press that turned into a drag must not also count as a click on
    // whatever is underneath.
    let swallowClick = false;
    let lastTouchEnd = 0;

    // --- wheel ---------------------------------------------------------
    const onWheel = (e: WheelEvent) => {
      if (isOwnUi(e.target)) return;
      // Scrolling out of a picture that is already whole is the page's.
      if (e.deltaY > 0 && !isZoomed(latest.current.view)) return;
      e.preventDefault();
      const [x, y] = local(e.clientX, e.clientY);
      apply((v, b) => zoomAt(b, v, v.zoom * wheelFactor(e.deltaY, e.deltaMode), x, y));
    };

    // --- double-click: 2.5x at the pointer, and back -------------------
    const toggleAt = (x: number, y: number) =>
      apply((v, b) => (isZoomed(v) ? ZOOM_NONE : zoomAt(b, v, ZOOM_DOUBLE, x, y)));
    const onDoubleClick = (e: MouseEvent) => {
      if (isOwnUi(e.target)) return;
      // A double-tap was already handled by the touch code below.
      if (performance.now() - lastTouchEnd < 800) return;
      e.preventDefault();
      const [x, y] = local(e.clientX, e.clientY);
      toggleAt(x, y);
    };

    // --- mouse and pen: drag to pan ------------------------------------
    // Touch is handled with touch events below, so a pinch can stop the
    // page scrolling.
    let press: { id: number; x: number; y: number; lastX: number; lastY: number; moved: boolean } | null = null;
    const onPointerDown = (e: PointerEvent) => {
      if (e.pointerType === 'touch' || e.button !== 0 || isOwnUi(e.target)) return;
      press = { id: e.pointerId, x: e.clientX, y: e.clientY, lastX: e.clientX, lastY: e.clientY, moved: false };
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!press || e.pointerId !== press.id) return;
      if (!press.moved) {
        if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < DRAG_SLOP_PX) return;
        if (!isZoomed(latest.current.view)) return;
        press.moved = true;
        setDragging(true);
        element.setPointerCapture?.(e.pointerId);
      }
      const dx = e.clientX - press.lastX;
      const dy = e.clientY - press.lastY;
      press.lastX = e.clientX;
      press.lastY = e.clientY;
      apply((v, b) => panBy(b, v, dx, dy));
    };
    const onPointerEnd = (e: PointerEvent) => {
      if (!press || e.pointerId !== press.id) return;
      if (press.moved) swallowClick = true;
      press = null;
      setDragging(false);
    };
    const onClickCapture = (e: MouseEvent) => {
      if (!swallowClick) return;
      swallowClick = false;
      e.stopPropagation();
      e.preventDefault();
    };

    // --- touch: one finger pans when zoomed, two pinch ------------------
    let touch: {
      x: number;
      y: number;
      dist: number;
      moved: boolean;
    } | null = null;
    let lastTap = { at: 0, x: 0, y: 0 };
    const touchState = (e: TouchEvent) => {
      const [a, b] = [e.touches[0], e.touches[1]];
      if (b) {
        const [x, y] = local((a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2);
        return { x, y, dist: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) };
      }
      const [x, y] = local(a.clientX, a.clientY);
      return { x, y, dist: 0 };
    };
    const onTouchStart = (e: TouchEvent) => {
      if (isOwnUi(e.target) || e.touches.length === 0) return;
      // A second finger makes it a pinch, which is never a tap.
      touch = { ...touchState(e), moved: e.touches.length > 1 };
    };
    const onTouchMove = (e: TouchEvent) => {
      if (!touch || e.touches.length === 0) return;
      const now = touchState(e);
      const pinching = e.touches.length >= 2 && touch.dist > 0 && now.dist > 0;
      const panning = e.touches.length === 1 && isZoomed(latest.current.view);
      // Unzoomed, one finger is the page's to scroll.
      if (!pinching && !panning) {
        touch = { ...now, moved: touch.moved };
        return;
      }
      if (e.cancelable) e.preventDefault();
      const prev = touch;
      if (!prev.moved && Math.hypot(now.x - prev.x, now.y - prev.y) < DRAG_SLOP_PX && !pinching) return;
      apply((v, b) => {
        let next = pinching ? zoomAt(b, v, v.zoom * (now.dist / prev.dist), prev.x, prev.y) : v;
        next = panBy(b, next, now.x - prev.x, now.y - prev.y);
        return next;
      });
      touch = { ...now, moved: true };
    };
    const onTouchEnd = (e: TouchEvent) => {
      lastTouchEnd = performance.now();
      if (e.touches.length > 0) {
        // One finger lifted from a pinch: carry on from the one left.
        touch = { ...touchState(e), moved: true };
        return;
      }
      const ended = touch;
      touch = null;
      if (!ended) return;
      if (ended.moved) {
        swallowClick = true;
        // A click is only sent for a tap; nothing will clear the flag otherwise.
        setTimeout(() => (swallowClick = false), 400);
        return;
      }
      const t = e.changedTouches[0];
      if (!t || isOwnUi(e.target)) return;
      const [x, y] = local(t.clientX, t.clientY);
      const at = performance.now();
      if (at - lastTap.at < DOUBLE_TAP_MS && Math.hypot(x - lastTap.x, y - lastTap.y) < DOUBLE_TAP_PX) {
        lastTap = { at: 0, x: 0, y: 0 };
        if (e.cancelable) e.preventDefault();
        toggleAt(x, y);
      } else {
        lastTap = { at, x, y };
      }
    };

    element.addEventListener('wheel', onWheel, { passive: false });
    element.addEventListener('dblclick', onDoubleClick);
    element.addEventListener('pointerdown', onPointerDown);
    element.addEventListener('pointermove', onPointerMove);
    element.addEventListener('pointerup', onPointerEnd);
    element.addEventListener('pointercancel', onPointerEnd);
    element.addEventListener('click', onClickCapture, true);
    element.addEventListener('touchstart', onTouchStart, { passive: true });
    element.addEventListener('touchmove', onTouchMove, { passive: false });
    element.addEventListener('touchend', onTouchEnd, { passive: false });
    element.addEventListener('touchcancel', onTouchEnd, { passive: false });
    return () => {
      element.removeEventListener('wheel', onWheel);
      element.removeEventListener('dblclick', onDoubleClick);
      element.removeEventListener('pointerdown', onPointerDown);
      element.removeEventListener('pointermove', onPointerMove);
      element.removeEventListener('pointerup', onPointerEnd);
      element.removeEventListener('pointercancel', onPointerEnd);
      element.removeEventListener('click', onClickCapture, true);
      element.removeEventListener('touchstart', onTouchStart);
      element.removeEventListener('touchmove', onTouchMove);
      element.removeEventListener('touchend', onTouchEnd);
      element.removeEventListener('touchcancel', onTouchEnd);
      setDragging(false);
    };
  }, [enabled, frameRef, apply]);

  return { view, zoomed: isZoomed(view), dragging, zoomIn, zoomOut, reset, jump };
}

const PANEL: CSSProperties = {
  position: 'absolute',
  zIndex: 2,
  background: 'rgba(10, 14, 12, 0.62)',
  border: '1px solid rgba(255, 255, 255, 0.14)',
  borderRadius: 10,
  color: '#e6ece8',
  boxShadow: '0 2px 10px rgba(0, 0, 0, 0.35)',
};

const BUTTON: CSSProperties = {
  width: 30,
  height: 30,
  border: 0,
  borderRadius: 7,
  background: 'transparent',
  color: 'inherit',
  cursor: 'pointer',
  font: 'inherit',
  fontSize: 18,
  fontWeight: 700,
  lineHeight: 1,
  display: 'grid',
  placeItems: 'center',
  padding: 0,
};

/** The − / zoom / + / reset bar, top right of the picture. `top` moves it
 *  below the frame's clock when the clock is shown. */
export function ZoomBar({ zoom, top, right }: { zoom: ZoomPan; top: number; right: number }) {
  const t = useT();
  const level = zoom.view.zoom;
  return (
    <div
      className="camzoom__bar"
      {...{ [UI_ATTR]: '' }}
      dir="ltr"
      style={{ ...PANEL, top, right, display: 'flex', alignItems: 'center', gap: 2, padding: 3 }}
    >
      <button
        type="button"
        style={{ ...BUTTON, opacity: zoom.zoomed ? 1 : 0.45 }}
        onClick={zoom.zoomOut}
        disabled={!zoom.zoomed}
        title={t('v2.scene.zoomOut')}
        aria-label={t('v2.scene.zoomOut')}
      >
        −
      </button>
      <span
        aria-live="polite"
        style={{ minWidth: 38, textAlign: 'center', fontSize: 12, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}
      >
        {level < 1.01 ? '1×' : `${level.toFixed(1)}×`}
      </span>
      <button
        type="button"
        style={{ ...BUTTON, opacity: level < ZOOM_MAX - 0.01 ? 1 : 0.45 }}
        onClick={zoom.zoomIn}
        disabled={level >= ZOOM_MAX - 0.01}
        title={t('v2.scene.zoomIn')}
        aria-label={t('v2.scene.zoomIn')}
      >
        +
      </button>
      {zoom.zoomed && (
        <button
          type="button"
          style={{ ...BUTTON, width: 'auto', padding: '0 8px', fontSize: 12 }}
          onClick={zoom.reset}
          title={t('v2.scene.zoomReset')}
        >
          {t('v2.scene.zoomReset')}
        </button>
      )}
    </div>
  );
}

/** How often the mini-map copies the picture it shows. It is a thumbnail for
 *  finding your place, not a second live view. */
const MAP_REDRAW_MS = 500;

/** The whole picture, small, with the part on screen outlined. A click or a
 *  drag on it moves the view there. Drawn from the picture already on screen
 *  (`getImage`), never from a second request to the camera. */
export function ZoomMap({
  zoom,
  base,
  frameWidth,
  frameHeight,
  aspect,
  getImage,
  left,
  bottom,
}: {
  zoom: ZoomPan;
  base: PictureRect;
  frameWidth: number;
  frameHeight: number;
  aspect: number;
  getImage: () => HTMLImageElement | null;
  left: number;
  bottom: number;
}) {
  const t = useT();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const width = 132;
  const height = Math.round(width / aspect);

  useEffect(() => {
    const draw = () => {
      const canvas = canvasRef.current;
      const img = getImage();
      const ctx = canvas?.getContext('2d');
      if (!canvas || !ctx) return;
      ctx.fillStyle = '#141b18';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      if (img && img.complete && img.naturalWidth > 0) {
        try {
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        } catch {
          // A picture that cannot be copied leaves the map plain; the box
          // still says where you are.
        }
      }
    };
    draw();
    const timer = setInterval(draw, MAP_REDRAW_MS);
    return () => clearInterval(timer);
  }, [getImage, width, height]);

  const seen = visiblePart(base, zoom.view, frameWidth, frameHeight);

  const moveTo = (e: ReactPointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    zoom.jump((e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height);
  };

  return (
    <div
      className="camzoom__map"
      {...{ [UI_ATTR]: '' }}
      dir="ltr"
      role="presentation"
      title={t('v2.scene.zoomMap')}
      style={{ ...PANEL, left, bottom, padding: 3, cursor: 'pointer', touchAction: 'none' }}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture?.(e.pointerId);
        moveTo(e);
      }}
      onPointerMove={(e) => {
        if (e.buttons & 1 || e.pointerType === 'touch') {
          if (e.currentTarget.hasPointerCapture?.(e.pointerId)) moveTo(e);
        }
      }}
    >
      <div style={{ position: 'relative', width, height }}>
        <canvas
          ref={canvasRef}
          width={width}
          height={height}
          style={{ display: 'block', width, height, borderRadius: 6, opacity: 0.85 }}
        />
        <div
          style={{
            position: 'absolute',
            left: `${seen.x * 100}%`,
            top: `${seen.y * 100}%`,
            width: `${seen.w * 100}%`,
            height: `${seen.h * 100}%`,
            border: '2px solid #fff',
            borderRadius: 3,
            boxShadow: '0 0 0 1px rgba(0, 0, 0, 0.6)',
            pointerEvents: 'none',
          }}
        />
      </div>
    </div>
  );
}
