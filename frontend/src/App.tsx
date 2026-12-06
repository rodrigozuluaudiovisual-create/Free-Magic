import { useCallback, useEffect, useRef, useState } from 'react'
import { Sidebar } from '@/components/layout/Sidebar'
import { StatusBar } from '@/components/layout/StatusBar'
import { TopBar } from '@/components/layout/TopBar'
import { TooltipProvider } from '@/components/ui/tooltip'
import { ImageWorkspace, type Slot } from '@/components/workspace/ImageWorkspace'
import { LibraryView } from '@/components/workspace/LibraryView'
import { ModulePlaceholder } from '@/components/workspace/ModulePlaceholder'
import { EnginesView } from '@/components/workspace/EnginesView'
import { EditorPanel } from '@/components/workspace/EditorPanel'
import { VideoView } from '@/components/workspace/VideoView'
import { PromptEditPanel } from '@/components/workspace/PromptEditPanel'
import { GeneratorPanel } from '@/components/workspace/GeneratorPanel'
import { QueueView } from '@/components/workspace/QueueView'
import { UpscalePanel } from '@/components/workspace/UpscalePanel'
import type { Asset } from '@/lib/api'
import { BackendProvider, useBackend } from '@/lib/backend'
import { type LoadedImage, UndecodableImage, loadImageFile, loadedFromBlob } from '@/lib/media'
import { MODULE_BY_ID, type ModuleId } from '@/lib/modules'

export default function App() {
  return (
    <TooltipProvider>
      <BackendProvider>
        <Studio />
      </BackendProvider>
    </TooltipProvider>
  )
}

function Studio() {
  const { api, bumpLibrary } = useBackend()
  const [activeId, setActiveId] = useState<ModuleId>('upscaler')
  const [lastImageModule, setLastImageModule] = useState<ModuleId>('upscaler')
  const [video, setVideo] = useState<{ input: Asset | null; output: Asset | null }>({ input: null, output: null })
  const [primary, setPrimary] = useState<LoadedImage | null>(null)
  const [secondary, setSecondary] = useState<LoadedImage | null>(null)
  const [compare, setCompare] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const module = MODULE_BY_ID[activeId]

  const selectModule = (id: ModuleId) => {
    setActiveId(id)
    if (MODULE_BY_ID[id].usesImageViewer) setLastImageModule(id)
  }

  // Libera a memória das imagens substituídas (object URLs)
  const live = useRef<{ primary: LoadedImage | null; secondary: LoadedImage | null }>({ primary: null, secondary: null })
  useEffect(() => {
    live.current = { primary, secondary }
  }, [primary, secondary])
  useEffect(
    () => () => {
      if (live.current.primary) URL.revokeObjectURL(live.current.primary.url)
      if (live.current.secondary) URL.revokeObjectURL(live.current.secondary.url)
    },
    [],
  )

  const replace = useCallback((slot: Slot, img: LoadedImage | null) => {
    const prev = live.current[slot]
    if (prev && prev.url !== img?.url) URL.revokeObjectURL(prev.url)
    live.current[slot] = img
    if (slot === 'primary') setPrimary(img)
    else setSecondary(img)
  }, [])

  /** Atualiza o estado na biblioteca apenas se a mesma imagem ainda estiver aberta. */
  const setLibraryState = useCallback((slot: Slot, url: string, library: LoadedImage['library']) => {
    const update = (img: LoadedImage | null) => (img && img.url === url ? { ...img, library } : img)
    if (slot === 'primary') setPrimary(update)
    else setSecondary(update)
  }, [])

  /** Guarda automaticamente a imagem aberta como original na biblioteca. */
  const autoImport = useCallback(
    (slot: Slot, img: LoadedImage) => {
      if (!api || img.library) return
      setLibraryState(slot, img.url, { state: 'importing' })
      api
        .importFile(img.file)
        .then((r) => {
          setLibraryState(slot, img.url, { state: 'saved', assetId: r.asset.id, duplicate: r.duplicate })
          bumpLibrary()
        })
        .catch((e) => setLibraryState(slot, img.url, { state: 'error', message: e instanceof Error ? e.message : String(e) }))
    },
    [api, bumpLibrary, setLibraryState],
  )

  /** Decodifica no WebView; formatos que ele não exibe (TIFF) recebem pré-visualização do backend. */
  const loadFile = useCallback(
    async (file: File): Promise<LoadedImage> => {
      try {
        return await loadImageFile(file)
      } catch (e) {
        if (!(e instanceof UndecodableImage) || !api) throw e
        const { asset, duplicate } = await api.importFile(file)
        const img = await loadedFromBlob(file, await api.assetBlob(asset.id, 'preview'), e.format)
        bumpLibrary()
        return { ...img, library: { state: 'saved', assetId: asset.id, duplicate } }
      }
    },
    [api, bumpLibrary],
  )

  const onFiles = useCallback(
    async (files: File[], slot: Slot) => {
      setError(null)
      try {
        if (slot === 'primary' && files.length >= 2) {
          // Duas imagens juntas: a primeira é "antes", a segunda "depois"
          const [a, b] = await Promise.all([loadFile(files[0]), loadFile(files[1])])
          replace('primary', a)
          replace('secondary', b)
          setCompare(true)
          autoImport('primary', a)
          autoImport('secondary', b)
        } else {
          const img = await loadFile(files[0])
          replace(slot, img)
          if (slot === 'primary') {
            replace('secondary', null)
            setCompare(false)
          } else {
            setCompare(true)
          }
          autoImport(slot, img)
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      }
    },
    [loadFile, replace, autoImport],
  )

  const loadAsset = useCallback(
    async (asset: Asset): Promise<LoadedImage> => {
      if (!api) throw new Error('backend indisponível')
      const blob = await api.assetBlob(asset.id, 'preview')
      const img = await loadedFromBlob(new File([blob], asset.name), blob, asset.format)
      return { ...img, sizeBytes: asset.size_bytes, library: { state: 'saved', assetId: asset.id, duplicate: false, role: asset.role } }
    },
    [api],
  )

  const openAsset = useCallback(
    async (asset: Asset, compareWith?: Asset) => {
      setError(null)
      if (asset.kind === 'video' || compareWith?.kind === 'video') {
        // vídeos abrem no Video Studio (original à esquerda, resultado à direita)
        setVideo(compareWith ? { input: asset, output: compareWith } : asset.role === 'processed' ? { input: null, output: asset } : { input: asset, output: null })
        setActiveId('video')
        return
      }
      try {
        const [a, b] = await Promise.all([loadAsset(asset), compareWith ? loadAsset(compareWith) : Promise.resolve(null)])
        replace('primary', a)
        replace('secondary', b)
        setCompare(!!b)
        setActiveId(lastImageModule)
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        setActiveId(lastImageModule)
      }
    },
    [loadAsset, replace, lastImageModule],
  )

  const onClear = () => {
    replace('primary', null)
    replace('secondary', null)
    setCompare(false)
  }

  let content
  if (module.usesImageViewer) {
    content = (
      <ImageWorkspace
        module={module}
        primary={primary}
        secondary={secondary}
        compare={compare}
        error={error}
        onFiles={onFiles}
        onClear={onClear}
        onToggleCompare={() => setCompare((c) => !c)}
        onDismissError={() => setError(null)}
        onError={setError}
        controls={
          module.id === 'upscaler' || module.id === 'enhancer' ? (
            <UpscalePanel
              key={module.id}
              mode={module.id === 'enhancer' ? 'enhance' : 'upscale'}
              image={primary}
              onOpenResult={(input, out) => void openAsset(input, out)}
              onGoToEngines={() => selectModule('engines')}
            />
          ) : module.id === 'generator' ? (
            <GeneratorPanel
              image={primary}
              onOpenResult={(out, input) => void (input ? openAsset(input, out) : openAsset(out))}
              onGoToEngines={() => selectModule('engines')}
            />
          ) : module.id === 'relight' ? (
            <PromptEditPanel
              kind="relight"
              image={primary}
              onOpenResult={(input, out) => void openAsset(input, out)}
              onGoToEngines={() => selectModule('engines')}
            />
          ) : module.id === 'editor' ? (
            <EditorPanel
              image={primary}
              onOpenResult={(input, out) => void openAsset(input, out)}
              onGoToEngines={() => selectModule('engines')}
            />
          ) : undefined
        }
      />
    )
  } else if (module.id === 'video') {
    content = (
      <VideoView
        input={video.input ?? video.output}
        output={video.input ? video.output : null}
        onOpen={(input, output) => setVideo({ input, output })}
        onGoToEngines={() => selectModule('engines')}
      />
    )
  } else if (module.id === 'library') {
    content = <LibraryView onOpenAsset={openAsset} />
  } else if (module.id === 'engines') {
    content = <EnginesView />
  } else if (module.id === 'queue') {
    content = <QueueView onOpenAsset={openAsset} />
  } else {
    content = <ModulePlaceholder module={module} />
  }

  return (
    <div className="flex h-full flex-col">
      <TopBar module={module} />
      <div className="flex min-h-0 flex-1">
        <Sidebar active={activeId} onSelect={selectModule} />
        <main className="flex min-w-0 flex-1">{content}</main>
      </div>
      <StatusBar />
    </div>
  )
}
