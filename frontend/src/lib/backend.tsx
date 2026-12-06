/**
 * Conexão com o backend local e estado da fila em tempo real.
 *
 * - App desktop: porta e token vêm do Rust (`get_backend_connection`) e mudanças chegam pelo evento
 *   `backend://status`.
 * - Navegador (desenvolvimento): opcionalmente `VITE_FREE_MAGIC_BACKEND_URL` e `VITE_FREE_MAGIC_TOKEN`
 *   em `frontend/.env.local`, apontando para um backend iniciado manualmente.
 */
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'
import { type ReactNode, createContext, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { ApiClient, type Job, type Operation } from '@/lib/api'
import { IS_DESKTOP } from '@/lib/desktop'

export type BackendStatus = 'starting' | 'ready' | 'failed' | 'unavailable' | 'stopped' | 'setup_required' | 'provisioning'

export interface BackendConnection {
  status: BackendStatus
  url: string | null
  token: string | null
  message: string | null
  logFile: string | null
}

interface BackendContextValue {
  conn: BackendConnection
  api: ApiClient | null
  /** Tarefas conhecidas (mais recentes primeiro), atualizadas por WebSocket. */
  jobs: Job[]
  /** Incrementa quando algo na biblioteca mudou (importação, tarefa concluída). */
  libraryVersion: number
  bumpLibrary: () => void
  socketConnected: boolean
  /** Última versão de cada operação de instalação (download de modelo / runtime). */
  operations: Map<string, Operation>
  /** Incrementa quando uma instalação termina (modelos/runtime mudaram). */
  enginesVersion: number
  bumpEngines: () => void
}

const BackendContext = createContext<BackendContextValue | null>(null)

function browserConnection(): BackendConnection {
  const url = import.meta.env.VITE_FREE_MAGIC_BACKEND_URL as string | undefined
  const token = import.meta.env.VITE_FREE_MAGIC_TOKEN as string | undefined
  if (url && token) return { status: 'ready', url, token, message: null, logFile: null }
  return {
    status: 'unavailable',
    url: null,
    token: null,
    message: 'Modo navegador: o backend é iniciado pelo app desktop (npm run dev na raiz).',
    logFile: null,
  }
}

export function BackendProvider({ children }: { children: ReactNode }) {
  const [conn, setConn] = useState<BackendConnection>(() =>
    IS_DESKTOP ? { status: 'starting', url: null, token: null, message: 'Iniciando o backend local…', logFile: null } : browserConnection(),
  )
  const [jobsById, setJobsById] = useState<Map<string, Job>>(new Map())
  const [libraryVersion, setLibraryVersion] = useState(0)
  const [socketConnected, setSocketConnected] = useState(false)
  const [operations, setOperations] = useState<Map<string, Operation>>(new Map())
  const [enginesVersion, setEnginesVersion] = useState(0)

  // Estado da conexão vindo do Rust
  useEffect(() => {
    if (!IS_DESKTOP) return
    let disposed = false
    const unlisten = listen<BackendConnection>('backend://status', (e) => setConn(e.payload))
    invoke<BackendConnection>('get_backend_connection')
      .then((c) => !disposed && setConn(c))
      .catch((e) => setConn({ status: 'failed', url: null, token: null, message: String(e), logFile: null }))
    return () => {
      disposed = true
      void unlisten.then((f) => f())
    }
  }, [])

  const api = useMemo(
    () => (conn.status === 'ready' && conn.url && conn.token ? new ApiClient(conn.url, conn.token) : null),
    [conn.status, conn.url, conn.token],
  )

  // Fila: carga inicial + WebSocket com reconexão
  const lastStatus = useRef(new Map<string, string>())
  useEffect(() => {
    if (!api) return
    let ws: WebSocket | null = null
    let retry: ReturnType<typeof setTimeout> | undefined
    let disposed = false
    let attempt = 0

    const apply = (job: Job) => {
      const prev = lastStatus.current.get(job.id)
      lastStatus.current.set(job.id, job.status)
      if (job.status === 'completed' && prev !== 'completed') setLibraryVersion((v) => v + 1)
      setJobsById((m) => new Map(m).set(job.id, job))
    }

    const connect = () => {
      ws = api.jobsSocket()
      ws.onopen = () => {
        attempt = 0
        setSocketConnected(true)
        // Recarrega o histórico a cada (re)conexão para não perder eventos
        api
          .listJobs()
          .then((list) => {
            for (const j of list) lastStatus.current.set(j.id, j.status)
            setJobsById(new Map(list.map((j) => [j.id, j])))
          })
          .catch(() => {})
      }
      ws.onmessage = (e) => {
        try {
          const ev = JSON.parse(e.data as string)
          if (ev.type === 'job') apply(ev.job as Job)
          if (ev.type === 'operation') {
            const op = ev.operation as Operation
            setOperations((m) => new Map(m).set(op.id, op))
            if (op.status !== 'running' && op.status !== 'queued') setEnginesVersion((v) => v + 1)
          }
        } catch {
          /* mensagem inválida ignorada */
        }
      }
      ws.onclose = () => {
        setSocketConnected(false)
        if (disposed) return
        attempt++
        retry = setTimeout(connect, Math.min(10_000, 500 * 2 ** attempt))
      }
    }
    connect()
    return () => {
      disposed = true
      clearTimeout(retry)
      ws?.close()
    }
  }, [api])

  const jobs = useMemo(
    () => [...jobsById.values()].sort((a, b) => b.created_at.localeCompare(a.created_at)),
    [jobsById],
  )

  const value = useMemo<BackendContextValue>(
    () => ({
      conn,
      api,
      jobs,
      libraryVersion,
      bumpLibrary: () => setLibraryVersion((v) => v + 1),
      socketConnected,
      operations,
      enginesVersion,
      bumpEngines: () => setEnginesVersion((v) => v + 1),
    }),
    [conn, api, jobs, libraryVersion, socketConnected, operations, enginesVersion],
  )
  return <BackendContext.Provider value={value}>{children}</BackendContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useBackend(): BackendContextValue {
  const ctx = useContext(BackendContext)
  if (!ctx) throw new Error('useBackend fora do BackendProvider')
  return ctx
}
