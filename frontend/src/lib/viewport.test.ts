import { describe, expect, it } from 'vitest'
import { MAX_SCALE, MIN_SCALE, centered, clampScale, fitToContainer, toImageCoords, zoomAt } from './viewport'

describe('fitToContainer', () => {
  it('reduz imagens maiores que a área e centraliza', () => {
    const v = fitToContainer({ width: 4000, height: 2000 }, { width: 1048, height: 848 }, 24)
    expect(v.scale).toBeCloseTo(0.25)
    expect(v.x).toBeCloseTo((1048 - 1000) / 2)
    expect(v.y).toBeCloseTo((848 - 500) / 2)
  })

  it('não amplia imagens pequenas por padrão', () => {
    expect(fitToContainer({ width: 100, height: 100 }, { width: 1000, height: 1000 }).scale).toBe(1)
  })

  it('amplia quando permitido', () => {
    expect(fitToContainer({ width: 100, height: 100 }, { width: 1048, height: 1048 }, 24, true).scale).toBeCloseTo(10)
  })

  it('lida com dimensões inválidas sem NaN', () => {
    expect(fitToContainer({ width: 0, height: 0 }, { width: 100, height: 100 })).toEqual({ scale: 1, x: 0, y: 0 })
  })
})

describe('zoomAt', () => {
  it('mantém o pixel sob o cursor fixo', () => {
    const view = { scale: 0.5, x: 30, y: -12 }
    const cursor = { x: 400, y: 260 }
    const before = toImageCoords(view, cursor.x, cursor.y)
    const after = toImageCoords(zoomAt(view, 3, cursor.x, cursor.y), cursor.x, cursor.y)
    expect(after.x).toBeCloseTo(before.x)
    expect(after.y).toBeCloseTo(before.y)
  })

  it('respeita os limites de escala', () => {
    expect(zoomAt({ scale: 30, x: 0, y: 0 }, 10, 0, 0).scale).toBe(MAX_SCALE)
    expect(zoomAt({ scale: 0.03, x: 0, y: 0 }, 0.01, 0, 0).scale).toBe(MIN_SCALE)
    expect(clampScale(Number.MAX_VALUE)).toBe(MAX_SCALE)
  })
})

describe('centered', () => {
  it('centraliza em 100%', () => {
    expect(centered({ width: 200, height: 100 }, { width: 1000, height: 500 }, 1)).toEqual({ scale: 1, x: 400, y: 200 })
  })
})
