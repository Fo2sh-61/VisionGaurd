import type { ReactNode } from 'react';

/** The row of filter chips above a list, on a phone (spec 030; the console's
 *  `components/v2/FilterChips.tsx`, same props). The chips scroll sideways
 *  in one line, edge to edge (the design's chip row); `children` (a search
 *  box) go on their own line under them.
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
    <div className="pfilters">
      <div className="pfchips" role="group" aria-label={label}>
        {options?.map((o) => {
          const on = o.value === value;
          const cls = on ? (o.tone === 'bad' ? 'pfchip pfchip--bad' : 'pfchip pfchip--on') : 'pfchip';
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
                <span className="pfchip__count">{o.count}</span>
              )}
            </button>
          );
        })}
        {removable && (
          <button
            type="button"
            className="pfchip pfchip--removable"
            title={removable.title}
            onClick={removable.onRemove}
          >
            {removable.label} <span aria-hidden="true">×</span>
          </button>
        )}
      </div>
      {children}
    </div>
  );
}
