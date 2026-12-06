/**
 * Ponte com o shell desktop (Tauri 2). Quando a UI roda no navegador (desenvolvimento),
 * `IS_DESKTOP` é falso e os componentes usam alternativas web (ex.: <input type="file">).
 */
import { invoke, isTauri } from '@tauri-apps/api/core'
import { useEffect, useState } from 'react'
import { type Platform, detectPlatform } from '@/lib/utils'

export const IS_DESKTOP = isTauri()

export interface PlatformInfo {
  os: string
  arch: string
  appVersion: string
  appDataDir: string | null
  defaultLibraryDir: string | null
}

interface PickedFile {
  id: number
  name: string
  sizeBytes: number
}

export function getPlatformInfo(): Promise<PlatformInfo> {
  return invoke<PlatformInfo>('get_platform_info')
}

/**
 * Abre o diálogo nativo e devolve os arquivos escolhidos como `File`.
 * A leitura é feita pelo Rust (IDs de uso único); a UI nunca informa caminhos.
 * Retorna lista vazia se o usuário cancelar.
 */
export async function pickImageFiles(multiple: boolean): Promise<File[]> {
  const picked = await invoke<PickedFile[]>('pick_images', { multiple })
  return Promise.all(
    picked.map(async (p) => {
      const buf = await invoke<ArrayBuffer>('read_picked_file', { id: p.id })
      return new File([buf], p.name)
    }),
  )
}

/** Diálogo nativo de pasta. Retorna null se o usuário cancelar. */
export function pickDirectory(title: string): Promise<string | null> {
  return invoke<string | null>('pick_directory', { title })
}

export function normalizePlatform(os: string): Platform {
  if (os === 'windows' || os === 'macos' || os === 'linux') return os
  return 'unknown'
}

/** Informações de plataforma: do Rust no app desktop; do user agent no navegador. */
export function usePlatformInfo(): { platform: Platform; info: PlatformInfo | null } {
  const [info, setInfo] = useState<PlatformInfo | null>(null)
  useEffect(() => {
    if (!IS_DESKTOP) return
    getPlatformInfo()
      .then(setInfo)
      .catch((e) => console.error('get_platform_info falhou', e))
  }, [])
  const platform = info ? normalizePlatform(info.os) : detectPlatform(navigator.userAgent)
  return { platform, info }
}
