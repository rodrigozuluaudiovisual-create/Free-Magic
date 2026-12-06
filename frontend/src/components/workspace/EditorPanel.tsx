import { useState } from 'react'
import { BackgroundPanel } from '@/components/workspace/BackgroundPanel'
import { InpaintPanel } from '@/components/workspace/InpaintPanel'
import { PromptEditPanel } from '@/components/workspace/PromptEditPanel'
import { Segmented } from '@/components/workspace/UpscalePanel'
import type { Asset } from '@/lib/api'
import type { LoadedImage } from '@/lib/media'

type Tool = 'background' | 'inpaint' | 'outpaint' | 'text'

/** AI Image Editor: escolhe a ferramenta; cada uma cria tarefas reais na fila. */
export function EditorPanel(props: { image: LoadedImage | null; onOpenResult: (input: Asset, output: Asset) => void; onGoToEngines: () => void }) {
  const [tool, setTool] = useState<Tool>('background')
  return (
    <div className="space-y-4">
      <Segmented<Tool>
        options={[
          { id: 'background', label: 'Fundo' },
          { id: 'inpaint', label: 'Inpainting' },
          { id: 'outpaint', label: 'Expandir' },
          { id: 'text', label: 'Texto' },
        ]}
        value={tool}
        onChange={setTool}
      />
      {tool === 'background' ? (
        <BackgroundPanel {...props} />
      ) : tool === 'text' ? (
        <PromptEditPanel kind="text_edit" {...props} />
      ) : (
        <InpaintPanel key={tool} mode={tool} {...props} />
      )}
    </div>
  )
}
