import type { ReactNode } from 'react';

/** The pill switch between a few views of the same screen (Directory / Groups,
 *  Live / Movements / Register, 2x2 / 3x3 / 4x4). A panel-coloured track; the
 *  chosen option is a white raised pill.
 *
 *    options   { value, label, badge?, title? } - badge is a small amber count
 *    value     the chosen option's value
 *    onChange  called with the clicked option's value
 *    size      'md' (default, 7px 16px) or 'sm' (5px 12px, for camera grids)
 *    label     accessible name of the group
 *    tabs      true when the options switch a tab panel (role tablist / tab) */
export interface SegmentedOption<V extends string | number> {
  value: V;
  label: ReactNode;
  badge?: ReactNode;
  title?: string;
}

export function Segmented<V extends string | number>({
  options, value, onChange, size = 'md', label, tabs,
}: {
  options: SegmentedOption<V>[];
  value: V;
  onChange: (value: V) => void;
  size?: 'md' | 'sm';
  label?: string;
  tabs?: boolean;
}) {
  return (
    <div
      className={`v2-seg v2-seg--${size}`}
      role={tabs ? 'tablist' : 'group'}
      aria-label={label}
    >
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={String(o.value)}
            type="button"
            className={on ? 'v2-seg__btn v2-seg__btn--on' : 'v2-seg__btn'}
            title={o.title}
            role={tabs ? 'tab' : undefined}
            aria-selected={tabs ? on : undefined}
            aria-pressed={tabs ? undefined : on}
            onClick={() => onChange(o.value)}
          >
            {o.label}
            {o.badge !== undefined && o.badge !== null && o.badge !== '' && (
              <span className="v2-seg__badge">{o.badge}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
