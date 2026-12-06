import { Clapperboard, FolderOpen, Gauge, Loader2, Pause, Play, Square, X, ZoomIn } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Field, Segmented } from '@/components/workspace/UpscalePanel'
import { VideoGeneratePanel } from '@/components/workspace/VideoGeneratePanel'
import type { Asset, ModelInfo, RuntimeInfo, VideoInfo } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import { SUPPORTED_VIDEO_ACCEPT } from '@/lib/media'

type Tool = 'interpolate' | 'upscale' | 'generate'

interface VideoViewProps {
  input: Asset | null
  output: Asset | null
  onOpen: (input: Asset | null, output: Asset | null) => void
  onGoToEngines: () => void
}

const UPSCALE_MODELS = ['realesr-general-x4v3', 'realesrgan-x4plus', 'realesrgan-x2plus', 'realesrgan-x4plus-anime']
const MAX_OUT = 3840 * 2160

function fmtTime(s: number) {
  const m = Math.floor(s / 60)
  return `${m}:${Math.floor(s % 60).toString().padStart(2, '0')}`
}

/** Um vídeo da biblioteca: player (MP4/WEBM) ou miniatura (outros contêineres) + metadados reais. */
function useVideo(asset: Asset | null) {
  const { api } = useBackend()
  const [state, setState] = useState<{ id: string; url: string | null; thumb: string | null; info: VideoInfo | null; error: string | null } | null>(null)
  useEffect(() => {
    if (!api || !asset) return
    let alive = true
    let thumb: string | null = null
    const playable = asset.format === 'MP4' || asset.format === 'WEBM'
    Promise.all([
      api.videoInfo(asset.id),
      playable ? api.mediaUrl(asset.id) : Promise.resolve(null),
      playable ? Promise.resolve(null) : api.assetBlob(asset.id, 'thumbnail').then((b) => (thumb = URL.createObjectURL(b))),
    ])
      .then(([info, url]) => alive && setState({ id: asset.id, url, thumb, info, error: null }))
      .catch((e) => alive && setState({ id: asset.id, url: null, thumb: null, info: null, error: e instanceof Error ? e.message : String(e) }))
    return () => {
      alive = false
      if (thumb) URL.revokeObjectURL(thumb)
    }
  }, [api, asset])
  return asset && state?.id === asset.id ? state : null
}

/** Video Studio: interpolação de quadros (RIFE) e upscale quadro a quadro (Real-ESRGAN) — tarefas reais na fila. */
export function VideoView({ input, output, onOpen, onGoToEngines }: VideoViewProps) {
  const { api, jobs, enginesVersion } = useBackend()
  const fileInput = useRef<HTMLInputElement>(null)
  const players = useRef<(HTMLVideoElement | null)[]>([])
  const [playing, setPlaying] = useState(false)
  const [importing, setImporting] = useState(false)
  const [models, setModels] = useState<ModelInfo[] | null>(null)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [tool, setTool] = useState<Tool>('interpolate')
  const [multiplier, setMultiplier] = useState<2 | 3 | 4>(2)
  const [scale, setScale] = useState<2 | 4>(2)
  const [upModel, setUpModel] = useState<string>('realesr-general-x4v3')
  const [quality, setQuality] = useState<'high' | 'balanced'>('high')
  const [keepAudio, setKeepAudio] = useState(true)
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const opened = useRef<string | null>(null)

  const src = useVideo(input)
  const dst = useVideo(output)

  useEffect(() => {
    if (!api) return
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        setModels(m.models)
        setRt(r)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [api, enginesVersion])

  const job = useMemo(() => jobs.find((j) => j.id === jobId) ?? null, [jobs, jobId])
  const running = job && (job.status === 'queued' || job.status === 'running')

  useEffect(() => {
    if (job?.status !== 'completed' || opened.current === job.id || !api || !job.output_asset_id) return
    opened.current = job.id
    api.getAsset(job.output_asset_id).then((out) => onOpen(input, out)).catch((e) => setError(String(e)))
  }, [job?.status, job?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const pick = async (files: FileList | null) => {
    const file = files?.[0]
    if (!file || !api) return
    setError(null)
    setImporting(true)
    try {
      const r = await api.importFile(file)
      if (r.asset.kind !== 'video') throw new Error('o arquivo escolhido não é um vídeo')
      onOpen(r.asset, null)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setImporting(false)
    }
  }

  const installed = (id: string) => !!models?.find((m) => m.id === id && m.installed)
  const rife = installed('rife-4.26')
  const upOptions = UPSCALE_MODELS.filter(installed)
  const model = tool === 'interpolate' ? 'rife-4.26' : upOptions.includes(upModel) ? upModel : upOptions[0]
  const info = src?.info
  const outFps = info ? info.fps * multiplier : 0
  const outW = info ? info.width * scale : 0
  const outH = info ? info.height * scale : 0
  const tooBig = tool === 'upscale' ? outW * outH > MAX_OUT : outFps > 240
  const gpu = rt?.device === 'cuda'

  const start = async () => {
    if (!api || !input || !model) return
    setError(null)
    try {
      const common = { model, quality, keep_audio: keepAudio, device: 'auto' }
      const j =
        tool === 'interpolate'
          ? await api.createJob('video_interpolate', input.id, { ...common, multiplier })
          : await api.createJob('video_upscale', input.id, { ...common, scale })
      setJobId(j.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const toggle = () => {
    const [a, b] = players.current
    if (!a) return
    if (a.paused) {
      if (b) b.currentTime = a.currentTime
      void a.play()
      void b?.play()
      setPlaying(true)
    } else {
      a.pause()
      b?.pause()
      setPlaying(false)
    }
  }

  const player = (v: ReturnType<typeof useVideo>, label: string, i: number, accent = false) => (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-1.5">
      <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-wider">
        <span className={accent ? 'rounded bg-accent/80 px-2 py-0.5 text-white' : 'rounded bg-black/60 px-2 py-0.5 text-white/90'}>{label}</span>
        {v?.info && (
          <span className="font-mono normal-case tracking-normal text-subtle">
            {v.info.width}×{v.info.height} · {v.info.fps.toFixed(2)} fps · {fmtTime(v.info.duration)}
          </span>
        )}
      </div>
      <div className="relative flex min-h-0 flex-1 items-center justify-center overflow-hidden rounded-md border border-line bg-black">
        {!v ? (
          <Loader2 className="size-5 animate-spin text-subtle" />
        ) : v.error ? (
          <p className="p-4 text-center text-xs text-danger">{v.error}</p>
        ) : v.url ? (
          <video
            ref={(el) => {
              players.current[i] = el
            }}
            src={v.url}
            controls={i === 0}
            muted={i > 0}
            onPlay={() => i === 0 && setPlaying(true)}
            onPause={() => i === 0 && setPlaying(false)}
            onSeeked={(e) => {
              const b = players.current[1]
              if (i === 0 && b) b.currentTime = e.currentTarget.currentTime
            }}
            className="max-h-full max-w-full"
          />
        ) : (
          <div className="flex flex-col items-center gap-2 p-4 text-center text-xs text-muted">
            {v.thumb && <img src={v.thumb} alt="" className="max-h-48 rounded" />}
            Pré-visualização indisponível para {input?.format}; o resultado será um MP4 reproduzível.
          </div>
        )}
      </div>
    </div>
  )

  return (
    <div className="flex min-w-0 flex-1">
      <input ref={fileInput} type="file" accept={SUPPORTED_VIDEO_ACCEPT} hidden onChange={(e) => {
        void pick(e.target.files)
        e.target.value = ''
      }} />
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-10 shrink-0 items-center gap-1.5 border-b border-line bg-panel px-2">
          <Button size="sm" variant="secondary" onClick={() => fileInput.current?.click()} disabled={!api || importing}>
            {importing ? <Loader2 className="animate-spin" /> : <FolderOpen />} Abrir vídeo
          </Button>
          {output && src?.url && dst?.url && (
            <Button size="sm" variant="ghost" onClick={toggle}>
              {playing ? <Pause /> : <Play />} {playing ? 'Pausar' : 'Reproduzir lado a lado'}
            </Button>
          )}
          <div className="flex-1" />
          {input && (
            <Button size="icon-sm" variant="ghost" aria-label="Fechar vídeo" onClick={() => onOpen(null, null)}>
              <X />
            </Button>
          )}
        </div>
        <div className="flex min-h-0 flex-1 gap-3 bg-canvas p-3">
          {!input ? (
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="flex flex-1 flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-line text-muted hover:border-accent hover:text-fg"
            >
              <Clapperboard className="size-10" />
              <span className="text-sm">Abrir um vídeo (MP4, MOV, MKV, WEBM, AVI)</span>
              <span className="text-xs text-subtle">Também é possível abrir vídeos pela Biblioteca.</span>
            </button>
          ) : (
            <>
              {player(src, 'Original', 0)}
              {output && player(dst, 'Resultado', 1, true)}
            </>
          )}
        </div>
      </div>

      <aside className="w-72 shrink-0 space-y-4 overflow-y-auto border-l border-line bg-panel p-3 text-xs">
        <div className="flex items-center justify-between">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Video Studio</h3>
          {rt && <Badge tone={gpu ? 'ok' : 'neutral'}>{gpu ? 'GPU CUDA' : 'CPU'}</Badge>}
        </div>
        {info && (
          <dl className="grid grid-cols-2 gap-x-2 gap-y-1 font-mono text-[11px]">
            <dt className="text-subtle">Resolução</dt><dd className="text-right">{info.width} × {info.height}</dd>
            <dt className="text-subtle">Quadros</dt><dd className="text-right">{info.frames} @ {info.fps.toFixed(2)}</dd>
            <dt className="text-subtle">Duração</dt><dd className="text-right">{fmtTime(info.duration)}</dd>
            <dt className="text-subtle">Codec</dt><dd className="text-right">{info.codec} · {info.hasAudio ? 'com áudio' : 'sem áudio'}</dd>
          </dl>
        )}

        <Segmented<Tool> options={[{ id: 'interpolate', label: 'FPS' }, { id: 'upscale', label: 'Upscale' }, { id: 'generate', label: 'Gerar' }]} value={tool} onChange={setTool} />

        {!api ? (
          <p className="text-muted">O servidor local ainda não está pronto.</p>
        ) : !models || !rt ? (
          <Loader2 className="size-4 animate-spin text-subtle" />
        ) : !rt.ready ? (
          <Gate text="Instale o runtime PyTorch no AI Engine Manager." onGo={onGoToEngines} />
        ) : tool === 'generate' ? (
          <VideoGeneratePanel installed={installed('wan2.2-ti2v-5b')} gpu={gpu} onResult={(v) => onOpen(v, null)} onGoToEngines={onGoToEngines} />
        ) : tool === 'interpolate' && !rife ? (
          <Gate text="Baixe o RIFE v4.26 no AI Engine Manager (23 MB)." onGo={onGoToEngines} />
        ) : tool === 'upscale' && !upOptions.length ? (
          <Gate text="Baixe um modelo Real-ESRGAN no AI Engine Manager." onGo={onGoToEngines} />
        ) : (
          <>
            {tool === 'interpolate' ? (
              <Field label={`Multiplicador${info ? ` · ${info.fps.toFixed(2)} → ${outFps.toFixed(2)} fps` : ''}`}>
                <Segmented<2 | 3 | 4> options={[{ id: 2, label: '2x' }, { id: 3, label: '3x' }, { id: 4, label: '4x' }]} value={multiplier} onChange={setMultiplier} />
                <p className="mt-1 text-subtle">Cortes de cena são detectados e não são interpolados (evita borrões).</p>
              </Field>
            ) : (
              <>
                <Field label="Modelo">
                  <select value={model} onChange={(e) => setUpModel(e.target.value)} className="h-8 w-full rounded-md border border-line bg-elevated px-2 text-xs text-fg outline-none focus:border-accent">
                    {upOptions.map((id) => (
                      <option key={id} value={id}>{models.find((m) => m.id === id)?.name ?? id}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-subtle">O general x4v3 é o mais rápido para vídeo.</p>
                </Field>
                <Field label={`Escala${info ? ` · resultado ${outW} × ${outH}` : ''}`}>
                  <Segmented<2 | 4> options={[{ id: 2, label: '2x' }, { id: 4, label: '4x' }]} value={scale} onChange={setScale} />
                </Field>
              </>
            )}
            <Field label="Qualidade do MP4 (H.264)">
              <Segmented<'high' | 'balanced'> options={[{ id: 'high', label: 'Alta' }, { id: 'balanced', label: 'Equilibrada' }]} value={quality} onChange={setQuality} />
            </Field>
            <label className="flex items-center gap-2 text-muted">
              <input type="checkbox" checked={keepAudio} onChange={(e) => setKeepAudio(e.target.checked)} className="accent-[var(--color-accent)]" />
              Manter o áudio original
            </label>
            {tooBig && (
              <p className="text-warn">
                {tool === 'upscale' ? 'O resultado passaria de 4K (3840×2160). Use 2x.' : 'O resultado passaria de 240 fps. Use um multiplicador menor.'}
              </p>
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
              <Button className="w-full" variant="primary" disabled={!input || tooBig || !model} onClick={start}>
                {tool === 'interpolate' ? <Gauge /> : <ZoomIn />} {tool === 'interpolate' ? 'Interpolar quadros' : 'Ampliar vídeo'}
              </Button>
            )}
            {!input && <p className="text-subtle">Abra um vídeo para começar.</p>}
            {!gpu && <p className="text-subtle">Sem GPU NVIDIA o processamento roda no CPU e é bem mais lento.</p>}
          </>
        )}
        {job?.status === 'failed' && <p className="text-danger">Falhou: {job.error}</p>}
        {error && <p className="text-danger">{error}</p>}
        <p className="text-[11px] leading-relaxed text-subtle">
          RIFE v4.26 (MIT), Real-ESRGAN (BSD-3-Clause) e Wan 2.2 (Apache-2.0). Vídeo lido e gravado com PyAV/FFmpeg; saída MP4 H.264
          {gpu ? ' codificado na GPU (NVENC)' : ''}. O resultado fica na Biblioteca.
        </p>
      </aside>
    </div>
  )
}

function Gate({ text, onGo }: { text: string; onGo: () => void }) {
  return (
    <div className="space-y-2">
      <p className="text-muted">{text}</p>
      <Button size="sm" variant="secondary" onClick={onGo}>
        Abrir AI Engine Manager
      </Button>
    </div>
  )
}
