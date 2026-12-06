/**
 * Cliente tipado do backend local (FastAPI em 127.0.0.1).
 * Toda requisição leva `Authorization: Bearer <token>`; o WebSocket usa o token como subprotocolo.
 */

export type AssetRole = 'original' | 'processed'

export interface Asset {
  id: string
  kind: 'image' | 'video'
  role: AssetRole
  path: string
  name: string
  format: string
  width: number | null
  height: number | null
  size_bytes: number
  sha256: string
  parent_id: string | null
  job_id: string | null
  created_at: string
  exists: boolean
}

export interface VideoInfo {
  format: string
  width: number
  height: number
  fps: number
  duration: number
  frames: number
  codec: string
  hasAudio: boolean
}

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface Job {
  id: string
  type: string
  label: string
  input_asset_id: string | null
  file_name: string
  model: string | null
  params: Record<string, unknown>
  status: JobStatus
  progress: number
  message: string | null
  error: string | null
  output_asset_id: string | null
  retry_of: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  elapsed_seconds: number | null
  pausable: boolean
}

export interface SystemInfo {
  version: string
  python: string
  platform: string
  machine: string
  dataDir: string
  libraryDir: string
  maxUploadBytes: number
  jobTypes: Record<string, { label: string; pausable: boolean }>
}

export type ExportFormat = 'png' | 'jpeg' | 'tiff'

export interface Gpu {
  vendor: string
  name: string
  vramTotal: number | null
  vramFree: number | null
  driver: string | null
  computeCapability: string | null
}

export type RuntimeVariantId = 'cu132' | 'cu126' | 'cpu'

export interface Hardware {
  os: string
  osVersion: string
  arch: string
  cpu: { name: string; physicalCores: number | null; logicalCores: number | null }
  ram: { total: number; available: number }
  gpus: Gpu[]
  recommendation: { variant: RuntimeVariantId; device: 'cuda' | 'cpu'; reason: string }
  disks: Record<string, { path: string; total: number | null; free: number | null }>
}

export interface RuntimeInfo {
  installedVariant: RuntimeVariantId | null
  torch: { version?: string; cudaBuild?: string | null; cudaAvailable?: boolean; devices?: { name: string; memory: number }[]; error?: string } | null
  ready: boolean
  device: 'cuda' | 'cpu' | null
  recommended: Hardware['recommendation']
  uvAvailable: boolean
  variants: { id: RuntimeVariantId; label: string; device: string; downloadBytes: number; note: string; recommended: boolean }[]
}

export type OperationStatus = JobStatus

export interface Operation {
  id: string
  kind: 'model_download' | 'runtime_install'
  target: string
  label: string
  status: OperationStatus
  bytes_done: number
  bytes_total: number | null
  message: string | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface ModelInfo {
  id: string
  engine: string
  engineName: string
  name: string
  description: string
  version: string
  scale: number
  size: number
  codeLicense: string
  weightsLicense: string
  licenseUrl: string
  commercialUse: boolean
  verifiedAt: string
  tags: string[]
  source: string
  installed: boolean
  broken: boolean
  path: string | null
  operation: Operation | null
  kind: 'file' | 'folder'
  licenseNote: string
  minVramGb: number
  requires: string[]
  /** nomes dos modelos exigidos que ainda não estão instalados */
  requiresMissing: string[]
}

export interface EngineInfo {
  id: string
  name: string
  description: string
  module: string
  codeLicense: string
  homepage: string
  state: 'ready' | 'needs_runtime' | 'needs_model' | 'unsupported'
  note: string
  installedModels: string[]
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const TERMINAL_STATUSES: JobStatus[] = ['completed', 'failed', 'cancelled']

export class ApiClient {
  readonly baseUrl: string
  private readonly token: string

  constructor(baseUrl: string, token: string) {
    this.baseUrl = baseUrl.replace(/\/$/, '')
    this.token = token
  }

  private async request<T>(method: string, path: string, body?: BodyInit | object): Promise<T> {
    const headers: Record<string, string> = { Authorization: `Bearer ${this.token}` }
    let payload: BodyInit | undefined
    if (body instanceof FormData || body instanceof Blob) payload = body
    else if (body !== undefined) {
      headers['Content-Type'] = 'application/json'
      payload = JSON.stringify(body)
    }
    const res = await fetch(`${this.baseUrl}${path}`, { method, headers, body: payload })
    if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
    return (await res.json()) as T
  }

  systemInfo = () => this.request<SystemInfo>('GET', '/system/info')
  setLibraryDir = (path: string) => this.request<{ libraryDir: string }>('PUT', '/settings/library-dir', { path })

  listAssets = (role?: AssetRole) => this.request<Asset[]>('GET', `/library/assets${role ? `?role=${role}` : ''}`)
  getAsset = (id: string) => this.request<Asset>('GET', `/library/assets/${encodeURIComponent(id)}`)

  importFile(file: File): Promise<{ asset: Asset; duplicate: boolean }> {
    const form = new FormData()
    form.append('file', file, file.name)
    return this.request('POST', '/library/import', form)
  }

  /** Baixa um arquivo da biblioteca como Blob (imagens exigem o cabeçalho de autenticação). */
  async assetBlob(id: string, variant: 'file' | 'thumbnail' | 'preview'): Promise<Blob> {
    const res = await fetch(`${this.baseUrl}/library/assets/${encodeURIComponent(id)}/${variant}`, {
      headers: { Authorization: `Bearer ${this.token}` },
    })
    if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
    return res.blob()
  }

  videoInfo = (id: string) => this.request<VideoInfo>('GET', `/library/assets/${encodeURIComponent(id)}/video-info`)

  /** URL assinada e temporária para a tag <video> (que não envia o cabeçalho de autenticação). */
  async mediaUrl(id: string): Promise<string> {
    const r = await this.request<{ url: string }>('POST', `/library/assets/${encodeURIComponent(id)}/media-url`)
    return `${this.baseUrl}${r.url}`
  }

  listJobs = () => this.request<Job[]>('GET', '/jobs')
  createJob = (type: string, inputAssetId: string | null, params: Record<string, unknown>) =>
    this.request<Job>('POST', '/jobs', { type, input_asset_id: inputAssetId, params })
  cancelJob = (id: string) => this.request<Job>('POST', `/jobs/${encodeURIComponent(id)}/cancel`)
  retryJob = (id: string) => this.request<Job>('POST', `/jobs/${encodeURIComponent(id)}/retry`)

  hardware = (refresh = false) => this.request<Hardware>('GET', `/engines/hardware${refresh ? '?refresh=true' : ''}`)
  runtime = (refresh = false) => this.request<RuntimeInfo>('GET', `/engines/runtime${refresh ? '?refresh=true' : ''}`)
  installRuntime = (variant: RuntimeVariantId | 'none') => this.request<Operation>('POST', '/engines/runtime', { variant })
  engines = () => this.request<EngineInfo[]>('GET', '/engines')
  models = () => this.request<{ modelsDir: string; models: ModelInfo[] }>('GET', '/models')
  downloadModel = (id: string) => this.request<Operation>('POST', `/models/${encodeURIComponent(id)}/download`, { confirm: true })
  deleteModel = (id: string) => this.request<{ status: string }>('DELETE', `/models/${encodeURIComponent(id)}`)
  setModelsDir = (path: string) => this.request<{ modelsDir: string }>('PUT', '/settings/models-dir', { path })
  cancelOperation = (id: string) => this.request<Operation>('POST', `/operations/${encodeURIComponent(id)}/cancel`)

  jobsSocket(): WebSocket {
    return new WebSocket(`${this.baseUrl.replace(/^http/, 'ws')}/ws/jobs`, ['freemagic', this.token])
  }
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (typeof data?.detail === 'string') return data.detail
    return JSON.stringify(data?.detail ?? data)
  } catch {
    return `${res.status} ${res.statusText}`
  }
}
