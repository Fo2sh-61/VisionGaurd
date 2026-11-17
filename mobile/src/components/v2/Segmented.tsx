import type { ReactNode } from 'react';

/** The pill switch between a few views of one screen, on a phone (spec 030;
 *  the console's `components/v2/Segmented.tsx`, same props). The options share
 *  the row equally; a long set scrolls sideways rather than wrapping.
 *
 *    options   { value, label, badge?, title? } - badge is a small amber count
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
      className={`psegm psegm--${size}`}
      role={tabs ? 'tablist' : 'group'}
      aria-label={label}
    >
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={String(o.value)}
            type="button"
            className={on ? 'psegm__btn psegm__btn--on' : 'psegm__btn'}
            title={o.title}
            role={tabs ? 'tab' : undefined}
            aria-selected={tabs ? on : undefined}
            aria-pressed={tabs ? undefined : on}
            onClick={() => onChange(o.value)}
          >
            {o.label}
            {o.badge !== undefined && o.badge !== null && o.badge !== '' && (
              <span className="psegm__badge">{o.badge}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
