export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="logo" aria-label="Twiggy Genie">
      <svg className="logo-mark" viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" rx="16" fill="var(--leaf-700)" />
        <path d="M32 12l4.6 11.4L48 28l-11.4 4.6L32 44l-4.6-11.4L16 28l11.4-4.6z" fill="var(--saffron)" />
        <circle cx="46" cy="46" r="4" fill="var(--saffron)" />
        <circle cx="19" cy="45" r="2.5" fill="var(--leaf-100)" />
      </svg>
      {!compact && (
        <span className="logo-text">
          Twiggy <em>Genie</em>
        </span>
      )}
    </span>
  );
}
