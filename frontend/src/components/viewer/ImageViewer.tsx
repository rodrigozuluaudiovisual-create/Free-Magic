import { Maximize, Minimize, Minus, Plus, Scan, SquareDashed } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Tip } from '@/components/ui/tooltip'
import type { LoadedImage } from '@/lib/media'
import { cn } from '@/lib/utils'
import { type Size, type Viewport, centered, fitToContainer, toImageCoords, zoomAt } from '@/lib/viewport'

interface ImageViewerProps {
  /** Imagem principal ("antes" no modo comparação). Define o sistema de coordenadas. */
  primary: LoadedImage
  /** Imagem de comparação ("depois"). É desenhada nas dimensões da principal para alinhar pixel a pixel. */
  secondary?: LoadedImage | null
  compare: boolean
}

const ZOOM_STEP = 1.25

/**
 * Visualizador profissional: zoom no cursor (roda do mouse), pan (arrastar), ajustar à tela,
 * 100%, tela cheia e comparação antes/depois com divisor vertical arrastável.
 */
export function ImageViewer({ primary, secondary, compare }: ImageViewerProps) {
  const frameRef = useRef<HTMLDivElement>(null)
  const stageRef = useRef<HTMLDivElement>(null)
  const [stage, setStage] = useState<Size>({ width: 0, height: 0 })
  const [view, setView] = useState<Viewport>({ scale: 1, x: 0, y: 0 })
  const [autoFit, setAutoFit] = useState(true)
  const [split, setSplit] = useState(0.5)
  const [cursor, setCursor] = useState<{ x: number; y: number } | null>(null)
  const [fullscreen, setFullscreen] = useState(false)
  const [panning, setPanning] = useState(false)
  const drag = useRef<{ mode: 'pan' | 'split'; startX: number; startY: number; view: Viewport } | null>(null)

  const image: Size = { width: primary.width, height: primary.height }
  const showCompare = compare && !!secondary

  // Mede a área de visualização; enquanto em "ajustar", reajusta ao redimensionar a janela.
  // (O componente é remontado a cada nova imagem via `key`, o que reinicia o estado.)
  const autoFitRef = useRef(autoFit)
  const imageRef = useRef(image)
  useEffect(() => {
    autoFitRef.current = autoFit
    imageRef.current = image
  })
  useLayoutEffect(() => {
    const el = stageRef.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => {
      const next = { width: entry.contentRect.width, height: entry.contentRect.height }
      setStage(next)
      if (autoFitRef.current) setView(fitToContainer(imageRef.current, next))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const fit = useCallback(() => {
    setAutoFit(true)
    setView(fitToContainer(imageRef.current, stage))
  }, [stage])
  const actualSize = useCallback(() => {
    setAutoFit(false)
    setView(centered(image, stage, 1))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage.width, stage.height, primary.url])
  const zoomCenter = useCallback(
    (factor: number) => {
      setAutoFit(false)
      setView((v) => zoomAt(v, factor, stage.width / 2, stage.height / 2))
    },
    [stage.width, stage.height],
  )

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen()
    else void frameRef.current?.requestFullscreen()
  }, [])

  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === frameRef.current)
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])

  // Roda do mouse: listener não-passivo para poder impedir a rolagem da página
  useEffect(() => {
    const el = stageRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      const factor = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015))
      setAutoFit(false)
      setView((v) => zoomAt(v, factor, e.clientX - rect.left, e.clientY - rect.top))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  // Atalhos: F ajustar, 1 = 100%, +/- zoom, Shift+F tela cheia
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key === 'f' || e.key === 'F') {
        if (e.shiftKey) toggleFullscreen()
        else fit()
      } else if (e.key === '1') actualSize()
      else if (e.key === '+' || e.key === '=') zoomCenter(ZOOM_STEP)
      else if (e.key === '-') zoomCenter(1 / ZOOM_STEP)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [fit, actualSize, zoomCenter, toggleFullscreen])

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 && e.button !== 1) return
    const onHandle = (e.target as HTMLElement).closest('[data-split-handle]')
    drag.current = { mode: onHandle ? 'split' : 'pan', startX: e.clientX, startY: e.clientY, view }
    setPanning(!onHandle)
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - rect.left
    const py = e.clientY - rect.top
    const p = toImageCoords(view, px, py)
    const inside = p.x >= 0 && p.y >= 0 && p.x < image.width && p.y < image.height
    setCursor(inside ? { x: Math.floor(p.x), y: Math.floor(p.y) } : null)

    const d = drag.current
    if (!d) return
    if (d.mode === 'split') {
      setSplit(Math.min(1, Math.max(0, px / rect.width)))
    } else {
      setAutoFit(false)
      setView({ ...d.view, x: d.view.x + (e.clientX - d.startX), y: d.view.y + (e.clientY - d.startY) })
    }
  }

  const endDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    drag.current = null
    setPanning(false)
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId)
  }

  // Acima de 200% mostra pixels nítidos (inspeção de detalhes), abaixo suaviza
  const pixelated = view.scale >= 2
  const layerStyle: React.CSSProperties = {
    transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
    transformOrigin: '0 0',
    width: image.width,
    height: image.height,
  }
  const imgClass = cn('absolute inset-0 size-full max-w-none', pixelated ? '[image-rendering:pixelated]' : '')
  const splitPx = split * stage.width

  return (
    <div ref={frameRef} className="relative flex size-full flex-col bg-canvas">
      <div
        ref={stageRef}
        className={cn('bg-checker relative flex-1 overflow-hidden', panning ? 'cursor-grabbing' : 'cursor-grab')}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onPointerLeave={() => setCursor(null)}
        onDoubleClick={fit}
      >
        {/* No comparativo, o "antes" é recortado à esquerda da divisória: assim as áreas transparentes do
            "depois" (ex.: fundo removido) mostram o fundo do visualizador, não a imagem original por baixo. */}
        <div
          className="absolute inset-0"
          style={showCompare && secondary ? { clipPath: `inset(0 calc(100% - ${splitPx}px) 0 0)` } : undefined}
        >
          <div className="absolute left-0 top-0" style={layerStyle}>
            <img src={primary.url} alt={primary.file.name} draggable={false} className={imgClass} />
          </div>
        </div>

        {showCompare && secondary && (
          <>
            <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${splitPx}px)` }}>
              <div className="absolute left-0 top-0" style={layerStyle}>
                {/* object-contain: resultados com outra proporção (ex.: outpainting) não ficam distorcidos */}
                <img src={secondary.url} alt={secondary.file.name} draggable={false} className={cn(imgClass, 'object-contain')} />
              </div>
            </div>
            <div data-split-handle className="absolute inset-y-0 z-10 w-4 -translate-x-1/2 cursor-ew-resize" style={{ left: splitPx }}>
              <div className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-white/80 shadow-[0_0_8px_rgb(139_92_246/0.9)]" />
              <div className="absolute left-1/2 top-1/2 flex size-7 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border border-white/70 bg-black/60 text-[10px] text-white backdrop-blur">
                ⇆
              </div>
            </div>
            <span className="pointer-events-none absolute left-3 top-3 rounded bg-black/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-white/90">
              Antes
            </span>
            <span className="pointer-events-none absolute right-3 top-3 rounded bg-accent/80 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-white">
              Depois
            </span>
          </>
        )}
      </div>

      {/* Barra inferior do visualizador */}
      <div className="flex h-9 shrink-0 items-center gap-1 border-t border-line bg-panel px-2">
        <Tip label="Ajustar à tela" shortcut="F">
          <Button size="icon-sm" variant="toggle" data-active={autoFit} onClick={fit} aria-label="Ajustar à tela">
            <Scan />
          </Button>
        </Tip>
        <Tip label="Tamanho real (100%)" shortcut="1">
          <Button size="icon-sm" variant="ghost" onClick={actualSize} aria-label="Tamanho real">
            <SquareDashed />
          </Button>
        </Tip>
        <div className="mx-1 h-4 w-px bg-line" />
        <Tip label="Reduzir zoom" shortcut="−">
          <Button size="icon-sm" variant="ghost" onClick={() => zoomCenter(1 / ZOOM_STEP)} aria-label="Reduzir zoom">
            <Minus />
          </Button>
        </Tip>
        <span className="w-14 text-center font-mono text-xs tabular-nums text-fg">{Math.round(view.scale * 100)}%</span>
        <Tip label="Ampliar zoom" shortcut="+">
          <Button size="icon-sm" variant="ghost" onClick={() => zoomCenter(ZOOM_STEP)} aria-label="Ampliar zoom">
            <Plus />
          </Button>
        </Tip>

        <span className="ml-3 font-mono text-[11px] tabular-nums text-subtle">
          {cursor ? `x ${cursor.x}  y ${cursor.y}` : `${image.width} × ${image.height}`}
        </span>

        <div className="flex-1" />
        <Tip label={fullscreen ? 'Sair da tela cheia' : 'Tela cheia'} shortcut="Shift+F">
          <Button size="icon-sm" variant="ghost" onClick={toggleFullscreen} aria-label="Tela cheia">
            {fullscreen ? <Minimize /> : <Maximize />}
          </Button>
        </Tip>
      </div>
    </div>
  )
}
