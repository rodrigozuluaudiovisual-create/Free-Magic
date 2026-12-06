import { CheckCircle2, CircleSlash, Clock, Eye, Loader2, RotateCcw, Square, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tip } from '@/components/ui/tooltip'
import { BackendGate } from '@/components/workspace/BackendGate'
import type { Asset, Job, JobStatus } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import { cn, formatDuration } from '@/lib/utils'

interface QueueViewProps {
  onOpenAsset: (asset: Asset, compareWith?: Asset) => void
}

const STATUS: Record<JobStatus, { label: string; tone: 'neutral' | 'accent' | 'ok' | 'warn'; icon: typeof Clock }> = {
  queued: { label: 'Na fila', tone: 'neutral', icon: Clock },
  running: { label: 'Processando', tone: 'accent', icon: Loader2 },
  completed: { label: 'Concluída', tone: 'ok', icon: CheckCircle2 },
  failed: { label: 'Falhou', tone: 'warn', icon: XCircle },
  cancelled: { label: 'Cancelada', tone: 'neutral', icon: CircleSlash },
}

export function QueueView(props: QueueViewProps) {
  return (
    <BackendGate>
      <Queue {...props} />
    </BackendGate>
  )
}

function Queue({ onOpenAsset }: QueueViewProps) {
  const { jobs, api } = useBackend()
  const [error, setError] = useState<string | null>(null)
  const anyRunning = jobs.some((j) => j.status === 'running')
  const now = useNow(anyRunning)

  const act = async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const openResult = async (job: Job) => {
    if (!api || !job.output_asset_id) return
    await act(async () => {
      const out = await api.getAsset(job.output_asset_id!)
      const input = job.input_asset_id ? await api.getAsset(job.input_asset_id).catch(() => null) : null
      if (input?.exists) onOpenAsset(input, out)
      else onOpenAsset(out)
    })
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col bg-canvas">
      {error && (
        <div role="alert" className="border-b border-danger/30 bg-danger/10 px-3 py-1.5 text-xs text-danger">
          {error}
        </div>
      )}
      {jobs.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center text-center">
          <Clock className="mb-3 size-8 text-subtle" strokeWidth={1.5} />
          <p className="text-sm text-fg">Nenhuma tarefa ainda</p>
          <p className="mt-1 max-w-xs text-xs text-muted">Tarefas criadas nos módulos (ex.: exportar na Biblioteca) aparecem aqui com progresso em tempo real.</p>
        </div>
      ) : (
        <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full border-collapse text-xs">
            <thead className="sticky top-0 z-10 bg-panel text-left text-[10px] uppercase tracking-wider text-subtle">
              <tr className="border-b border-line">
                <th className="px-3 py-2 font-semibold">Arquivo</th>
                <th className="px-3 py-2 font-semibold">Tipo</th>
                <th className="px-3 py-2 font-semibold">Modelo</th>
                <th className="w-[22%] px-3 py-2 font-semibold">Progresso</th>
                <th className="px-3 py-2 font-semibold">Tempo</th>
                <th className="px-3 py-2 font-semibold">Status</th>
                <th className="px-3 py-2 text-right font-semibold">Ações</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => {
                const st = STATUS[job.status]
                const Icon = st.icon
                const elapsed =
                  job.status === 'running' && job.started_at ? (now - Date.parse(job.started_at)) / 1000 : job.elapsed_seconds
                return (
                  <tr key={job.id} className="border-b border-line/60 align-top transition-colors hover:bg-panel/60">
                    <td className="max-w-[220px] px-3 py-2.5">
                      <div className="truncate text-fg" title={job.file_name}>
                        {job.file_name}
                      </div>
                      <div className="font-mono text-[10px] text-subtle" title={job.id}>
                        #{job.id.slice(0, 8)}
                        {job.retry_of && ` · reprocesso de #${job.retry_of.slice(0, 8)}`}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-fg">
                      {job.label}
                      <div className="text-[10px] text-subtle">{describeParams(job)}</div>
                    </td>
                    <td className="px-3 py-2.5 text-muted">{job.model ?? '—'}</td>
                    <td className="px-3 py-2.5">
                      <div className="h-1.5 overflow-hidden rounded-full bg-elevated">
                        <div
                          className={cn(
                            'h-full rounded-full transition-[width] duration-300',
                            job.status === 'failed' ? 'bg-danger' : job.status === 'completed' ? 'bg-ok' : 'bg-accent',
                          )}
                          style={{ width: `${Math.round(job.progress * 100)}%` }}
                        />
                      </div>
                      <div className="mt-1 flex justify-between text-[10px] text-subtle">
                        <span className="truncate">{job.message ?? ''}</span>
                        <span className="font-mono">{Math.round(job.progress * 100)}%</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-muted">{formatDuration(elapsed)}</td>
                    <td className="px-3 py-2.5">
                      <Badge tone={st.tone}>
                        <Icon className={cn('size-3', job.status === 'running' && 'animate-spin')} />
                        {st.label}
                      </Badge>
                      {job.error && (
                        <div className="mt-1 max-w-[260px] break-words text-[10px] text-danger select-text">{job.error}</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex justify-end gap-1">
                        {job.status === 'completed' && job.output_asset_id && (
                          <Tip label="Abrir resultado (comparar com a entrada)">
                            <Button size="icon-sm" variant="ghost" onClick={() => openResult(job)} aria-label="Abrir resultado">
                              <Eye />
                            </Button>
                          </Tip>
                        )}
                        {(job.status === 'queued' || job.status === 'running') && api && (
                          <Tip label="Cancelar">
                            <Button size="icon-sm" variant="ghost" onClick={() => act(() => api.cancelJob(job.id))} aria-label="Cancelar tarefa">
                              <Square />
                            </Button>
                          </Tip>
                        )}
                        {(job.status === 'failed' || job.status === 'cancelled' || job.status === 'completed') && api && (
                          <Tip label="Reprocessar">
                            <Button size="icon-sm" variant="ghost" onClick={() => act(() => api.retryJob(job.id))} aria-label="Reprocessar tarefa">
                              <RotateCcw />
                            </Button>
                          </Tip>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function describeParams(job: Job): string {
  if (job.type === 'export') {
    const p = job.params as { format?: string; quality?: number }
    return `${String(p.format ?? '').toUpperCase()}${p.format === 'jpeg' && p.quality ? ` · q${p.quality}` : ''}`
  }
  return ''
}

/** Relógio que só "anda" enquanto houver tarefa em execução. */
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return
    const t = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(t)
  }, [active])
  return now
}
