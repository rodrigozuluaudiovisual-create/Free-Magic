import { Dices, ImagePlus, Loader2, Sparkles, Square, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Field, Segmented } from '@/components/workspace/UpscalePanel'
import type { Asset } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import { SUPPORTED_IMAGE_ACCEPT } from '@/lib/media'

type Orientation = 'auto' | 'landscape' | 'portrait'
type Frames = 49 | 81 | 121

const textarea =
  'w-full resize-none rounded-md border border-line bg-elevated px-2 py-1.5 text-xs text-fg outline-none placeholder:text-subtle focus:border-accent'

/** Texto → vídeo ou imagem → vídeo com Wan 2.2 TI2V-5B (tarefa real na GPU). */
export function VideoGeneratePanel({ installed, gpu, onResult, onGoToEngines }: {
  installed: boolean
  gpu: boolean
  onResult: (video: Asset) => void
  onGoToEngines: () => void
}) {
  const { api, jobs } = useBackend()
  const fileInput = useRef<HTMLInputElement>(null)
  const [prompt, setPrompt] = useState('')
  const [image, setImage] = useState<{ asset: Asset; url: string } | null>(null)
  const [orientation, setOrientation] = useState<Orientation>('auto')
  const [frames, setFrames] = useState<Frames>(81)
  const [steps, setSteps] = useState(40)
  const [randomSeed, setRandomSeed] = useState(true)
  const [seed, setSeed] = useState(0)
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const opened = useRef<string | null>(null)

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')

  useEffect(() => {
    if (job?.status !== 'completed' || opened.current === job.id || !api || !job.output_asset_id) return
    opened.current = job.id
    api.getAsset(job.output_asset_id).then(onResult).catch((e) => setError(String(e)))
  }, [job?.status, job?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => {
    if (image) URL.revokeObjectURL(image.url)
  }, [image])

  const pickImage = async (files: FileList | null) => {
    const file = files?.[0]
    if (!file || !api) return
    setError(null)
    try {
      const r = await api.importFile(file)
      if (r.asset.kind !== 'image') throw new Error('escolha uma imagem')
      setImage({ asset: r.asset, url: URL.createObjectURL(await api.assetBlob(r.asset.id, 'thumbnail')) })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const start = async () => {
    if (!api) return
    setError(null)
    try {
      const j = await api.createJob('video_generate', image?.asset.id ?? null, {
        model: 'wan2.2-ti2v-5b', prompt: prompt.trim(), orientation, frames, steps, seed: randomSeed ? -1 : seed,
      })
      setJobId(j.id)
      if (typeof j.params.seed === 'number') setSeed(j.params.seed)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  if (!gpu) return <p className="text-muted">A geração de vídeo requer uma GPU NVIDIA com o runtime CUDA.</p>
  if (!installed)
    return (
      <div className="space-y-2">
        <p className="text-muted">Baixe o Wan 2.2 TI2V 5B no AI Engine Manager (≈ 34 GB; recomenda-se pasta de modelos com espaço).</p>
        <Button size="sm" variant="secondary" onClick={onGoToEngines}>Abrir AI Engine Manager</Button>
      </div>
    )

  return (
    <div className="space-y-4">
      <input ref={fileInput} type="file" accept={SUPPORTED_IMAGE_ACCEPT} hidden onChange={(e) => {
        void pickImage(e.target.files)
        e.target.value = ''
      }} />
      <Field label="Descreva o vídeo (em inglês)">
        <textarea rows={4} value={prompt} maxLength={2000} onChange={(e) => setPrompt(e.target.value)}
          placeholder="ex.: a cat walking on a sunny beach, waves in the background, cinematic" className={textarea} />
      </Field>
      <Field label="Imagem inicial (opcional — vira o 1º quadro)">
        {image ? (
          <div className="flex items-center gap-2">
            <img src={image.url} alt="" className="h-12 w-20 rounded object-cover" />
            <span className="min-w-0 flex-1 truncate text-muted">{image.asset.name}</span>
            <Button size="icon-sm" variant="ghost" aria-label="Remover imagem" onClick={() => setImage(null)}><X /></Button>
          </div>
        ) : (
          <Button size="sm" variant="secondary" className="w-full" onClick={() => fileInput.current?.click()}>
            <ImagePlus /> Escolher imagem
          </Button>
        )}
      </Field>
      <Field label="Formato (720p)">
        <Segmented<Orientation> options={[{ id: 'auto', label: 'Auto' }, { id: 'landscape', label: '1280×704' }, { id: 'portrait', label: '704×1280' }]} value={orientation} onChange={setOrientation} />
      </Field>
      <Field label="Duração (24 fps)">
        <Segmented<Frames> options={[{ id: 49, label: '2 s' }, { id: 81, label: '3,4 s' }, { id: 121, label: '5 s' }]} value={frames} onChange={setFrames} />
      </Field>
      <Field label={`Passos: ${steps}`}>
        <input type="range" min={10} max={60} value={steps} onChange={(e) => setSteps(Number(e.target.value))} className="w-full accent-[var(--color-accent)]" />
        <p className="mt-1 text-subtle">Gerar vídeo é demorado: vários minutos por clipe, mesmo em GPUs topo de linha.</p>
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
          <Button size="sm" variant="ghost" onClick={() => api?.cancelJob(job.id).catch(() => {})}><Square /> Cancelar</Button>
        </div>
      ) : (
        <Button className="w-full" variant="primary" disabled={!prompt.trim()} onClick={start}>
          <Sparkles /> {image ? 'Animar imagem' : 'Gerar vídeo'}
        </Button>
      )}
      {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
      {error && <p className="text-danger">{error}</p>}
      <p className="text-[11px] leading-relaxed text-subtle">Modelo: Wan 2.2 TI2V 5B — licença Apache-2.0 (código e pesos).</p>
    </div>
  )
}
