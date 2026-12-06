import { Eye, ImageUpscale, Loader2, Sparkles, Square } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import type { Asset, ModelInfo, RuntimeInfo } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import type { LoadedImage } from '@/lib/media'
import { cn } from '@/lib/utils'

interface UpscalePanelProps {
  image: LoadedImage | null
  onOpenResult: (input: Asset, output: Asset) => void
  onGoToEngines: () => void
  /** upscale: amplia 2x/4x/8x · enhance: recupera detalhes em 1x/2x com intensidade ajustável */
  mode?: 'upscale' | 'enhance'
}

const SCALES = [2, 4, 8] as const
const ENHANCE_SCALES = [1, 2] as const
const FORMATS = [
  { id: 'png', label: 'PNG' },
  { id: 'jpeg', label: 'JPEG' },
  { id: 'tiff', label: 'TIFF' },
] as const

/** Controles do Image Upscaler: tudo aqui gera uma tarefa real na fila (Real-ESRGAN via PyTorch). */
export function UpscalePanel({ image, onOpenResult, onGoToEngines, mode = 'upscale' }: UpscalePanelProps) {
  const enhance = mode === 'enhance'
  const title = enhance ? 'Enhance' : 'Upscale'
  const { api, jobs, enginesVersion } = useBackend()
  const [models, setModels] = useState<ModelInfo[] | null>(null)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [model, setModel] = useState<string>('')
  const [scale, setScale] = useState<(typeof SCALES)[number]>(4)
  const [enhanceScale, setEnhanceScale] = useState<1 | 2>(1)
  const [strength, setStrength] = useState(70)
  const [format, setFormat] = useState<'png' | 'jpeg' | 'tiff'>('png')
  const [device, setDevice] = useState<'auto' | 'cpu'>('auto')
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!api) return
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        const installed = m.models.filter((x) => x.installed && x.engine === 'realesrgan')
        setModels(installed)
        setRt(r)
        setModel((cur) => (installed.some((x) => x.id === cur) ? cur : (installed[0]?.id ?? '')))
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')
  const assetId = image?.library?.state === 'saved' ? image.library.assetId : null
  const factor = enhance ? enhanceScale : scale
  const outPx = image ? `${image.width * factor} × ${image.height * factor}` : null

  const start = async () => {
    if (!api || !assetId) return
    setError(null)
    try {
      const j = enhance
        ? await api.createJob('enhance', assetId, { model, scale: enhanceScale, strength: strength / 100, format, device })
        : await api.createJob('upscale', assetId, { model, scale, format, device })
      setJobId(j.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const openResult = async () => {
    if (!api || !job?.output_asset_id || !job.input_asset_id) return
    const [input, out] = await Promise.all([api.getAsset(job.input_asset_id), api.getAsset(job.output_asset_id)])
    onOpenResult(input, out)
  }

  if (!api)
    return (
      <section className="space-y-2 text-xs">
        <p className="text-muted">O servidor local ainda não está pronto.</p>
        <Button size="sm" variant="secondary" onClick={onGoToEngines}>
          Abrir AI Engine Manager
        </Button>
      </section>
    )
  if (!models || !rt) return <Loader2 className="size-4 animate-spin text-subtle" />

  if (!rt.ready || models.length === 0) {
    return (
      <section className="space-y-2 text-xs">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">{title}</h3>
        <p className="text-muted">
          {!rt.ready ? 'Instale o runtime PyTorch' : 'Baixe um modelo Real-ESRGAN'} no AI Engine Manager para usar este módulo.
        </p>
        <Button size="sm" variant="secondary" onClick={onGoToEngines}>
          Abrir AI Engine Manager
        </Button>
      </section>
    )
  }

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">{title}</h3>
        <Badge tone={rt.device === 'cuda' ? 'ok' : 'warn'}>{rt.device === 'cuda' ? 'GPU CUDA' : 'CPU'}</Badge>
      </div>

      <Field label="Modelo">
        <select
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className="h-8 w-full rounded-md border border-line bg-elevated px-2 text-xs text-fg outline-none focus:border-accent"
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} ({m.scale}x)
            </option>
          ))}
        </select>
      </Field>

      {enhance ? (
        <>
          <Field label={`Intensidade: ${strength}%`}>
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={strength}
              onChange={(e) => setStrength(Number(e.target.value))}
              className="w-full accent-[var(--color-accent)]"
              aria-label="Intensidade do aprimoramento"
            />
            <p className="mt-1 text-subtle">0% mantém o original · 100% usa só o resultado do modelo</p>
          </Field>
          <Field label="Resolução de saída">
            <Segmented<1 | 2> options={ENHANCE_SCALES.map((s) => ({ id: s, label: s === 1 ? 'Original' : '2x' }))} value={enhanceScale} onChange={setEnhanceScale} />
            {outPx && <p className="mt-1 text-subtle">Resultado: {outPx} px</p>}
          </Field>
        </>
      ) : (
        <Field label="Escala">
          <Segmented<2 | 4 | 8> options={SCALES.map((s) => ({ id: s, label: `${s}x` }))} value={scale} onChange={setScale} />
          {outPx && <p className="mt-1 text-subtle">Resultado: {outPx} px</p>}
        </Field>
      )}

      <Field label="Formato">
        <Segmented<"png" | "jpeg" | "tiff"> options={FORMATS.map((f) => ({ id: f.id, label: f.label }))} value={format} onChange={setFormat} />
      </Field>

      {rt.device === 'cuda' && (
        <Field label="Dispositivo">
          <Segmented<"auto" | "cpu">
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
        <Button className="w-full" variant="primary" disabled={!assetId || !model} onClick={start}>
          {enhance ? (
            <>
              <Sparkles /> Aprimorar
            </>
          ) : (
            <>
              <ImageUpscale /> Ampliar {scale}x
            </>
          )}
        </Button>
      )}
      {!image && <p className="text-subtle">Abra uma imagem para ampliar.</p>}
      {image && !assetId && <p className="text-subtle">Aguardando a imagem ser salva na biblioteca…</p>}

      {job?.status === 'completed' && (
        <Button size="sm" variant="secondary" className="w-full" onClick={() => void openResult()}>
          <Eye /> Comparar antes / depois
        </Button>
      )}
      {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
      {error && <p className="text-danger">{error}</p>}
    </section>
  )
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <div className="text-[11px] text-subtle">{label}</div>
      {children}
    </div>
  )
}

export function Segmented<const T extends string | number>({ options, value, onChange }: { options: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="flex rounded-md border border-line bg-elevated p-0.5">
      {options.map((o) => (
        <button
          key={String(o.id)}
          type="button"
          onClick={() => onChange(o.id)}
          className={cn('h-7 flex-1 rounded text-xs transition-colors', value === o.id ? 'bg-accent text-white' : 'text-muted hover:text-fg')}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}
