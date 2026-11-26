/** The words for "this picture is moving", said honestly (spec 020, T034b).
 *
 *  A page that draws its own LIVE wording asks here. Not paired: the page's
 *  ordinary words, unchanged. Paired (the picture comes through the relay):
 *  a tile never claims LIVE, because it refreshes every few seconds; the
 *  enlarged view says "Live, reduced", because it really is moving, at a
 *  smaller size and a lower rate. Nothing is measured here; `CameraFrame`
 *  shows the measured pace. */

import type { MessageKey } from '@/i18n';
import { isPaired } from './relay';

type Say = (key: MessageKey) => string;

/** The small status beside a tile: "Live", or "Reduced picture" through the relay. */
export const liveStatus = (t: Say): string =>
  isPaired() ? t('v2.remote.pictureReduced') : t('v2.scene.live');

/** The chip on an enlarged view: "LIVE", or "Live, reduced" through the relay. */
export const liveBadge = (t: Say, key: MessageKey = 'v2.scene.liveBadge'): string =>
  isPaired() ? t('v2.remote.liveReduced') : t(key);

/** The line under an enlarged view: says the size and rate are reduced when relayed. */
export const liveViewNote = (t: Say): string =>
  isPaired() ? t('v2.remote.viewReducedNote') : t('v2.scene.liveView');
