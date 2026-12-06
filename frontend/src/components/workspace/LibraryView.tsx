import { Columns2, Download, Eye, FolderCog, ImageOff, ImagePlus, Loader2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tip } from '@/components/ui/tooltip'
import { BackendGate } from '@/components/workspace/BackendGate'
import type { Asset, AssetRole, ExportFormat } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import { IS_DESKTOP, pickDirectory, pickImageFiles } from '@/lib/desktop'
import { SUPPORTED_IMAGE_ACCEPT, SUPPORTED_VIDEO_ACCEPT } from '@/lib/media'
import { useAssetUrl } from '@/lib/useAssetUrl'
import { cn, formatBytes } from '@/lib/utils'

interface LibraryViewProps {
  /** Abre o arquivo no visualizador; `compareWith` vira a imagem "depois". */
  onOpenAsset: (asset: Asset, compareWith?: Asset) => void
}

type Filter = 'all' | AssetRole

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'Tudo' },
  { id: 'original', label: 'Originais' },
  { id: 'processed', label: 'Processados' },
]

export function LibraryView(props: LibraryViewProps) {
  return (
    <BackendGate>
      <Library {...props} />
    </BackendGate>
  )
}

function Library({ onOpenAsset }: LibraryViewProps) {
  const { api, libraryVersion, bumpLibrary } = useBackend()
  const [filter, setFilter] = useState<Filter>('all')
  const [assets, setAssets] = useState<Asset[] | null>(null)
  const [libraryDir, setLibraryDir] = useState<string>('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!api) return
    let cancelled = false
    Promise.all([api.listAssets(filter === 'all' ? undefined : filter), api.systemInfo()])
      .then(([list, info]) => {
        if (cancelled) return
        setAssets(list)
        setLibraryDir(info.libraryDir)
      })
      .catch((e) => !cancelled && setNotice({ tone: 'error', text: String(e.message ?? e) }))
    return () => {
      cancelled = true
    }
  }, [api, filter, libraryVersion])

  const importFiles = useCallback(
    async (files: File[]) => {
      if (!api || files.length === 0) return
      setBusy(`Importando ${files.length} arquivo(s)…`)
      let ok = 0
      let dup = 0
      const errors: string[] = []
      for (const f of files) {
        try {
          const r = await api.importFile(f)
          if (r.duplicate) dup++
          else ok++
        } catch (e) {
          errors.push(`${f.name}: ${e instanceof Error ? e.message : e}`)
        }
      }
      setBusy(null)
      bumpLibrary()
      setNotice(
        errors.length
          ? { tone: 'error', text: errors.join(' · ') }
          : { tone: 'ok', text: `${ok} importado(s)${dup ? `, ${dup} já estava(m) na biblioteca` : ''}.` },
      )
    },
    [api, bumpLibrary],
  )

  const pickImport = () => {
    if (!IS_DESKTOP) return fileInput.current?.click()
    pickImageFiles(true)
      .then(importFiles)
      .catch((e) => setNotice({ tone: 'error', text: String(e) }))
  }

  const changeFolder = async () => {
    if (!api) return
    try {
      const path = await pickDirectory('Escolha a pasta da biblioteca FREE MAGIC')
      if (!path) return
      const r = await api.setLibraryDir(path)
      setLibraryDir(r.libraryDir)
      setNotice({ tone: 'ok', text: `Novos arquivos serão salvos em ${r.libraryDir}. Os existentes permanecem onde estão.` })
    } catch (e) {
      setNotice({ tone: 'error', text: e instanceof Error ? e.message : String(e) })
    }
  }

  const selected = assets?.find((a) => a.id === selectedId) ?? null

  return (
    <div className="flex min-w-0 flex-1">
      <input
        ref={fileInput}
        type="file"
        multiple
        hidden
        accept={`${SUPPORTED_IMAGE_ACCEPT},${SUPPORTED_VIDEO_ACCEPT}`}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? [])
          e.target.value = ''
          void importFiles(files)
        }}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-10 shrink-0 items-center gap-1.5 border-b border-line bg-panel px-2">
          <Button size="sm" variant="secondary" onClick={pickImport} disabled={!!busy}>
            <ImagePlus /> Importar imagens
          </Button>
          {IS_DESKTOP && (
            <Tip label="Escolher onde a biblioteca guarda novos arquivos">
              <Button size="sm" variant="ghost" onClick={changeFolder}>
                <FolderCog /> Alterar pasta
              </Button>
            </Tip>
          )}
          <div className="mx-1 h-4 w-px bg-line" />
          {FILTERS.map((f) => (
            <Button key={f.id} size="sm" variant="toggle" data-active={filter === f.id} onClick={() => setFilter(f.id)}>
              {f.label}
            </Button>
          ))}
          <div className="flex-1" />
          <span className="max-w-[45%] truncate font-mono text-[11px] text-subtle select-text" title={libraryDir}>
            {libraryDir}
          </span>
        </div>

        {(busy || notice) && (
          <div
            role="status"
            className={cn(
              'flex animate-fade-in items-center gap-2 border-b px-3 py-1.5 text-xs',
              busy ? 'border-line bg-elevated text-muted' : notice?.tone === 'ok' ? 'border-ok/30 bg-ok/10 text-ok' : 'border-danger/30 bg-danger/10 text-danger',
            )}
          >
            {busy && <Loader2 className="size-3.5 animate-spin" />}
            <span className="flex-1">{busy ?? notice?.text}</span>
            {!busy && (
              <button type="button" className="text-subtle hover:text-fg" onClick={() => setNotice(null)} aria-label="Dispensar">
                ✕
              </button>
            )}
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-4">
          {assets === null ? (
            <div className="flex h-full items-center justify-center text-subtle">
              <Loader2 className="size-5 animate-spin" />
            </div>
          ) : assets.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <ImagePlus className="mb-3 size-8 text-subtle" strokeWidth={1.5} />
              <p className="text-sm text-fg">Nenhum arquivo aqui ainda</p>
              <p className="mt-1 max-w-xs text-xs text-muted">
                Importe imagens ou abra uma imagem em qualquer módulo — ela é guardada automaticamente como original.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-3">
              {assets.map((a) => (
                <AssetCard key={a.id} asset={a} selected={a.id === selectedId} onSelect={() => setSelectedId(a.id)} onOpen={() => onOpenAsset(a)} />
              ))}
            </div>
          )}
        </div>
      </div>

      <aside className="flex w-[300px] shrink-0 flex-col gap-5 overflow-y-auto border-l border-line bg-panel p-4">
        {selected ? (
          <AssetDetails key={selected.id} asset={selected} onOpenAsset={onOpenAsset} onNotice={setNotice} />
        ) : (
          <p className="text-xs text-subtle">Selecione um arquivo para ver detalhes, abrir no visualizador ou exportar.</p>
        )}
      </aside>
    </div>
  )
}

function AssetCard({ asset, selected, onSelect, onOpen }: { asset: Asset; selected: boolean; onSelect: () => void; onOpen: () => void }) {
  const { api } = useBackend()
  const { url } = useAssetUrl(asset.exists ? api : null, asset.id, 'thumbnail')
  return (
    <button
      type="button"
      onClick={onSelect}
      onDoubleClick={onOpen}
      className={cn(
        'group flex cursor-default flex-col overflow-hidden rounded-lg border bg-panel text-left transition-all duration-150',
        selected ? 'border-accent shadow-[0_0_0_1px_var(--color-accent),0_8px_24px_-12px_var(--color-accent)]' : 'border-line hover:border-line-strong',
      )}
    >
      <div className="bg-checker relative flex aspect-square items-center justify-center overflow-hidden">
        {!asset.exists ? (
          <ImageOff className="size-6 text-subtle" />
        ) : url ? (
          <img src={url} alt="" className="size-full animate-fade-in object-contain" draggable={false} />
        ) : (
          <Loader2 className="size-4 animate-spin text-subtle" />
        )}
        <Badge tone={asset.role === 'processed' ? 'accent' : 'neutral'} className="absolute left-1.5 top-1.5">
          {asset.role === 'processed' ? 'Processado' : 'Original'}
        </Badge>
      </div>
      <div className="space-y-0.5 p-2">
        <div className="truncate text-xs text-fg" title={asset.name}>
          {asset.name}
        </div>
        <div className="truncate font-mono text-[10px] text-subtle">
          {asset.width}×{asset.height} · {asset.format} · {formatBytes(asset.size_bytes)}
        </div>
      </div>
    </button>
  )
}

function AssetDetails({
  asset,
  onOpenAsset,
  onNotice,
}: {
  asset: Asset
  onOpenAsset: LibraryViewProps['onOpenAsset']
  onNotice: (n: { tone: 'ok' | 'error'; text: string }) => void
}) {
  const { api } = useBackend()
  const [format, setFormat] = useState<ExportFormat>('png')
  const [quality, setQuality] = useState(92)
  const [submitting, setSubmitting] = useState(false)
  const [parent, setParent] = useState<Asset | null>(null)

  useEffect(() => {
    if (!api || !asset.parent_id) return
    let cancelled = false
    api
      .getAsset(asset.parent_id)
      .then((p) => !cancelled && setParent(p))
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [api, asset.parent_id])

  const exportAsset = async () => {
    if (!api) return
    setSubmitting(true)
    try {
      await api.createJob('export', asset.id, format === 'jpeg' ? { format, quality } : { format })
      onNotice({ tone: 'ok', text: `Exportação para ${format.toUpperCase()} adicionada à fila.` })
    } catch (e) {
      onNotice({ tone: 'error', text: e instanceof Error ? e.message : String(e) })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <section className="space-y-3">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Arquivo</h3>
        <div className="text-sm break-words text-fg">{asset.name}</div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
          <dt className="text-subtle">Tipo</dt>
          <dd className="text-right text-fg">{asset.role === 'processed' ? 'Processado' : 'Original'}</dd>
          <dt className="text-subtle">Resolução</dt>
          <dd className="text-right font-mono text-fg">
            {asset.width} × {asset.height}
          </dd>
          <dt className="text-subtle">Tamanho</dt>
          <dd className="text-right font-mono text-fg">{formatBytes(asset.size_bytes)}</dd>
          <dt className="text-subtle">Formato</dt>
          <dd className="text-right font-mono text-fg">{asset.format}</dd>
          <dt className="text-subtle">Adicionado</dt>
          <dd className="text-right text-fg">{new Date(asset.created_at).toLocaleString('pt-BR')}</dd>
          {parent && (
            <>
              <dt className="text-subtle">Origem</dt>
              <dd className="truncate text-right text-fg" title={parent.name}>
                {parent.name}
              </dd>
            </>
          )}
        </dl>
        <p className="break-all rounded border border-line bg-elevated/60 p-2 font-mono text-[10px] text-subtle select-text">{asset.path}</p>
        {!asset.exists && <p className="text-xs text-danger">O arquivo não existe mais neste caminho.</p>}
      </section>

      {asset.exists && (
        <section className="space-y-2">
          <Button className="w-full" variant="secondary" onClick={() => onOpenAsset(asset)}>
            <Eye /> Abrir no visualizador
          </Button>
          {parent?.exists && (
            <Button className="w-full" variant="secondary" onClick={() => onOpenAsset(parent, asset)}>
              <Columns2 /> Comparar com o original
            </Button>
          )}
        </section>
      )}

      {asset.exists && (
        <section className="space-y-3">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Exportar</h3>
          <div className="grid grid-cols-3 gap-1">
            {(['png', 'jpeg', 'tiff'] as const).map((f) => (
              <Button key={f} size="sm" variant="toggle" data-active={format === f} onClick={() => setFormat(f)}>
                {f.toUpperCase()}
              </Button>
            ))}
          </div>
          {format === 'jpeg' && (
            <label className="block space-y-1.5 text-xs text-muted">
              <span className="flex justify-between">
                Qualidade <span className="font-mono text-fg">{quality}</span>
              </span>
              <input
                type="range"
                min={50}
                max={100}
                value={quality}
                onChange={(e) => setQuality(Number(e.target.value))}
                className="w-full accent-[var(--color-accent)]"
              />
            </label>
          )}
          <Button className="w-full" variant="primary" onClick={exportAsset} disabled={submitting}>
            {submitting ? <Loader2 className="animate-spin" /> : <Download />} Exportar como {format.toUpperCase()}
          </Button>
          <p className="text-[11px] leading-relaxed text-subtle">
            O arquivo exportado é salvo em “processados” na biblioteca. Acompanhe na Fila.
          </p>
        </section>
      )}
    </>
  )
}
