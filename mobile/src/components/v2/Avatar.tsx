/** A person's initials in a round chip (spec 030; the console's
 *  `components/v2/Avatar.tsx`). Decorative: the name beside it is what is
 *  read aloud. */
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
    <span className="pav" aria-hidden="true" style={{ width: size, height: size, fontSize: font }}>
      {text}
    </span>
  );
}
