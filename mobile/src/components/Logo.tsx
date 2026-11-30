/** The VisionGuard mark: the owner's logo (public/logo.svg, installed from assets/brand by
 *  tools/install_brand_icons.py). The tile's rounded corners are part of the picture. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <img
      src={`${import.meta.env.BASE_URL}logo.svg`}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      style={{ display: 'block', flexShrink: 0 }}
    />
  );
}
