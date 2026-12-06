/**
 * Matemática do visualizador (zoom/pan/ajuste), isolada da UI para ser testável.
 * Convenção: a imagem é desenhada com `translate(x, y) scale(s)` e origem no canto superior esquerdo.
 */

export interface Size {
  width: number
  height: number
}

export interface Viewport {
  scale: number
  x: number
  y: number
}

export const MIN_SCALE = 0.02
export const MAX_SCALE = 32

export function clampScale(scale: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale))
}

/** Ajusta a imagem inteira à área visível, centralizada, com margem. Não amplia além de 100% por padrão. */
export function fitToContainer(image: Size, container: Size, padding = 24, allowUpscale = false): Viewport {
  if (image.width <= 0 || image.height <= 0 || container.width <= 0 || container.height <= 0) {
    return { scale: 1, x: 0, y: 0 }
  }
  const availW = Math.max(1, container.width - padding * 2)
  const availH = Math.max(1, container.height - padding * 2)
  let scale = Math.min(availW / image.width, availH / image.height)
  if (!allowUpscale) scale = Math.min(scale, 1)
  scale = clampScale(scale)
  return centered(image, container, scale)
}

/** Centraliza a imagem em uma escala específica (ex.: 100%). */
export function centered(image: Size, container: Size, scale: number): Viewport {
  const s = clampScale(scale)
  return {
    scale: s,
    x: (container.width - image.width * s) / 2,
    y: (container.height - image.height * s) / 2,
  }
}

/**
 * Zoom mantendo fixo o ponto sob o cursor (px, py em coordenadas do container).
 * O pixel da imagem sob o cursor permanece sob o cursor após o zoom.
 */
export function zoomAt(view: Viewport, factor: number, px: number, py: number): Viewport {
  const scale = clampScale(view.scale * factor)
  const k = scale / view.scale
  return {
    scale,
    x: px - (px - view.x) * k,
    y: py - (py - view.y) * k,
  }
}

/** Converte um ponto do container para coordenadas de pixel da imagem. */
export function toImageCoords(view: Viewport, px: number, py: number): { x: number; y: number } {
  return { x: (px - view.x) / view.scale, y: (py - view.y) / view.scale }
}
