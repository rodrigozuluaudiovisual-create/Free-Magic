import { useEffect, useState } from 'react'
import type { ApiClient } from '@/lib/api'

/** Object URL de um arquivo da biblioteca (busca autenticada); revogado ao desmontar. */
export function useAssetUrl(api: ApiClient | null, assetId: string | null, variant: 'thumbnail' | 'preview' | 'file') {
  const [state, setState] = useState<{ key: string; url: string | null; error: string | null }>({
    key: '',
    url: null,
    error: null,
  })
  const key = api && assetId ? `${assetId}:${variant}` : ''

  useEffect(() => {
    if (!api || !assetId) return
    let url: string | null = null
    let cancelled = false
    api
      .assetBlob(assetId, variant)
      .then((blob) => {
        if (cancelled) return
        url = URL.createObjectURL(blob)
        setState({ key: `${assetId}:${variant}`, url, error: null })
      })
      .catch((e) => !cancelled && setState({ key: `${assetId}:${variant}`, url: null, error: String(e?.message ?? e) }))
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [api, assetId, variant])

  // Ignora resultados de uma chave anterior
  return state.key === key ? { url: state.url, error: state.error } : { url: null, error: null }
}
