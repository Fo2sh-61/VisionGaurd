import type { Ruler, RulerMark } from '@/types';

export interface RulerRow { mark: { footY: number; height: number } | null; cm: string }

/** The two editor rows, Near first. The engine stores the marks far first
 *  (smaller footY), so they are put in the editor's order here: the person
 *  standing nearer the camera has the larger footY. */
export function startRows(ruler: Ruler | null): [RulerRow, RulerRow] {
  const m = [...(ruler?.marks ?? [])].sort((a, b) => b.footY - a.footY);
  const row = (x?: RulerMark): RulerRow => (
    x ? { mark: { footY: x.footY, height: x.height }, cm: String(x.cm) } : { mark: null, cm: '' });
  return [row(m[0]), row(m[1])];
}
