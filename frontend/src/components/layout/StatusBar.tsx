import { AppWindow, Globe, Loader2, Monitor, Server } from 'lucide-react'
import { useBackend } from '@/lib/backend'
import { IS_DESKTOP, usePlatformInfo } from '@/lib/desktop'
import { APP_VERSION } from '@/lib/version'
import { PLATFORM_LABEL, cn } from '@/lib/utils'

const ARCH_LABEL: Record<string, string> = { x86_64: 'x64', aarch64: 'Apple Silicon / ARM64' }

const BACKEND_LABEL = {
  starting: 'Backend: iniciando…',
  ready: 'Backend: conectado',
  failed: 'Backend: erro',
  unavailable: 'Backend: indisponível',
  stopped: 'Backend: encerrado',
  setup_required: 'Backend: aguardando configuração',
  provisioning: 'Backend: preparando ambiente…',
} as const

/** Barra de status: apenas informações reais (estado do backend, plataforma, fila). */
export function StatusBar() {
  const { platform, info } = usePlatformInfo()
  const { conn, jobs, socketConnected } = useBackend()
  const running = jobs.filter((j) => j.status === 'running').length
  const queued = jobs.filter((j) => j.status === 'queued').length
  const title = [conn.message, conn.url && `Endereço: ${conn.url}`, conn.logFile && `Log: ${conn.logFile}`]
    .filter(Boolean)
    .join('\n')

  return (
    <footer className="flex h-6 shrink-0 items-center gap-4 border-t border-line bg-panel px-3 text-[11px] text-subtle">
      <span className={cn('flex items-center gap-1.5', conn.status === 'failed' && 'text-danger')} title={title || undefined}>
        <Server className="size-3" />
        {conn.status === 'starting' || conn.status === 'provisioning' ? (
          <Loader2 className="size-3 animate-spin text-accent-soft" />
        ) : (
          <span
            className={cn(
              'size-1.5 rounded-full',
              conn.status === 'ready' ? (socketConnected ? 'bg-ok' : 'bg-warn') : conn.status === 'failed' ? 'bg-danger' : 'bg-subtle',
            )}
          />
        )}
        {BACKEND_LABEL[conn.status]}
        {conn.status !== 'ready' && conn.message && <span className="max-w-[420px] truncate text-subtle">— {conn.message}</span>}
      </span>
      {(running > 0 || queued > 0) && (
        <span className="flex items-center gap-1.5 text-accent-soft">
          <Loader2 className="size-3 animate-spin" />
          {running} em processamento · {queued} na fila
        </span>
      )}
      <span className="flex items-center gap-1.5" title={info?.appDataDir ? `Dados do app: ${info.appDataDir}` : undefined}>
        <Monitor className="size-3" />
        {PLATFORM_LABEL[platform]}
        {info && ` · ${ARCH_LABEL[info.arch] ?? info.arch}`}
      </span>
      <span className="flex items-center gap-1.5">
        {IS_DESKTOP ? <AppWindow className="size-3" /> : <Globe className="size-3" />}
        {IS_DESKTOP ? 'App desktop' : 'Modo navegador (desenvolvimento)'}
      </span>
      <span className="flex-1" />
      <span className="font-mono">v{info?.appVersion ?? APP_VERSION}</span>
    </footer>
  )
}
