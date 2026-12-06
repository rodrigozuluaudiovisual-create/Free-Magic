import { Eraser, Eye, Loader2, Square } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Field, Segmented } from '@/components/workspace/UpscalePanel'
import type { Asset, ModelInfo, RuntimeInfo } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import type { LoadedImage } from '@/lib/media'

interface BackgroundPanelProps {
  image: LoadedImage | null
  onOpenResult: (input: Asset, output: Asset) => void
  onGoToEngines: () => void
}

type Output = 'transparent' | 'color' | 'mask'
type Format = 'png' | 'webp' | 'jpeg'

/** AI Image Editor · remoção de fundo: cada clique cria uma tarefa real (BiRefNet via PyTorch). */
export function BackgroundPanel({ image, onOpenResult, onGoToEngines }: BackgroundPanelProps) {
  const { api, jobs, enginesVersion } = useBackend()
  const [models, setModels] = useState<ModelInfo[] | null>(null)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [output, setOutput] = useState<Output>('transparent')
  const [color, setColor] = useState('#ffffff')
  const [format, setFormat] = useState<Format>('png')
  const [device, setDevice] = useState<'auto' | 'cpu'>('auto')
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const opened = useRef<string | null>(null)

  useEffect(() => {
    if (!api) return
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        setModels(m.models.filter((x) => x.installed && x.engine === 'birefnet'))
        setRt(r)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')
  const assetId = image?.library?.state === 'saved' ? image.library.assetId : null
  // JPEG não tem transparência
  const formats: { id: Format; label: string }[] =
    output === 'transparent' ? [{ id: 'png', label: 'PNG' }, { id: 'webp', label: 'WebP' }] : [{ id: 'png', label: 'PNG' }, { id: 'webp', label: 'WebP' }, { id: 'jpeg', label: 'JPEG' }]
  const fmt: Format = output === 'transparent' && format === 'jpeg' ? 'png' : format

  const openResult = async () => {
    if (!api || !job?.output_asset_id || !job.input_asset_id) return
    const [input, out] = await Promise.all([api.getAsset(job.input_asset_id), api.getAsset(job.output_asset_id)])
    onOpenResult(input, out)
  }

  // Ao concluir, abre o comparativo automaticamente (uma vez por tarefa)
  useEffect(() => {
    if (job?.status !== 'completed' || opened.current === job.id) return
    opened.current = job.id
    void openResult().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [job?.status, job?.id])

  const start = async () => {
    if (!api || !assetId || !models?.length) return
    setError(null)
    try {
      const j = await api.createJob('remove_bg', assetId, { model: models[0].id, output, color, format: fmt, device })
      setJobId(j.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const gate = (msg: string) => (
    <section className="space-y-2 text-xs">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Remover fundo</h3>
      <p className="text-muted">{msg}</p>
      <Button size="sm" variant="secondary" onClick={onGoToEngines}>
        Abrir AI Engine Manager
      </Button>
    </section>
  )
  if (!api) return gate('O servidor local ainda não está pronto.')
  if (!models || !rt) return <Loader2 className="size-4 animate-spin text-subtle" />
  if (!rt.ready) return gate('Instale o runtime PyTorch no AI Engine Manager.')
  if (!models.length) return gate('Baixe o modelo BiRefNet no AI Engine Manager (≈ 445 MB).')

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Remover fundo</h3>
        <Badge tone={rt.device === 'cuda' ? 'ok' : 'warn'}>{rt.device === 'cuda' ? 'GPU CUDA' : 'CPU'}</Badge>
      </div>

      <Field label="Resultado">
        <Segmented<Output>
          options={[
            { id: 'transparent', label: 'Transparente' },
            { id: 'color', label: 'Cor sólida' },
            { id: 'mask', label: 'Máscara' },
          ]}
          value={output}
          onChange={setOutput}
        />
      </Field>
      {output === 'color' && (
        <Field label={`Cor do fundo · ${color}`}>
          <input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-8 w-full cursor-pointer rounded-md border border-line bg-elevated" aria-label="Cor do fundo" />
        </Field>
      )}
      <Field label="Formato">
        <Segmented<Format> options={formats} value={fmt} onChange={setFormat} />
      </Field>
      {rt.device === 'cuda' && (
        <Field label="Dispositivo">
          <Segmented<'auto' | 'cpu'>
            options={[
              { id: 'auto', label: 'GPU' },
              { id: 'cpu', label: 'CPU' },
            ]}
            value={device}
            onChange={setDevice}
          />
        </Field>
      )}

      {running ? (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-muted">
            <Loader2 className="size-3.5 animate-spin text-accent-soft" />
            <span className="flex-1 truncate">{job.message ?? 'Na fila'}</span>
            <span className="tabular-nums">{Math.round(job.progress * 100)}%</span>
          </div>
          <div className="h-1 overflow-hidden rounded bg-hover">
            <div className="h-full bg-accent transition-all" style={{ width: `${job.progress * 100}%` }} />
          </div>
          <Button size="sm" variant="ghost" onClick={() => api.cancelJob(job.id).catch(() => {})}>
            <Square /> Cancelar
          </Button>
        </div>
      ) : (
        <Button className="w-full" variant="primary" disabled={!assetId} onClick={start}>
          <Eraser /> Remover fundo
        </Button>
      )}
      {!image && <p className="text-subtle">Abra uma imagem para remover o fundo.</p>}
      {image && !assetId && <p className="text-subtle">Aguardando a imagem ser salva na biblioteca…</p>}
      {job?.status === 'completed' && (
        <Button size="sm" variant="secondary" className="w-full" onClick={() => void openResult()}>
          <Eye /> Comparar antes / depois
        </Button>
      )}
      {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
      {error && <p className="text-danger">{error}</p>}
      <p className="text-[11px] leading-relaxed text-subtle">Modelo: BiRefNet — licença MIT (uso comercial permitido).</p>
    </section>
  )
}
