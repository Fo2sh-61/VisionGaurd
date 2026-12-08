import { useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { forgetEmail, matchEmails, recentEmails } from '@/app/recentEmails';
import { useLanguage } from '@/app/LanguageContext';

/** The sign-in email box with a drop-down of emails used on this device.
 *
 *  Opens when the box is focused, narrows as you type, arrow keys and Enter
 *  pick, Escape closes, and each row has an x to forget that address. The
 *  phone's or browser's own saved logins keep working alongside it.
 *  Identical copy in the phone app (`mobile/src/components/EmailInput.tsx`). */
export function EmailInput({
  value,
  onChange,
  autoComplete,
  className,
}: {
  value: string;
  onChange: (email: string) => void;
  autoComplete: string;
  className?: string;
}) {
  const { t } = useLanguage();
  const [list, setList] = useState(recentEmails);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const closeTimer = useRef<number | undefined>(undefined);

  const shown = useMemo(() => matchEmails(value, list), [value, list]);
  const visible = open && shown.length > 0;

  function pick(email: string) {
    onChange(email);
    setOpen(false);
    setActive(-1);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (!visible) {
      if (e.key === 'ArrowDown' && shown.length) setOpen(true);
      return;
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (i + 1) % shown.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (i <= 0 ? shown.length - 1 : i - 1));
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      pick(shown[active]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  }

  return (
    <div style={{ position: 'relative' }}>
      <input
        className={className}
        type="email"
        dir="ltr"
        autoComplete={autoComplete}
        value={value}
        role="combobox"
        aria-expanded={visible}
        aria-autocomplete="list"
        aria-controls="vg-email-list"
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => {
          window.clearTimeout(closeTimer.current);
          setOpen(true);
        }}
        // Closing waits a beat so a tap on a suggestion lands first.
        onBlur={() => {
          closeTimer.current = window.setTimeout(() => setOpen(false), 150);
        }}
        onKeyDown={onKeyDown}
        style={{ width: '100%' }}
      />
      {visible && (
        <ul
          id="vg-email-list"
          role="listbox"
          aria-label={t('login.recentEmails')}
          style={{
            position: 'absolute', zIndex: 20, left: 0, right: 0, top: 'calc(100% + 4px)',
            margin: 0, padding: 4, listStyle: 'none', borderRadius: 10,
            background: 'var(--card, var(--bg))',
            border: '1px solid var(--line, rgba(127,127,127,.25))',
            boxShadow: '0 10px 28px rgba(0,0,0,.18)',
            maxHeight: 240, overflowY: 'auto',
          }}
        >
          {shown.map((email, i) => (
            <li
              key={email}
              role="option"
              aria-selected={i === active}
              // mousedown, not click: the box keeps focus, so the list stays put
              onMouseDown={(e) => {
                e.preventDefault();
                pick(email);
              }}
              onMouseEnter={() => setActive(i)}
              style={{
                display: 'flex', alignItems: 'center', gap: 8, padding: '9px 10px',
                borderRadius: 7, cursor: 'pointer', direction: 'ltr', fontSize: 14,
                background: i === active ? 'var(--hover, rgba(127,127,127,.14))' : 'transparent',
              }}
            >
              <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {email}
              </span>
              <button
                type="button"
                aria-label={t('login.forgetEmail', { email })}
                title={t('login.forgetEmail', { email })}
                onMouseDown={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  forgetEmail(email);
                  setList(recentEmails());
                  setActive(-1);
                }}
                style={{
                  border: 0, background: 'transparent', color: 'inherit', opacity: 0.55,
                  cursor: 'pointer', fontSize: 16, lineHeight: 1, padding: '2px 6px',
                }}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
