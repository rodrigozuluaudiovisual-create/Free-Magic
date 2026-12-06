import { Dices, Eye, Loader2, Square, SunMedium, Type } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Field, Segmented } from '@/components/workspace/UpscalePanel'
import type { Asset, ModelInfo, RuntimeInfo } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import type { LoadedImage } from '@/lib/media'

type Kind = 'text_edit' | 'relight'
type Direction = 'left' | 'right' | 'top' | 'bottom' | 'none'

interface PromptEditPanelProps {
  kind: Kind
  image: LoadedImage | null
  onOpenResult: (input: Asset, output: Asset) => void
  onGoToEngines: () => void
}

const CFG = {
  text_edit: {
    title: 'Edição por texto',
    model: 'instruct-pix2pix',
    label: 'Comando (em inglês)',
    placeholder: 'ex.: make it winter · turn the car red · add fireworks in the sky',
    action: 'Aplicar comando',
    missing: 'Baixe o InstructPix2Pix no AI Engine Manager (≈ 2,1 GB).',
    licence: 'Modelo: InstructPix2Pix — licença MIT. Para mais resolução, use o Upscaler no resultado.',
  },
  relight: {
    title: 'Relighting',
    model: 'iclight-fc',
    label: 'Luz e ambiente (em inglês)',
    placeholder: 'ex.: warm sunset light, golden hour · neon light, cyberpunk city · soft studio light',
    action: 'Reiluminar',
    missing: 'Baixe BiRefNet, Realistic Vision 5.1 e IC-Light no AI Engine Manager (≈ 4,3 GB).',
    licence:
      'Modelos: IC-Light (código Apache-2.0, pesos CreativeML Open RAIL-M) sobre Realistic Vision 5.1 e BiRefNet (MIT). ' +
      'O assunto é recortado automaticamente; o fundo é recriado segundo o texto.',
  },
} as const

const DIRECTIONS: { id: Direction; label: string }[] = [
  { id: 'left', label: 'Esq.' },
  { id: 'right', label: 'Dir.' },
  { id: 'top', label: 'Cima' },
  { id: 'bottom', label: 'Baixo' },
  { id: 'none', label: 'Livre' },
]

const textarea =
  'w-full resize-none rounded-md border border-line bg-elevated px-2 py-1.5 text-xs text-fg outline-none placeholder:text-subtle focus:border-accent'
const range = 'w-full accent-[var(--color-accent)]'

/** Edição por comando de texto (InstructPix2Pix) e relighting (IC-Light) — tarefas reais na GPU. */
export function PromptEditPanel({ kind, image, onOpenResult, onGoToEngines }: PromptEditPanelProps) {
  const cfg = CFG[kind]
  const { api, jobs, enginesVersion } = useBackend()
  const [model, setModel] = useState<ModelInfo | null | undefined>(undefined)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [prompt, setPrompt] = useState('')
  const [direction, setDirection] = useState<Direction>('left')
  const [resolution, setResolution] = useState<512 | 768 | 1024>(768)
  const [imageGuidance, setImageGuidance] = useState(15)
  const [steps, setSteps] = useState(kind === 'relight' ? 25 : 20)
  const [randomSeed, setRandomSeed] = useState(true)
  const [seed, setSeed] = useState(0)
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const opened = useRef<string | null>(null)

  useEffect(() => {
    if (!api) return
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        setModel(m.models.find((x) => x.id === cfg.model && x.installed) ?? null)
        setRt(r)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion, cfg.model])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')
  const assetId = image?.library?.state === 'saved' ? image.library.assetId : null

  const openResult = async () => {
    if (!api || !job?.output_asset_id || !job.input_asset_id) return
    const [input, out] = await Promise.all([api.getAsset(job.input_asset_id), api.getAsset(job.output_asset_id)])
    onOpenResult(input, out)
  }
  useEffect(() => {
    if (job?.status !== 'completed' || opened.current === job.id) return
    opened.current = job.id
    void openResult().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [job?.status, job?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    if (!api || !assetId || !model) return
    setError(null)
    try {
      const params: Record<string, unknown> =
        kind === 'text_edit'
          ? { model: model.id, instruction: prompt.trim(), resolution, image_guidance: imageGuidance / 10 }
          : { model: model.id, prompt: prompt.trim(), direction }
      Object.assign(params, { steps, seed: randomSeed ? -1 : seed })
      const j = await api.createJob(kind, assetId, params)
      setJobId(j.id)
      if (typeof j.params.seed === 'number') setSeed(j.params.seed)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const gate = (msg: string) => (
    <section className="space-y-2 text-xs">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">{cfg.title}</h3>
      <p className="text-muted">{msg}</p>
      <Button size="sm" variant="secondary" onClick={onGoToEngines}>
        Abrir AI Engine Manager
      </Button>
    </section>
  )
  if (!api) return gate('O servidor local ainda não está pronto.')
  if (model === undefined || !rt) return <Loader2 className="size-4 animate-spin text-subtle" />
  if (!rt.ready) return gate('Instale o runtime PyTorch (CUDA) no AI Engine Manager.')
  if (rt.device !== 'cuda') return gate(`${cfg.title} requer uma GPU NVIDIA com o runtime CUDA.`)
  if (!model) return gate(cfg.missing)

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">{cfg.title}</h3>
        <Badge tone="ok">GPU CUDA</Badge>
      </div>
      <Field label={cfg.label}>
        <textarea rows={3} value={prompt} maxLength={1000} onChange={(e) => setPrompt(e.target.value)}
          placeholder={cfg.placeholder} className={textarea} />
      </Field>
      {kind === 'relight' ? (
        <Field label="Direção da luz">
          <Segmented<Direction> options={DIRECTIONS} value={direction} onChange={setDirection} />
        </Field>
      ) : (
        <>
          <Field label="Resolução de trabalho (lado maior)">
            <Segmented<512 | 768 | 1024>
              options={[{ id: 512, label: '512' }, { id: 768, label: '768' }, { id: 1024, label: '1024' }]}
              value={resolution}
              onChange={setResolution}
            />
          </Field>
          <Field label={`Fidelidade à original: ${(imageGuidance / 10).toFixed(1)}`}>
            <input type="range" min={10} max={30} value={imageGuidance}
              onChange={(e) => setImageGuidance(Number(e.target.value))} className={range} />
            <p className="mt-1 text-subtle">Maior = muda menos a imagem.</p>
          </Field>
        </>
      )}
      <Field label={`Passos: ${steps}`}>
        <input type="range" min={10} max={50} value={steps} onChange={(e) => setSteps(Number(e.target.value))}
          className={range} />
      </Field>
      <Field label="Seed">
        <div className="flex items-center gap-2">
          <input type="number" min={0} max={4294967295} value={seed} disabled={randomSeed}
            onChange={(e) => setSeed(Math.max(0, Math.min(4294967295, Math.floor(Number(e.target.value) || 0))))}
            className="h-8 min-w-0 flex-1 rounded-md border border-line bg-elevated px-2 text-xs text-fg outline-none focus:border-accent disabled:opacity-50" />
          <Button size="sm" variant="toggle" data-active={randomSeed} onClick={() => setRandomSeed((v) => !v)}>
            <Dices /> Aleatória
          </Button>
        </div>
      </Field>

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
        <Button className="w-full" variant="primary" disabled={!assetId || !prompt.trim()} onClick={start}>
          {kind === 'relight' ? <SunMedium /> : <Type />} {cfg.action}
        </Button>
      )}
      {!image && <p className="text-subtle">Abra uma imagem para editar.</p>}
      {image && !assetId && <p className="text-subtle">Aguardando a imagem ser salva na biblioteca…</p>}
      {job?.status === 'completed' && (
        <Button size="sm" variant="secondary" className="w-full" onClick={() => void openResult()}>
          <Eye /> Comparar antes / depois
        </Button>
      )}
      {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
      {error && <p className="text-danger">{error}</p>}
      <p className="text-[11px] leading-relaxed text-subtle">{cfg.licence}</p>
    </section>
  )
}
