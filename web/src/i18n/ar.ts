/** Arabic wording that a native speaker has read and approved.
 *
 *  Approved wording wins over the draft in `ar.draft.ts`. Since 6 December
 *  2026 drafts also show in release builds (the owner's decision), so this
 *  file records what has been read, not what may be shown.
 *
 *  Drafts live in `ar.draft.ts` and are reviewed in a development build, then
 *  moved here. Settings shows how many are left.
 *
 *  `Partial` on purpose — an incomplete file is the designed state during
 *  review, not an error. */

import type { MessageKey } from './keys';

export const ar: Partial<Record<MessageKey, string>> = {
  // Nothing approved yet. Move entries here from ar.draft.ts once read.
};
