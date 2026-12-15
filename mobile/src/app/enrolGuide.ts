/** What the enrolment page decides, once for both apps (spec 030, slice 2).
 *
 *  Which kinds of person are offered, which groups can be filed in, how old a
 *  live preview may be before it stops counting, what the status line says and
 *  how a failed save is worded. The console and the phone draw the page
 *  differently; they must not disagree on any of this. Both apps hold this
 *  file byte-for-byte (`tools/check_parity.py`). */

import type { Translate } from '@/app/LanguageContext';
import type { MessageKey } from '@/i18n';
import { typeLabel } from '@/app/peopleView';
import type * as W from '@/services/wire';
import type { PersonType } from '@/types';

/** The console offers three kinds of person. `Student` and `Visitor` rows stay
 *  readable but are no longer enrolled (spec 038, slice 3). */
export const ENROL_TYPES: PersonType[] = ['Staff', 'Adult', 'Child'];

/** The phone enrols staff only: a child or an authorised adult needs the
 *  console's links and rooms, which the phone has no screen for. */
export const PHONE_ENROL_TYPES: PersonType[] = ['Staff'];

/** The engine's group that holds everyone; it is not a group to file anyone in. */
export const EVERYONE = 'Everyone';

/** How often the live view re-asks where the face is. Only runs while a
 *  session is open. */
export const PREVIEW_REFRESH_MS = 300;

/** A preview older than this is not a live picture, whatever it shows. A stale
 *  outline over a moving person would be the page claiming to see something it
 *  no longer does. */
export const PREVIEW_STALE_MS = 3_000;

/** A picture counts as live only when the engine says it saw one and it is
 *  recent. Offline, no timestamp or an old one all mean "no picture". */
export function previewIsFresh(preview: W.EnrolmentPreview | null, now: number): boolean {
  return !!preview && !preview.offline && !!preview.at
    && now - Date.parse(preview.at.utc) <= PREVIEW_STALE_MS;
}

/** What the operator needs to hear right now, bottom-right of the picture.
 *  What the camera can see comes first. Empty when there is nothing to say. */
export function previewStatus(
  t: Translate,
  hasSession: boolean,
  cameraUsable: boolean,
  preview: W.EnrolmentPreview | null,
  fresh: boolean,
): string {
  if (!hasSession || !cameraUsable) return '';
  const key = (k: string) => `v2.people.${k}` as MessageKey;
  if (preview === null) return t(key('looking'));
  if (!fresh) return preview.offline ? t(key('camNoPic')) : t(key('stale'));
  if (preview.faces.length === 0) return t(key('nobody'));
  if (preview.faces.length > 1) return t(key('manyFaces'), { count: preview.faces.length });
  return t(key('ready'));
}

/** The groups that can be filed in: every one but the engine's "Everyone". */
export function groupChoices(groups: { name: string }[]): string[] {
  return groups.map((g) => g.name).filter((n) => n !== EVERYONE);
}

/** "Staff · group · detail" under the person's name. */
export function enrolMeta(
  t: Translate,
  session: { type: PersonType; group?: string | null; detail?: string | null } | null,
): string {
  if (!session) return '';
  return [
    typeLabel(t, session.type),
    session.group,
    session.detail,
  ].filter(Boolean).join(' · ');
}

/** Why a save failed, in a sentence. The photos stay; the reason loses its
 *  trailing full stops so the sentence around it reads cleanly. */
export function saveFailedText(t: Translate, err: unknown): string {
  const reason = err instanceof Error ? err.message : t('enrol.somethingWentWrong');
  return t('v2.people.saveFailed', { reason: reason.replace(/[.\s]+$/, '') });
}
