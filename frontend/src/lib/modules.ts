import {

  Clapperboard,
  Cpu,
  Eraser,
  FolderOpen,
  ImageUpscale,
  ListOrdered,
  type LucideIcon,
  SunMedium,
  Wand2,
  Sparkles,
} from 'lucide-react'

export type ModuleId =
  | 'upscaler'
  | 'enhancer'
  | 'generator'
  | 'relight'
  | 'editor'
  | 'video'
  | 'library'
  | 'queue'
  | 'engines'

export type ModuleStatus = 'planned' | 'in-progress' | 'available'

export interface ModuleDef {
  id: ModuleId
  name: string
  tagline: string
  icon: LucideIcon
  group: 'create' | 'manage'
  /** Fase do roadmap em que o módulo se torna funcional (ver docs/ROADMAP.md). */
  phase: number
  status: ModuleStatus
  /** Se o visualizador de imagem faz parte do espaço de trabalho do módulo. */
  usesImageViewer: boolean
  features: string[]
  /** Recursos já implementados e testados quando o módulo está 'in-progress'. */
  done?: string[]
}

/**
 * Fonte única do estado de implementação de cada módulo.
 * Regra do projeto: nada é exibido como funcional antes de existir — atualize `status` ao concluir a fase.
 */
export const MODULES: ModuleDef[] = [
  {
    id: 'upscaler',
    name: 'Image Upscaler',
    tagline: 'Amplie 2x, 4x e 8x recuperando detalhes reais',
    icon: ImageUpscale,
    group: 'create',
    phase: 5,
    status: 'available',
    usesImageViewer: true,
    features: [
      'Ampliação 2x, 4x e 8x',
      'Modelos Real-ESRGAN (foto, rápido, ilustração)',
      'Redução de ruído e recuperação de texturas',
      'Processamento por tiles (controle de VRAM)',
      'Exportação PNG, JPG e TIFF',
    ],
  },
  {
    id: 'enhancer',
    name: 'Image Enhancer',
    tagline: 'Recupere detalhes e remova ruído mantendo a resolução',
    icon: Sparkles,
    group: 'create',
    phase: 6,
    status: 'available',
    usesImageViewer: true,
    features: [
      'Recuperação de detalhes e nitidez',
      'Remoção de ruído e de artefatos JPEG',
      'Controle de intensidade (mistura com o original)',
      'Saída na resolução original ou 2x',
    ],
  },
  {
    id: 'generator',
    name: 'AI Image Generator',
    tagline: 'Texto para imagem e imagem para imagem',
    icon: Wand2,
    group: 'create',
    phase: 7,
    status: 'available',
    usesImageViewer: true,
    features: [
      'Texto → imagem e imagem → imagem',
      'Prompts negativos',
      'Proporção, resolução e seed',
      'Stable Diffusion XL via Diffusers (GPU NVIDIA)',
      'Histórico na Fila e na Biblioteca (seed e prompt nos metadados PNG)',
    ],
  },
  {
    id: 'relight',
    name: 'AI Relighting',
    tagline: 'Nova iluminação e ambiente para o assunto',
    icon: SunMedium,
    group: 'create',
    phase: 8,
    status: 'available',
    usesImageViewer: true,
    features: [
      'Recorte automático do assunto (BiRefNet)',
      'Direção da luz: esquerda, direita, cima, baixo ou livre',
      'Luz e ambiente descritos em texto (estúdio, pôr do sol, neon…)',
      'IC-Light sobre Stable Diffusion 1.5 (GPU NVIDIA)',
    ],
  },
  {
    id: 'editor',
    name: 'AI Image Editor',
    tagline: 'Inpainting, outpainting e remoção de objetos',
    icon: Eraser,
    group: 'create',
    phase: 8,
    status: 'available',
    usesImageViewer: true,
    features: [
      'Remoção de fundo',
      'Remoção de objetos',
      'Inpainting e outpainting',
      'Expansão de imagens',
      'Substituição de elementos',
      'Edição por comandos de texto',
    ],
  },
  {
    id: 'video',
    name: 'Video Studio',
    tagline: 'Upscale, interpolação e geração de vídeo',
    icon: Clapperboard,
    group: 'create',
    phase: 9,
    status: 'in-progress',
    usesImageViewer: false,
    done: ['Interpolação de quadros e conversão de FPS (RIFE)', 'Aprimoramento de resolução (Real-ESRGAN)', 'Exportação MP4 (H.264, NVENC)'],
    features: [
      'Interpolação de quadros e conversão de FPS (RIFE)',
      'Aprimoramento de resolução (Real-ESRGAN)',
      'Exportação MP4 (H.264, NVENC)',
      'Imagem → vídeo e texto → vídeo',
    ],
  },
  {
    id: 'library',
    name: 'Biblioteca',
    tagline: 'Originais, processados, projetos e workflows',
    icon: FolderOpen,
    group: 'manage',
    phase: 3,
    status: 'available',
    usesImageViewer: false,
    features: [
      'Imagens e vídeos originais e processados',
      'Projetos e workflows',
      'Local de armazenamento escolhido pelo usuário',
    ],
  },
  {
    id: 'queue',
    name: 'Fila de processamento',
    tagline: 'Acompanhe, cancele e reprocesse tarefas',
    icon: ListOrdered,
    group: 'manage',
    phase: 3,
    status: 'available',
    usesImageViewer: false,
    features: [
      'Progresso em tempo real via WebSocket',
      'Cancelar, pausar (quando suportado) e reprocessar',
      'Histórico com tempo e mensagens de erro',
    ],
  },
  {
    id: 'engines',
    name: 'AI Engine Manager',
    tagline: 'Hardware, motores e modelos instalados',
    icon: Cpu,
    group: 'manage',
    phase: 4,
    status: 'available',
    usesImageViewer: false,
    features: [
      'Detecção de NVIDIA CUDA, Apple Silicon (MPS) e CPU',
      'Memória e espaço disponíveis',
      'Download de modelos mediante autorização',
      'Licença do código e dos pesos de cada modelo',
      'Versões de modelos',
    ],
  },
]

export const MODULE_BY_ID = Object.fromEntries(MODULES.map((m) => [m.id, m])) as Record<ModuleId, ModuleDef>

