import { invoke } from '@tauri-apps/api/core'
import { AlertTriangle, Download, Loader2, ServerOff } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Button } from '@/components/ui/button'
import { useBackend } from '@/lib/backend'

/**
 * Mostra o estado real do backend quando um módulo depende dele e ele não está pronto.
 * Na versão instalada, é também o assistente de primeira execução: nada é baixado sem confirmação.
 */
export function BackendGate({ children }: { children: ReactNode }) {
  const { conn, api } = useBackend()
  const [error, setError] = useState<string | null>(null)
  if (api) return <>{children}</>

  if (conn.status === 'setup_required' || conn.status === 'provisioning' || (conn.status === 'failed' && error !== null)) {
    const busy = conn.status === 'provisioning'
    return (
      <div className="flex flex-1 items-center justify-center bg-canvas p-8">
        <div className="w-full max-w-lg animate-rise space-y-4 rounded-lg border border-line bg-panel p-6">
          <div className="flex items-center gap-2">
            <Download className="size-5 text-accent-soft" />
            <h2 className="text-sm font-semibold text-fg">Preparar o ambiente local</h2>
          </div>
          <p className="text-xs leading-relaxed text-muted">
            {conn.status === 'setup_required' && conn.message ? `${conn.message} ` : ''}
            O FREE MAGIC vai baixar um Python 3.12 isolado e as bibliotecas do servidor local (≈ 60 MB) de python.org/GitHub e
            PyPI, com versões e checksums fixados. Tudo fica em <span className="font-mono">%LOCALAPPDATA%\FreeMagic\runtime</span>; nada é
            instalado no sistema. Os motores de IA (PyTorch) e os modelos são instalados depois, no AI Engine Manager.
          </p>
          {busy ? (
            <div className="flex items-center gap-2 rounded-md border border-line bg-elevated p-2.5 text-xs text-muted">
              <Loader2 className="size-3.5 shrink-0 animate-spin text-accent-soft" />
              <span className="truncate">{conn.message}</span>
            </div>
          ) : (
            <Button
              variant="primary"
              onClick={() => {
                setError('')
                invoke('provision_backend').catch((e) => setError(String(e)))
              }}
            >
              <Download /> Preparar e iniciar
            </Button>
          )}
          {conn.status === 'failed' && <p className="text-xs text-danger">{conn.message}</p>}
          {error && <p className="text-xs text-danger">{error}</p>}
        </div>
      </div>
    )
  }

  const Icon = conn.status === 'starting' ? Loader2 : conn.status === 'failed' ? AlertTriangle : ServerOff
  return (
    <div className="flex flex-1 items-center justify-center bg-canvas p-8">
      <div className="max-w-md animate-rise text-center">
        <Icon
          className={`mx-auto mb-3 size-8 ${conn.status === 'starting' ? 'animate-spin text-accent-soft' : conn.status === 'failed' ? 'text-danger' : 'text-subtle'}`}
          strokeWidth={1.5}
        />
        <h2 className="text-sm font-semibold text-fg">
          {conn.status === 'starting' ? 'Conectando ao backend local…' : conn.status === 'failed' ? 'O backend local falhou' : 'Backend local indisponível'}
        </h2>
        {conn.message && <p className="mt-2 text-xs leading-relaxed text-muted">{conn.message}</p>}
        {conn.logFile && <p className="mt-3 break-all font-mono text-[10px] text-subtle select-text">Log: {conn.logFile}</p>}
      </div>
    </div>
  )
}
