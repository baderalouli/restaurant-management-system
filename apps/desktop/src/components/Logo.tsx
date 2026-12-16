/**
 * Logo Restaurant Manager : cloche (dôme) avec vapeur, sur carré arrondi
 * indigo — dans l'esprit du design ERP. SVG inline, aucun emoji.
 */
export function LogoMark({ className = 'h-10 w-10' }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} role="img" aria-label="Restaurant Manager">
      <defs>
        <linearGradient id="rms-logo-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#6366f1" />
          <stop offset="100%" stopColor="#4338ca" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="44" height="44" rx="12" fill="url(#rms-logo-grad)" />
      {/* Vapeur */}
      <path
        d="M18 15c-1.6-2 1.6-3 0-5M24 15c-1.6-2 1.6-3 0-5M30 15c-1.6-2 1.6-3 0-5"
        fill="none"
        stroke="#c7d2fe"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      {/* Dôme de la cloche */}
      <path d="M10 32a14 14 0 0 1 28 0Z" fill="#ffffff" />
      <circle cx="24" cy="16.5" r="2" fill="#ffffff" />
      {/* Plateau */}
      <rect x="7" y="34.5" width="34" height="3" rx="1.5" fill="#e0e7ff" />
    </svg>
  );
}

export default function Logo({
  name = 'Restaurant Manager',
  subtitle,
  dark = false,
  className = '',
}: {
  name?: string;
  subtitle?: string;
  /** Texte clair (sidebar sombre / fond dégradé). */
  dark?: boolean;
  className?: string;
}) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <LogoMark />
      <div className="min-w-0">
        <p className={`truncate text-base font-bold leading-tight ${dark ? 'text-white' : 'text-slate-900 dark:text-white'}`}>
          {name}
        </p>
        {subtitle && (
          <p className={`truncate text-xs ${dark ? 'text-slate-400' : 'text-slate-500 dark:text-slate-400'}`}>
            {subtitle}
          </p>
        )}
      </div>
    </div>
  );
}
