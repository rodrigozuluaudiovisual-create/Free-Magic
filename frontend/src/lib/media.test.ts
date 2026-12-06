import { describe, expect, it } from 'vitest'
import { sniffImageFormat } from './media'
import { detectPlatform, formatBytes, formatDuration } from './utils'

const bytes = (...b: number[]) => new Uint8Array([...b, ...new Array(16).fill(0)].slice(0, 16))

describe('sniffImageFormat', () => {
  it('reconhece formatos pelos magic bytes', () => {
    expect(sniffImageFormat(bytes(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a))).toBe('PNG')
    expect(sniffImageFormat(bytes(0xff, 0xd8, 0xff, 0xe0))).toBe('JPEG')
    expect(sniffImageFormat(bytes(0x52, 0x49, 0x46, 0x46, 1, 2, 3, 4, 0x57, 0x45, 0x42, 0x50))).toBe('WEBP')
    expect(sniffImageFormat(bytes(0x49, 0x49, 0x2a, 0x00))).toBe('TIFF')
    expect(sniffImageFormat(bytes(0x4d, 0x4d, 0x00, 0x2a))).toBe('TIFF')
    expect(sniffImageFormat(bytes(0x47, 0x49, 0x46, 0x38))).toBe('GIF')
  })

  it('rejeita arquivos que não são imagens, mesmo com extensão de imagem', () => {
    expect(sniffImageFormat(new TextEncoder().encode('<html>not an image'))).toBeNull()
    expect(sniffImageFormat(bytes(0x4d, 0x5a))).toBeNull() // executável Windows (MZ)
    // RIFF que não é WEBP (ex.: WAV)
    expect(sniffImageFormat(bytes(0x52, 0x49, 0x46, 0x46, 1, 2, 3, 4, 0x57, 0x41, 0x56, 0x45))).toBeNull()
  })
})

describe('formatBytes', () => {
  it('formata unidades', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(5 * 1024 ** 3)).toBe('5.0 GB')
    expect(formatBytes(-1)).toBe('—')
  })
})

describe('detectPlatform', () => {
  it('identifica Windows e macOS pelo user agent do WebView', () => {
    expect(detectPlatform('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Edg/120')).toBe('windows')
    expect(detectPlatform('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15')).toBe('macos')
    expect(detectPlatform('Something')).toBe('unknown')
  })
})

describe('formatDuration', () => {
  it('formata segundos, minutos e horas', () => {
    expect(formatDuration(null)).toBe('—')
    expect(formatDuration(4.25)).toBe('4.3 s')
    expect(formatDuration(185)).toBe('3 min 05 s')
    expect(formatDuration(3720)).toBe('1 h 02 min')
  })
})
