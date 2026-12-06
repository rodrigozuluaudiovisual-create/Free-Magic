import { Dices, Loader2, Square, Wand2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Field, Segmented } from '@/components/workspace/UpscalePanel'
import type { Asset, ModelInfo, RuntimeInfo } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import type { LoadedImage } from '@/lib/media'

interface GeneratorPanelProps {
  image: LoadedImage | null
  /** Abre o resultado: sozinho (texto → imagem) ou comparado à entrada (imagem → imagem). */
  onOpenResult: (output: Asset, input?: Asset) => void
  onGoToEngines: () => void
}

// Resoluções nativas do SDXL (~1 megapixel, múltiplos de 64)
const RATIOS = [
  { id: '1:1', w: 1024, h: 1024 },
  { id: '4:3', w: 1152, h: 896 },
  { id: '3:4', w: 896, h: 1152 },
  { id: '3:2', w: 1216, h: 832 },
  { id: '2:3', w: 832, h: 1216 },
  { id: '16:9', w: 1344, h: 768 },
  { id: '9:16', w: 768, h: 1344 },
] as const

/** Dimensões ~1 MP com a proporção da imagem de entrada, em múltiplos de 8. */
function fitToMegapixel(w: number, h: number) {
  const k = Math.sqrt((1024 * 1024) / (w * h))
  const r = (x: number) => Math.min(2048, Math.max(512, Math.round((x * k) / 8) * 8))
  return { w: r(w), h: r(h) }
}

const textarea =
  'w-full resize-none rounded-md border border-line bg-elevated px-2 py-1.5 text-xs text-fg outline-none placeholder:text-subtle focus:border-accent'

/** Controles do AI Image Generator: cada clique cria uma tarefa real (Stable Diffusion XL na GPU). */
export function GeneratorPanel({ image, onOpenResult, onGoToEngines }: GeneratorPanelProps) {
  const { api, jobs, enginesVersion } = useBackend()
  const [models, setModels] = useState<ModelInfo[] | null>(null)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [model, setModel] = useState('')
  const [mode, setMode] = useState<'txt2img' | 'img2img'>('txt2img')
  const [prompt, setPrompt] = useState('')
  const [negative, setNegative] = useState('')
  const [ratio, setRatio] = useState<(typeof RATIOS)[number]['id']>('1:1')
  const [steps, setSteps] = useState(30)
  const [guidance, setGuidance] = useState(7)
  const [strength, setStrength] = useState(60)
  const [randomSeed, setRandomSeed] = useState(true)
  const [seed, setSeed] = useState(0)
  const [format, setFormat] = useState<'png' | 'jpeg'>('png')
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const opened = useRef<string | null>(null)

  useEffect(() => {
    if (!api) return
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        const installed = m.models.filter((x) => x.installed && x.engine === 'diffusers')
        setModels(installed)
        setRt(r)
        setModel((cur) => (installed.some((x) => x.id === cur) ? cur : (installed[0]?.id ?? '')))
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')
  const assetId = image?.library?.state === 'saved' ? image.library.assetId : null
  const dims = mode === 'img2img' && image ? fitToMegapixel(image.width, image.height) : RATIOS.find((r) => r.id === ratio)!

  // Ao concluir, abre o resultado automaticamente (uma vez por tarefa)
  useEffect(() => {
    if (!api || !job || job.status !== 'completed' || !job.output_asset_id || opened.current === job.id) return
    opened.current = job.id
    void (async () => {
      const out = await api.getAsset(job.output_asset_id!)
      const input = job.input_asset_id ? await api.getAsset(job.input_asset_id).catch(() => undefined) : undefined
      onOpenResult(out, input)
    })().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, job, onOpenResult])

  const start = async () => {
    if (!api || !prompt.trim()) return
    setError(null)
    try {
      const params: Record<string, unknown> = {
        model,
        prompt: prompt.trim(),
        negative_prompt: negative.trim(),
        width: dims.w,
        height: dims.h,
        steps,
        guidance,
        seed: randomSeed ? -1 : seed,
        format,
      }
      if (mode === 'img2img') params.strength = strength / 100
      const j = await api.createJob('generate', mode === 'img2img' ? assetId : null, params)
      setJobId(j.id)
      if (typeof j.params.seed === 'number') setSeed(j.params.seed)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const gate = (msg: string) => (
    <section className="space-y-2 text-xs">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Gerar</h3>
      <p className="text-muted">{msg}</p>
      <Button size="sm" variant="secondary" onClick={onGoToEngines}>
        Abrir AI Engine Manager
      </Button>
    </section>
  )
  if (!api) return gate('O servidor local ainda não está pronto.')
  if (!models || !rt) return <Loader2 className="size-4 animate-spin text-subtle" />
  if (!rt.ready) return gate('Instale o runtime PyTorch (CUDA) no AI Engine Manager.')
  if (rt.device !== 'cuda') return gate('O Generator requer uma GPU NVIDIA com o runtime CUDA. No processador a geração seria impraticável.')
  if (!models.length) return gate('Baixe o modelo Stable Diffusion XL no AI Engine Manager (≈ 6,9 GB).')

  const canImg2img = !!assetId

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Gerar</h3>
        <Badge tone="ok">GPU CUDA</Badge>
      </div>

      <Segmented<'txt2img' | 'img2img'>
        options={[
          { id: 'txt2img', label: 'Texto → imagem' },
          { id: 'img2img', label: 'Imagem → imagem' },
        ]}
        value={mode}
        onChange={setMode}
      />
      {mode === 'img2img' && !canImg2img && <p className="text-subtle">Abra uma imagem para usá-la como base.</p>}

      <Field label="Prompt">
        <textarea rows={4} value={prompt} onChange={(e) => setPrompt(e.target.value)} maxLength={2000} placeholder="Descreva a imagem…" className={textarea} />
      </Field>
      <Field label="Prompt negativo">
        <textarea rows={2} value={negative} onChange={(e) => setNegative(e.target.value)} maxLength={2000} placeholder="O que evitar (opcional)" className={textarea} />
      </Field>

      {mode === 'txt2img' ? (
        <Field label={`Proporção · ${dims.w} × ${dims.h}`}>
          <div className="grid grid-cols-4 gap-1">
            {RATIOS.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setRatio(r.id)}
                className={`h-7 rounded border text-[11px] ${ratio === r.id ? 'border-accent bg-accent text-white' : 'border-line bg-elevated text-muted hover:text-fg'}`}
              >
                {r.id}
              </button>
            ))}
          </div>
        </Field>
      ) : (
        <Field label={`Intensidade da mudança: ${strength}% · ${dims.w} × ${dims.h}`}>
          <input type="range" min={5} max={100} step={5} value={strength} onChange={(e) => setStrength(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
        </Field>
      )}

      <Field label={`Passos: ${steps}`}>
        <input type="range" min={10} max={60} step={1} value={steps} onChange={(e) => setSteps(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
      </Field>
      <Field label={`Fidelidade ao prompt (CFG): ${guidance}`}>
        <input type="range" min={1} max={15} step={0.5} value={guidance} onChange={(e) => setGuidance(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
      </Field>
      <Field label="Seed">
        <div className="flex items-center gap-2">
          <input
            type="number"
            min={0}
            max={4294967295}
            value={seed}
            disabled={randomSeed}
            onChange={(e) => setSeed(Math.max(0, Math.min(4294967295, Math.floor(Number(e.target.value) || 0))))}
            className="h-8 min-w-0 flex-1 rounded-md border border-line bg-elevated px-2 text-xs text-fg outline-none focus:border-accent disabled:opacity-50"
          />
          <Button size="sm" variant="toggle" data-active={randomSeed} onClick={() => setRandomSeed((v) => !v)}>
            <Dices /> Aleatória
          </Button>
        </div>
      </Field>
      <Field label="Formato">
        <Segmented<'png' | 'jpeg'>
          options={[
            { id: 'png', label: 'PNG (com metadados)' },
            { id: 'jpeg', label: 'JPEG' },
          ]}
          value={format}
          onChange={setFormat}
        />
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
        <Button className="w-full" variant="primary" disabled={!prompt.trim() || !model || (mode === 'img2img' && !canImg2img)} onClick={start}>
          <Wand2 /> Gerar
        </Button>
      )}
      {job?.status === 'completed' && <p className="text-subtle">Concluído · seed {String(job.params.seed)} · salvo na Biblioteca</p>}
      {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
      {error && <p className="text-danger">{error}</p>}
      <p className="text-[11px] leading-relaxed text-subtle">
        Modelo: Stable Diffusion XL 1.0 — licença CreativeML Open RAIL++-M (uso comercial permitido, com restrições de uso).
      </p>
    </section>
  )
}
