import type { ReactNode } from 'react';

/** The row of filter chips above a list (camera features with their counts,
 *  and the removable "Group: X x" chip on People).
 *
 *    options   { value, label, count?, tone? } - tone 'bad' draws that chip red
 *              when chosen (the "Offline" chip); the others turn solid green
 *    value     the chosen option's value
 *    onChange  called with the clicked option's value
 *    removable { label, onRemove, title? } - an outlined chip with a trailing
 *              x, drawn after the options; clicking it calls onRemove
 *    children  more controls on the same row (a search box)
 *
 *  A count is optional: pass it only when the engine knows it. */
export interface FilterChip<V extends string> {
  value: V;
  label: ReactNode;
  count?: ReactNode;
  tone?: 'bad';
}

export function FilterChips<V extends string>({
  options, value, onChange, removable, label, children,
}: {
  options?: FilterChip<V>[];
  value?: V;
  onChange?: (value: V) => void;
  removable?: { label: ReactNode; onRemove: () => void; title?: string };
  label?: string;
  children?: ReactNode;
}) {
  return (
    <div className="v2-chips" role="group" aria-label={label}>
      {options?.map((o) => {
        const on = o.value === value;
        const cls = on ? (o.tone === 'bad' ? 'v2-chip v2-chip--bad' : 'v2-chip v2-chip--on') : 'v2-chip';
        return (
          <button
            key={o.value}
            type="button"
            className={cls}
            aria-pressed={on}
            onClick={() => onChange?.(o.value)}
          >
            {o.label}
            {o.count !== undefined && o.count !== null && (
              <span className="v2-chip__count">{o.count}</span>
            )}
          </button>
        );
      })}
      {removable && (
        <button
          type="button"
          className="v2-chip v2-chip--removable"
          title={removable.title}
          onClick={removable.onRemove}
        >
          {removable.label} <span aria-hidden="true">×</span>
        </button>
      )}
      {children}
    </div>
  );
}
