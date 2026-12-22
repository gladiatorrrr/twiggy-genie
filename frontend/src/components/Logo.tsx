/** Twiggy's own mark: a twig with a leaf and a genie's sparkle, in chilli and turmeric. */
export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="logo" aria-label="Twiggy Genie">
      <svg className="logo-mark" viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" rx="18" fill="var(--brand)" />
        <path d="M20 46c8-4 14-12 18-24" stroke="#fff" strokeWidth="5" strokeLinecap="round" fill="none" />
        <path d="M30 33c-7 1-11-3-12-9 7-1 11 3 12 9z" fill="#fff" />
        <path d="M46 12l2.4 5.6L54 20l-5.6 2.4L46 28l-2.4-5.6L38 20l5.6-2.4z" fill="var(--turmeric)" />
      </svg>
      {!compact && (
        <span className="logo-text">
          Twiggy<em>Genie</em>
        </span>
      )}
    </span>
  );
}
