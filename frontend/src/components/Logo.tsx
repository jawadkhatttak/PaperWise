/** The PaperWise mark: a stack of papers with a tick on the top sheet. */
export function LogoMark({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" className="shrink-0">
      <defs><linearGradient id="pw-logo" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#7C5CFF" /><stop offset="1" stopColor="#2F6BFF" /></linearGradient></defs>
      <rect width="48" height="48" rx="11" fill="url(#pw-logo)" />
      <rect x="11" y="9" width="23" height="29" rx="3" fill="#A99BFF" transform="rotate(-9 22 24)" />
      <rect x="14" y="9" width="23" height="29" rx="3" fill="#D4CCFF" transform="rotate(5 25 24)" />
      <rect x="12.5" y="9" width="23" height="30" rx="3" fill="#FFFFFF" />
      <path d="M17 18h12M17 23h8" stroke="#4B3FD0" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M17 31l3.2 3.2L27 27" fill="none" stroke="#F59E0B" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Logo({ size = 34 }: { size?: number }) {
  return (
    <span className="flex items-center gap-2.5 text-xl tracking-tight">
      <LogoMark size={size} />
      <span><span className="font-medium">Paper</span><b className="font-extrabold text-brand-700">Wise</b></span>
    </span>
  )
}
