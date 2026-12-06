/**
 * Leitura de metadados de imagens abertas localmente (sem envio a nenhum servidor).
 * O formato é identificado pelos bytes iniciais (magic bytes), não pela extensão.
 */

export interface LoadedImage {
  file: File
  url: string // object URL — deve ser revogado com URL.revokeObjectURL ao descartar
  width: number
  height: number
  format: string
  sizeBytes: number
  /** Estado na biblioteca interna (importação automática quando o backend está conectado). */
  library?: { state: 'importing' } | { state: 'saved'; assetId: string; duplicate: boolean; role?: 'original' | 'processed' } | { state: 'error'; message: string }
}

export const SUPPORTED_IMAGE_ACCEPT = 'image/png,image/jpeg,image/webp,image/tiff,image/bmp,image/gif'
export const SUPPORTED_VIDEO_ACCEPT = 'video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.mov,.mkv,.webm,.avi'

/** Identifica o formato da imagem pelos primeiros bytes. Retorna null se não reconhecido. */
export function sniffImageFormat(bytes: Uint8Array): string | null {
  const b = bytes
  const starts = (...sig: number[]) => sig.every((v, i) => b[i] === v)
  if (starts(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)) return 'PNG'
  if (starts(0xff, 0xd8, 0xff)) return 'JPEG'
  if (starts(0x52, 0x49, 0x46, 0x46) && b[8] === 0x57 && b[9] === 0x45 && b[10] === 0x42 && b[11] === 0x50) return 'WEBP'
  if (starts(0x49, 0x49, 0x2a, 0x00) || starts(0x4d, 0x4d, 0x00, 0x2a)) return 'TIFF'
  if (starts(0x42, 0x4d)) return 'BMP'
  if (starts(0x47, 0x49, 0x46, 0x38)) return 'GIF'
  return null
}

/** A imagem é válida, mas o WebView não consegue exibi-la diretamente (ex.: TIFF). */
export class UndecodableImage extends Error {
  readonly file: File
  readonly format: string
  constructor(file: File, format: string) {
    super(`O visualizador não exibe ${format} diretamente: "${file.name}" precisa do backend local para gerar a pré-visualização.`)
    this.file = file
    this.format = format
  }
}

export async function loadImageFile(file: File): Promise<LoadedImage> {
  const head = new Uint8Array(await file.slice(0, 16).arrayBuffer())
  const format = sniffImageFormat(head)
  if (!format) throw new Error(`"${file.name}" não é uma imagem suportada (PNG, JPEG, WEBP, TIFF, BMP, GIF).`)

  const url = URL.createObjectURL(file)
  try {
    const { width, height } = await decodeDimensions(url)
    return { file, url, width, height, format, sizeBytes: file.size }
  } catch {
    URL.revokeObjectURL(url)
    // TIFF não é decodificado nativamente pelo WebView; o chamador pode pedir uma pré-visualização ao backend.
    throw new UndecodableImage(file, format)
  }
}

/** Monta uma LoadedImage a partir de um Blob exibível (ex.: pré-visualização PNG gerada pelo backend). */
export async function loadedFromBlob(file: File, displayBlob: Blob, format: string): Promise<LoadedImage> {
  const url = URL.createObjectURL(displayBlob)
  try {
    const { width, height } = await decodeDimensions(url)
    return { file, url, width, height, format, sizeBytes: file.size }
  } catch (e) {
    URL.revokeObjectURL(url)
    throw e
  }
}

function decodeDimensions(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve({ width: img.naturalWidth, height: img.naturalHeight })
    img.onerror = () => reject(new Error('decode'))
    img.src = url
  })
}
