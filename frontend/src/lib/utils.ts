import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

/** Combina classes Tailwind resolvendo conflitos (padrão shadcn/ui). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** Formata bytes em unidades legíveis (base 1024). */
export function formatBytes(bytes: number, decimals = 1): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes / 1024
  let i = 0
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024
    i++
  }
  return `${value.toFixed(decimals)} ${units[i]}`
}

export type Platform = 'windows' | 'macos' | 'linux' | 'unknown'

/**
 * Detecta o sistema operacional a partir do user agent do WebView.
 * Na Fase 2 isto passa a vir do Rust (`std::env::consts::OS`), que é a fonte confiável.
 */
export function detectPlatform(ua: string): Platform {
  const s = ua.toLowerCase()
  if (s.includes('windows')) return 'windows'
  if (s.includes('mac os') || s.includes('macintosh')) return 'macos'
  if (s.includes('linux')) return 'linux'
  return 'unknown'
}

export const PLATFORM_LABEL: Record<Platform, string> = {
  windows: 'Windows',
  macos: 'macOS',
  linux: 'Linux',
  unknown: 'Desconhecido',
}

/** Duração legível: 4.2 s · 3 min 05 s · 1 h 02 min. */
export function formatDuration(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds)) return '—'
  if (seconds < 60) return `${seconds.toFixed(1)} s`
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  if (m < 60) return `${m} min ${s.toString().padStart(2, '0')} s`
  return `${Math.floor(m / 60)} h ${(m % 60).toString().padStart(2, '0')} min`
}
