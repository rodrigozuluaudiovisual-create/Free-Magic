import { useId } from 'react'

/** Marca FREE MAGIC: losango facetado com faísca — remete a lente/prisma e "magia". */
export function LogoMark({ size = 22 }: { size?: number }) {
  const id = useId()
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-g`} x1="4" y1="2" x2="28" y2="30" gradientUnits="userSpaceOnUse">
          <stop stopColor="#c4b5fd" />
          <stop offset="0.5" stopColor="#8b5cf6" />
          <stop offset="1" stopColor="#c026d3" />
        </linearGradient>
      </defs>
      <path d="M16 2 L29 16 L16 30 L3 16 Z" fill={`url(#${id}-g)`} />
      <path d="M16 2 L16 30 L3 16 Z" fill="#000" opacity="0.18" />
      <path d="M16 9.5 L17.6 14.4 L22.5 16 L17.6 17.6 L16 22.5 L14.4 17.6 L9.5 16 L14.4 14.4 Z" fill="#fff" />
    </svg>
  )
}

export function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      <div className="leading-none">
        <div className="text-[13px] font-bold tracking-[0.18em] text-fg">
          FREE <span className="text-gradient">MAGIC</span>
        </div>
        <div className="mt-1 text-[10px] tracking-wide text-subtle">Open Source AI Creative Studio</div>
      </div>
    </div>
  )
}
