import { Columns2, ImagePlus, Layers, X } from 'lucide-react'
import { type ReactNode, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Tip } from '@/components/ui/tooltip'
import { ImageViewer } from '@/components/viewer/ImageViewer'
import { ModuleStatus } from '@/components/workspace/ModuleStatus'
import { IS_DESKTOP, pickImageFiles } from '@/lib/desktop'
import { type LoadedImage, SUPPORTED_IMAGE_ACCEPT } from '@/lib/media'
import type { ModuleDef } from '@/lib/modules'
import { cn, formatBytes } from '@/lib/utils'

export type Slot = 'primary' | 'secondary'

interface ImageWorkspaceProps {
  module: ModuleDef
  primary: LoadedImage | null
  secondary: LoadedImage | null
  compare: boolean
  error: string | null
  onFiles: (files: File[], slot: Slot) => void
  onClear: () => void
  onToggleCompare: () => void
  onDismissError: () => void
  onError: (message: string) => void
  /** Controles do módulo (quando o motor existe de verdade). */
  controls?: ReactNode
}

/**
 * Área central + inspetor dos módulos de imagem.
 * Na Fase 1 a abertura de arquivos é local (o arquivo não sai do computador); na Fase 2 o seletor
 * passa a ser o diálogo nativo do Tauri e, na Fase 3, os arquivos são registrados na biblioteca.
 */
export function ImageWorkspace(props: ImageWorkspaceProps) {
  const { module, primary, secondary, compare, error } = props
  const primaryInput = useRef<HTMLInputElement>(null)
  const secondaryInput = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)

  const pick = (slot: Slot) => {
    if (!IS_DESKTOP) {
      ;(slot === 'primary' ? primaryInput : secondaryInput).current?.click()
      return
    }
    // App desktop: diálogo nativo do sistema; na imagem principal permite escolher duas (antes/depois)
    pickImageFiles(slot === 'primary')
      .then((files) => files.length && props.onFiles(files, slot))
      .catch((e) => props.onError(e instanceof Error ? e.message : String(e)))
  }

  const onInput = (slot: Slot) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    e.target.value = '' // permite reabrir o mesmo arquivo
    if (files.length) props.onFiles(files, slot)
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const files = Array.from(e.dataTransfer.files)
    if (files.length) props.onFiles(files, 'primary')
  }

  return (
    <div className="flex min-w-0 flex-1">
      <input ref={primaryInput} type="file" accept={SUPPORTED_IMAGE_ACCEPT} hidden onChange={onInput('primary')} />
      <input ref={secondaryInput} type="file" accept={SUPPORTED_IMAGE_ACCEPT} hidden onChange={onInput('secondary')} />

      {/* Centro */}
      <div
        className="relative flex min-w-0 flex-1 flex-col"
        onDragOver={(e) => {
          e.preventDefault()
          setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
      >
        <div className="flex h-10 shrink-0 items-center gap-1.5 border-b border-line bg-panel px-2">
          <Button size="sm" variant="secondary" onClick={() => pick('primary')}>
            <ImagePlus /> Abrir imagem
          </Button>
          <Tip label="Carregar uma segunda imagem para comparar com a primeira">
            <Button size="sm" variant="ghost" onClick={() => pick('secondary')} disabled={!primary}>
              <Layers /> Imagem de comparação
            </Button>
          </Tip>
          <Tip label={secondary ? 'Comparação antes/depois com divisor' : 'Carregue uma imagem de comparação primeiro'}>
            <span>
              <Button size="sm" variant="toggle" data-active={compare && !!secondary} onClick={props.onToggleCompare} disabled={!secondary}>
                <Columns2 /> Comparar
              </Button>
            </span>
          </Tip>
          <div className="flex-1" />
          {primary && (
            <Tip label="Fechar imagens">
              <Button size="icon-sm" variant="ghost" onClick={props.onClear} aria-label="Fechar imagens">
                <X />
              </Button>
            </Tip>
          )}
        </div>

        {error && (
          <div role="alert" className="flex animate-fade-in items-center gap-2 border-b border-danger/30 bg-danger/10 px-3 py-1.5 text-xs text-danger">
            <span className="flex-1">{error}</span>
            <Button size="icon-sm" variant="ghost" onClick={props.onDismissError} aria-label="Dispensar erro">
              <X />
            </Button>
          </div>
        )}

        <div className="relative min-h-0 flex-1">
          {primary ? (
            <ImageViewer key={primary.url} primary={primary} secondary={secondary} compare={compare} />
          ) : (
            <EmptyState onOpen={() => pick('primary')} />
          )}
          <div
            className={cn(
              'pointer-events-none absolute inset-3 rounded-xl border-2 border-dashed border-accent bg-accent-glow transition-opacity duration-150',
              dragOver ? 'opacity-100' : 'opacity-0',
            )}
          />
        </div>
      </div>

      {/* Inspetor */}
      <aside className="flex w-[300px] shrink-0 flex-col gap-6 overflow-y-auto border-l border-line bg-panel p-4">
        <section className="space-y-3">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Arquivo</h3>
          {primary ? (
            <>
              <FileInfo label={secondary ? 'Antes' : 'Imagem'} image={primary} />
              {secondary && <FileInfo label="Depois" image={secondary} />}
            </>
          ) : (
            <p className="text-xs text-subtle">Nenhuma imagem aberta.</p>
          )}
        </section>
        {props.controls}
        <ModuleStatus module={module} />
      </aside>
    </div>
  )
}

function EmptyState({ onOpen }: { onOpen: () => void }) {
  return (
    <div className="flex size-full items-center justify-center bg-canvas">
      <div className="flex animate-rise flex-col items-center text-center">
        <div className="mb-4 flex size-16 items-center justify-center rounded-2xl border border-line bg-panel shadow-[0_0_40px_-10px_var(--color-accent)]">
          <ImagePlus className="size-7 text-accent-soft" strokeWidth={1.5} />
        </div>
        <h2 className="text-sm font-semibold text-fg">Arraste uma imagem para cá</h2>
        <p className="mt-1 max-w-xs text-xs text-muted">PNG, JPEG, WEBP, TIFF, BMP ou GIF. Tudo fica no seu computador; com o backend conectado, a imagem é guardada na biblioteca como original. Selecione duas para comparar.</p>
        <Button className="mt-5" variant="primary" onClick={onOpen}>
          <ImagePlus /> Abrir imagem
        </Button>
      </div>
    </div>
  )
}

function FileInfo({ label, image }: { label: string; image: LoadedImage }) {
  const mp = (image.width * image.height) / 1_000_000
  return (
    <div className="space-y-2 rounded-lg border border-line bg-elevated/60 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-accent-soft">{label}</span>
        <span className="truncate text-[11px] text-muted" title={image.file.name}>
          {image.file.name}
        </span>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-subtle">Resolução</dt>
        <dd className="text-right font-mono tabular-nums text-fg">
          {image.width} × {image.height}
        </dd>
        <dt className="text-subtle">Megapixels</dt>
        <dd className="text-right font-mono tabular-nums text-fg">{mp.toFixed(2)} MP</dd>
        <dt className="text-subtle">Tamanho</dt>
        <dd className="text-right font-mono tabular-nums text-fg">{formatBytes(image.sizeBytes)}</dd>
        <dt className="text-subtle">Formato</dt>
        <dd className="text-right font-mono text-fg">{image.format}</dd>
        {image.library && (
          <>
            <dt className="text-subtle">Biblioteca</dt>
            <dd
              className={cn(
                'text-right',
                image.library.state === 'error' ? 'text-danger' : image.library.state === 'saved' ? 'text-ok' : 'text-muted',
              )}
              title={image.library.state === 'error' ? image.library.message : undefined}
            >
              {image.library.state === 'importing'
                ? 'Salvando…'
                : image.library.state === 'saved'
                  ? image.library.role === 'processed'
                    ? 'Arquivo processado'
                    : image.library.duplicate
                    ? 'Já estava salva'
                    : 'Salva como original'
                  : 'Erro ao salvar'}
            </dd>
          </>
        )}
      </dl>
      {image.library?.state === 'error' && <p className="text-[11px] text-danger">{image.library.message}</p>}
    </div>
  )
}
