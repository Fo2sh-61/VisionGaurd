/** A person's initials in a round chip: green on the chip colour. Sizes in the
 *  design are 28 (table rows), 34 (top bar) and 52 (detail panel head); any
 *  other size takes the lettering of the nearest one up.
 *
 *  `name` is a full name; the initials are its first letters, at most two.
 *  Pass `initials` to use ready-made ones (the account's own). Decorative: the
 *  name beside it is what is read aloud. */
export function initialsOf(name: string): string {
  return name.trim().split(/\s+/).filter(Boolean)
    .map((word) => Array.from(word)[0]).slice(0, 2).join('').toUpperCase();
}

export function Avatar({ name, initials, size = 28 }: {
  name?: string;
  initials?: string;
  size?: number;
}) {
  const text = initials ?? initialsOf(name ?? '');
  const font = size <= 28 ? 11 : size <= 34 ? 12.5 : 17;
  return (
    <span
      className="v2-avatar"
      aria-hidden="true"
      style={{ width: size, height: size, fontSize: font }}
    >
      {text}
    </span>
  );
}
