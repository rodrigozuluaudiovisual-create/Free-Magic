import { Brush, Eraser, RotateCcw, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import type { LoadedImage } from '@/lib/media'

interface MaskEditorProps {
  image: LoadedImage
  /** Máscara anterior (data URL PNG) para continuar editando. */
  initial: string | null
  onCancel: () => void
  /** PNG com a área pintada no canal alfa (opaco = regenerar). null se nada foi pintado. */
  onDone: (mask: string | null) => void
}

const MAX_SIDE = 2048 // resolução máxima da máscara; o servidor reamostra para o tamanho da imagem

/** Editor de máscara: pinte com o pincel a área que a IA deve regenerar. */
export function MaskEditor({ image, initial, onCancel, onDone }: MaskEditorProps) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [brush, setBrush] = useState(48)
  const [erase, setErase] = useState(false)
  const last = useRef<{ x: number; y: number } | null>(null)
  const area = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState({ w: 0, h: 0 })
  const k = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
  const cw = Math.round(image.width * k)
  const ch = Math.round(image.height * k)

  useEffect(() => {
    const ctx = canvas.current?.getContext('2d')
    if (!ctx || !initial) return
    const im = new Image()
    im.onload = () => ctx.drawImage(im, 0, 0, cw, ch)
    im.src = initial
  }, [initial, cw, ch])

  // tamanho exibido: a imagem inteira cabendo na área (mesma proporção para imagem e máscara)
  useEffect(() => {
    const el = area.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => {
      const s = Math.min(e.contentRect.width / image.width, e.contentRect.height / image.height)
      setBox({ w: Math.floor(image.width * s), h: Math.floor(image.height * s) })
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [image.width, image.height])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onCancel])

  const point = (e: React.PointerEvent) => {
    const r = canvas.current!.getBoundingClientRect()
    return { x: ((e.clientX - r.left) / r.width) * cw, y: ((e.clientY - r.top) / r.height) * ch, scale: cw / r.width }
  }

  const draw = (e: React.PointerEvent) => {
    const ctx = canvas.current?.getContext('2d')
    if (!ctx) return
    const p = point(e)
    ctx.globalCompositeOperation = erase ? 'destination-out' : 'source-over'
    ctx.strokeStyle = ctx.fillStyle = '#a78bfa'
    ctx.lineWidth = brush * p.scale
    ctx.lineCap = ctx.lineJoin = 'round'
    ctx.beginPath()
    const from = last.current ?? p
    ctx.moveTo(from.x, from.y)
    ctx.lineTo(p.x, p.y)
    ctx.stroke()
    last.current = p
  }

  const finish = () => {
    const c = canvas.current
    if (!c) return
    const data = c.getContext('2d')!.getImageData(0, 0, cw, ch).data
    let painted = false
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 127) {
        painted = true
        break
      }
    }
    onDone(painted ? c.toDataURL('image/png') : null)
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/85 p-4" role="dialog" aria-label="Editor de máscara">
      <div className="mb-3 flex flex-wrap items-center gap-3 text-xs text-muted">
        <span className="font-semibold text-fg">Pinte a área a ser regenerada</span>
        <Button size="sm" variant="toggle" data-active={!erase} onClick={() => setErase(false)}>
          <Brush /> Pincel
        </Button>
        <Button size="sm" variant="toggle" data-active={erase} onClick={() => setErase(true)}>
          <Eraser /> Borracha
        </Button>
        <label className="flex items-center gap-2">
          Tamanho {brush}px
          <input type="range" min={4} max={300} value={brush} onChange={(e) => setBrush(Number(e.target.value))} className="w-36 accent-[var(--color-accent)]" />
        </label>
        <Button size="sm" variant="ghost" onClick={() => canvas.current?.getContext('2d')?.clearRect(0, 0, cw, ch)}>
          <RotateCcw /> Limpar
        </Button>
        <div className="ml-auto flex gap-2">
          <Button size="sm" variant="ghost" onClick={onCancel}>
            <X /> Cancelar
          </Button>
          <Button size="sm" variant="primary" onClick={finish}>
            Usar máscara
          </Button>
        </div>
      </div>
      <div ref={area} className="flex min-h-0 flex-1 items-center justify-center">
        <div className="relative" style={{ width: box.w, height: box.h }}>
          <img src={image.url} alt="" draggable={false} className="absolute inset-0 size-full select-none" />
          <canvas
            ref={canvas}
            width={cw}
            height={ch}
            className="absolute inset-0 size-full cursor-crosshair touch-none opacity-60"
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId)
              last.current = null
              draw(e)
            }}
            onPointerMove={(e) => e.buttons === 1 && draw(e)}
            onPointerUp={() => (last.current = null)}
          />
        </div>
      </div>
    </div>
  )
}
