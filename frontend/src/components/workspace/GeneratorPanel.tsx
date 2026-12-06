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

type RatioId = '1:1' | '4:3' | '3:4' | '3:2' | '2:3' | '16:9' | '9:16'
type Ratio = { id: RatioId; w: number; h: number }

// Resoluções nativas de cada modelo (SDXL ~1 MP; Qwen-Image ~1,7 MP, as recomendadas pela Alibaba)
const RATIOS: Record<'sdxl' | 'qwen', Ratio[]> = {
  sdxl: [
    { id: '1:1', w: 1024, h: 1024 }, { id: '4:3', w: 1152, h: 896 }, { id: '3:4', w: 896, h: 1152 },
    { id: '3:2', w: 1216, h: 832 }, { id: '2:3', w: 832, h: 1216 }, { id: '16:9', w: 1344, h: 768 },
    { id: '9:16', w: 768, h: 1344 },
  ],
  qwen: [
    { id: '1:1', w: 1328, h: 1328 }, { id: '4:3', w: 1472, h: 1104 }, { id: '3:4', w: 1104, h: 1472 },
    { id: '3:2', w: 1584, h: 1056 }, { id: '2:3', w: 1056, h: 1584 }, { id: '16:9', w: 1664, h: 928 },
    { id: '9:16', w: 928, h: 1664 },
  ],
}

/** Dimensões com a área nativa do modelo e a proporção da imagem de entrada, em múltiplos de 16. */
function fitToArea(w: number, h: number, side: number) {
  const k = Math.sqrt((side * side) / (w * h))
  const r = (x: number) => Math.min(2048, Math.max(512, Math.round((x * k) / 16) * 16))
  return { w: r(w), h: r(h) }
}

const PRESETS = {
  sdxl: { steps: 30, guidance: 7, license: 'Stable Diffusion XL 1.0 — licença CreativeML Open RAIL++-M (uso comercial permitido, com restrições de uso).' },
  qwen: { steps: 50, guidance: 4, license: 'Qwen-Image 2512 — licença Apache-2.0 (uso comercial permitido).' },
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
  const [ratio, setRatio] = useState<RatioId>('1:1')
  const [fast, setFast] = useState(false)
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
        // Geradores texto → imagem; o Qwen-Image (melhor qualidade) vem primeiro quando instalado
        const installed = m.models
          .filter((x) => x.installed && (x.engine === 'qwen' || (x.engine === 'diffusers' && x.id.startsWith('sdxl-base'))))
          .sort((a, b) => Number(b.engine === 'qwen') - Number(a.engine === 'qwen'))
        setModels(installed)
        setRt(r)
        setModel((cur) => (installed.some((x) => x.id === cur) ? cur : (installed[0]?.id ?? '')))
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')
  const assetId = image?.library?.state === 'saved' ? image.library.assetId : null
  const family = model.startsWith('qwen') ? 'qwen' : 'sdxl'
  const ratios = RATIOS[family]
  const dims = mode === 'img2img' && image ? fitToArea(image.width, image.height, ratios[0].w) : ratios.find((r) => r.id === ratio)!
  const quick = family === 'qwen' && fast

  // Ao trocar de modelo, usa os passos e a CFG recomendados para ele
  useEffect(() => {
    setSteps(PRESETS[family].steps)
    setGuidance(PRESETS[family].guidance)
  }, [family])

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
        fast: quick,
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
  if (!models.length) return gate('Baixe um modelo de geração no AI Engine Manager: Qwen-Image 2512 (melhor qualidade, ≈ 33 GB) ou Stable Diffusion XL (≈ 6,9 GB).')

  const canImg2img = !!assetId

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Gerar</h3>
        <Badge tone="ok">GPU CUDA</Badge>
      </div>

      {models.length > 1 && (
        <Field label="Modelo">
          <Segmented<string> options={models.map((m) => ({ id: m.id, label: m.engine === 'qwen' ? 'Qwen-Image' : 'SDXL' }))} value={model} onChange={setModel} />
        </Field>
      )}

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
            {ratios.map((r) => (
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

      {family === 'qwen' && (
        <Field label="Velocidade">
          <Segmented<'quality' | 'fast'>
            options={[
              { id: 'quality', label: 'Qualidade máxima' },
              { id: 'fast', label: 'Rápido (8 passos)' },
            ]}
            value={fast ? 'fast' : 'quality'}
            onChange={(v) => setFast(v === 'fast')}
          />
          <p className="mt-1 text-subtle">{fast ? 'Cerca de 40 s por imagem numa GPU de 20 GB.' : 'Vários minutos por imagem; mais detalhe e fidelidade ao prompt.'}</p>
        </Field>
      )}
      {!quick && (
        <>
          <Field label={`Passos: ${steps}`}>
            <input type="range" min={10} max={60} step={1} value={steps} onChange={(e) => setSteps(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
          </Field>
          <Field label={`Fidelidade ao prompt (CFG): ${guidance}`}>
            <input type="range" min={1} max={15} step={0.5} value={guidance} onChange={(e) => setGuidance(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
          </Field>
        </>
      )}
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
        Modelo: {PRESETS[family].license}
      </p>
    </section>
  )
}
