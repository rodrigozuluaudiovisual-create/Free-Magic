import { CheckCircle2, Cpu, Download, FolderCog, HardDrive, Loader2, MemoryStick, RefreshCw, ShieldCheck, Square, Trash2, Zap } from 'lucide-react'
import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { BackendGate } from '@/components/workspace/BackendGate'
import type { EngineInfo, Hardware, ModelInfo, Operation, RuntimeInfo, RuntimeVariantId } from '@/lib/api'
import { useBackend } from '@/lib/backend'
import { IS_DESKTOP, pickDirectory } from '@/lib/desktop'
import { cn, formatBytes } from '@/lib/utils'

export function EnginesView() {
  return (
    <BackendGate>
      <Engines />
    </BackendGate>
  )
}

function Engines() {
  const { api, operations, enginesVersion } = useBackend()
  const [hw, setHw] = useState<Hardware | null>(null)
  const [rt, setRt] = useState<RuntimeInfo | null>(null)
  const [models, setModels] = useState<{ modelsDir: string; models: ModelInfo[] } | null>(null)
  const [engines, setEngines] = useState<EngineInfo[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(
    async (refresh = false) => {
      if (!api) return
      setBusy(true)
      try {
        const [h, r, m, e] = await Promise.all([api.hardware(refresh), api.runtime(refresh), api.models(), api.engines()])
        setHw(h)
        setRt(r)
        setModels(m)
        setEngines(e)
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setBusy(false)
      }
    },
    [api],
  )
  useEffect(() => {
    void load()
  }, [load, enginesVersion])

  const act = async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  // Operação mais recente de cada alvo (inclui falhas, para que o erro continue visível)
  const latest = (target: string, fallback: Operation | null) => {
    let best = fallback ? (operations.get(fallback.id) ?? fallback) : null
    for (const o of operations.values()) if (o.target === target && (!best || o.created_at > best.created_at)) best = o
    return best
  }
  const runtimeOp = [...operations.values()].find((o) => o.kind === 'runtime_install' && (o.status === 'running' || o.status === 'queued'))

  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-y-auto bg-canvas">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-line bg-panel px-3">
        <h2 className="text-xs font-semibold text-fg">AI Engine Manager</h2>
        <div className="flex-1" />
        <Button size="sm" variant="ghost" onClick={() => void load(true)} disabled={busy}>
          <RefreshCw className={cn(busy && 'animate-spin')} /> Detectar novamente
        </Button>
      </div>
      {error && (
        <div role="alert" className="border-b border-danger/30 bg-danger/10 px-3 py-1.5 text-xs text-danger">
          {error}
        </div>
      )}

      <div className="mx-auto grid w-full max-w-5xl gap-4 p-5">
        {/* Hardware */}
        <Card title="Hardware detectado" icon={<Cpu />}>
          {!hw ? (
            <Loading />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              <Info label="Processador" value={hw.cpu.name} sub={`${hw.cpu.physicalCores ?? '?'} núcleos · ${hw.cpu.logicalCores ?? '?'} threads`} />
              <Info label="Memória RAM" value={formatBytes(hw.ram.total)} sub={`${formatBytes(hw.ram.available)} livres`} icon={<MemoryStick />} />
              {hw.gpus.length ? (
                hw.gpus.map((g) => (
                  <Info
                    key={g.name + g.driver}
                    label={`GPU · ${g.vendor}`}
                    value={g.name}
                    sub={[g.vramTotal ? `${formatBytes(g.vramTotal)} VRAM` : null, g.vramFree ? `${formatBytes(g.vramFree)} livres` : null, g.driver ? `driver ${g.driver}` : null, g.computeCapability ? `CC ${g.computeCapability}` : null].filter(Boolean).join(' · ')}
                    icon={<Zap />}
                  />
                ))
              ) : (
                <Info label="GPU" value="Nenhuma GPU dedicada encontrada" />
              )}
              {Object.entries(hw.disks).map(([k, d]) => (
                <Info
                  key={k}
                  label={`Disco · ${{ library: 'biblioteca', models: 'modelos', data: 'dados do app' }[k] ?? k}`}
                  value={d.free != null ? `${formatBytes(d.free)} livres` : 'indisponível'}
                  sub={d.path}
                  icon={<HardDrive />}
                />
              ))}
              <div className="rounded-md border border-accent/30 bg-accent-glow p-3 text-xs text-accent-soft sm:col-span-2">
                <span className="font-semibold">Aceleração recomendada: </span>
                {hw.recommendation.device === 'cuda' ? 'NVIDIA CUDA' : 'CPU'} — {hw.recommendation.reason}
              </div>
            </div>
          )}
        </Card>

        {/* Runtime */}
        <Card title="Runtime de IA (PyTorch)" icon={<Zap />}>
          {!rt ? <Loading /> : <RuntimeSection rt={rt} op={runtimeOp} onAct={act} />}
        </Card>

        {/* Motores */}
        <Card title="Motores" icon={<ShieldCheck />}>
          {engines.map((e) => (
            <div key={e.id} className="flex items-start gap-3 text-xs">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-fg">{e.name}</span>
                  <Badge tone={e.state === 'ready' ? 'ok' : 'warn'}>
                    {e.state === 'ready' ? 'Pronto' : e.state === 'unsupported' ? 'Indisponível neste PC' : 'Requer instalação'}
                  </Badge>
                  <span className="text-subtle">Código {e.codeLicense}</span>
                </div>
                <p className="mt-1 text-muted">{e.description}</p>
                <p className="mt-0.5 text-subtle">{e.note}</p>
              </div>
            </div>
          ))}
        </Card>

        {/* Modelos */}
        <Card
          title="Modelos"
          icon={<Download />}
          action={
            IS_DESKTOP && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  act(async () => {
                    const path = await pickDirectory('Escolha a pasta para os modelos de IA')
                    if (path) await api!.setModelsDir(path)
                  })
                }
              >
                <FolderCog /> Trocar pasta
              </Button>
            )
          }
        >
          {!models ? (
            <Loading />
          ) : (
            <>
              <p className="font-mono text-[11px] text-subtle select-text">{models.modelsDir}</p>
              <div className="divide-y divide-line">
                {models.models.map((m) => (
                  <ModelRow key={m.id} model={m} op={latest(m.id, m.operation)} onAct={act} />
                ))}
              </div>
              <p className="text-[11px] leading-relaxed text-subtle">
                Nada é baixado sem a sua confirmação. Cada arquivo vem da fonte oficial e só é aceito se o SHA-256 conferir.
                Downloads interrompidos são retomados de onde pararam.
              </p>
            </>
          )}
        </Card>
      </div>
    </div>
  )
}

function RuntimeSection({ rt, op, onAct }: { rt: RuntimeInfo; op?: Operation; onAct: (fn: () => Promise<unknown>) => void }) {
  const { api } = useBackend()
  const [confirm, setConfirm] = useState<RuntimeVariantId | 'none' | null>(null)
  const variant = rt.variants.find((v) => v.id === confirm)

  if (op) return <OperationProgress op={op} onCancel={() => onAct(() => api!.cancelOperation(op.id))} network />

  return (
    <div className="space-y-3 text-xs">
      {rt.ready ? (
        <div className="flex items-center gap-2 text-ok">
          <CheckCircle2 className="size-4" />
          PyTorch {rt.torch?.version} — {rt.device === 'cuda' ? `GPU: ${rt.torch?.devices?.map((d) => d.name).join(', ')}` : 'somente CPU'}
        </div>
      ) : rt.torch?.error ? (
        <p className="text-danger">PyTorch instalado, mas com erro: {rt.torch.error}</p>
      ) : (
        <p className="text-muted">Nenhum runtime instalado. Os motores de IA precisam do PyTorch para rodar.</p>
      )}
      {!rt.uvAvailable && <p className="text-warn">Instalador de pacotes (uv) não encontrado: a instalação automática está indisponível.</p>}

      <div className="grid gap-2 sm:grid-cols-3">
        {rt.variants.map((v) => (
          <button
            key={v.id}
            type="button"
            disabled={!rt.uvAvailable || rt.installedVariant === v.id}
            onClick={() => setConfirm(v.id)}
            className={cn(
              'rounded-md border p-3 text-left transition-colors disabled:cursor-default',
              rt.installedVariant === v.id ? 'border-ok/40 bg-ok/5' : 'border-line bg-elevated hover:border-line-strong',
              confirm === v.id && 'border-accent',
            )}
          >
            <div className="flex items-center gap-1.5 font-semibold text-fg">
              {v.label}
              {v.recommended && <Badge tone="accent">Recomendado</Badge>}
              {rt.installedVariant === v.id && <Badge tone="ok">Instalado</Badge>}
            </div>
            <p className="mt-1 text-muted">{v.note}</p>
            <p className="mt-1 text-subtle">Download ≈ {formatBytes(v.downloadBytes)}</p>
          </button>
        ))}
      </div>
      {rt.installedVariant && !confirm && (
        <Button size="sm" variant="ghost" onClick={() => setConfirm('none')}>
          <Trash2 /> Remover runtime
        </Button>
      )}

      {confirm && (
        <div className="space-y-2 rounded-md border border-accent/40 bg-accent-glow p-3">
          <p className="text-fg">
            {confirm === 'none'
              ? 'Remover o PyTorch deste computador? Os motores de IA ficarão indisponíveis até uma nova instalação.'
              : `Baixar e instalar ${variant?.label} (≈ ${formatBytes(variant?.downloadBytes ?? 0)}) de download.pytorch.org? As versões e checksums são fixados no uv.lock do FREE MAGIC (PyTorch: licença BSD-3-Clause).`}
          </p>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="primary"
              onClick={() => {
                const v = confirm
                setConfirm(null)
                onAct(() => api!.installRuntime(v))
              }}
            >
              {confirm === 'none' ? 'Remover' : 'Instalar'}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirm(null)}>
              Cancelar
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

function ModelRow({ model: m, op, onAct }: { model: ModelInfo; op: Operation | null; onAct: (fn: () => Promise<unknown>) => void }) {
  const { api } = useBackend()
  const [confirm, setConfirm] = useState<'download' | 'delete' | null>(null)
  const active = op && (op.status === 'running' || op.status === 'queued')
  return (
    <div className="space-y-2 py-3 text-xs">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-fg">{m.name}</span>
            <span className="text-subtle">{m.version}</span>
            {m.kind === 'file' && <Badge tone="neutral">{m.scale}x</Badge>}
            {m.installed && <Badge tone="ok">Instalado</Badge>}
            {m.broken && <Badge tone="warn">Arquivo ausente</Badge>}
          </div>
          <p className="mt-0.5 text-muted">{m.description}</p>
          <p className="mt-0.5 text-subtle">
            {formatBytes(m.size)} · {m.source} · código {m.codeLicense} · pesos{' '}
            <span className="text-accent-soft select-text" title={m.licenseUrl}>
              {m.weightsLicense}
            </span>{' '}
            · {m.commercialUse ? 'uso comercial permitido' : 'uso NÃO comercial'}
            {m.minVramGb > 0 && ` · requer GPU NVIDIA com ${m.minVramGb} GB+ de VRAM`}
          </p>
          {m.licenseNote && <p className="mt-0.5 text-warn">{m.licenseNote}</p>}
          {m.requiresMissing.length > 0 && <p className="mt-0.5 text-warn">Instale antes: {m.requiresMissing.join(', ')}.</p>}
        </div>
        {!active &&
          (m.installed ? (
            <Button size="sm" variant="ghost" onClick={() => setConfirm('delete')}>
              <Trash2 /> Remover
            </Button>
          ) : (
            <Button size="sm" variant="secondary" disabled={m.requiresMissing.length > 0} onClick={() => setConfirm('download')}>
              <Download /> Baixar
            </Button>
          ))}
      </div>
      {active && <OperationProgress op={op} onCancel={() => onAct(() => api!.cancelOperation(op.id))} />}
      {op?.status === 'failed' && !m.installed && <p className="text-danger">Falhou: {op.error}</p>}
      {confirm && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-accent/40 bg-accent-glow p-2.5">
          <span className="flex-1 text-fg">
            {confirm === 'download'
              ? `Baixar ${formatBytes(m.size)} de ${m.source}? Licença dos pesos: ${m.weightsLicense}.${m.licenseNote ? ` ${m.licenseNote}` : ''}`
              : `Apagar os arquivos de ${m.name} do disco?`}
          </span>
          <Button
            size="sm"
            variant="primary"
            onClick={() => {
              setConfirm(null)
              onAct(() => (confirm === 'download' ? api!.downloadModel(m.id) : api!.deleteModel(m.id)))
            }}
          >
            {confirm === 'download' ? 'Baixar' : 'Apagar'}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setConfirm(null)}>
            Cancelar
          </Button>
        </div>
      )}
    </div>
  )
}

function OperationProgress({ op, onCancel, network }: { op: Operation; onCancel: () => void; network?: boolean }) {
  const frac = op.bytes_total ? Math.min(1, op.bytes_done / op.bytes_total) : null
  return (
    <div className="space-y-1.5 rounded-md border border-line bg-elevated p-2.5 text-xs">
      <div className="flex items-center gap-2">
        <Loader2 className="size-3.5 animate-spin text-accent-soft" />
        <span className="flex-1 truncate text-muted">{op.message ?? 'Na fila'}</span>
        {frac != null && (
          <span className="tabular-nums text-subtle">
            {formatBytes(op.bytes_done)} / {formatBytes(op.bytes_total!)}
            {network && ' (estimado pela rede)'}
          </span>
        )}
        <Button size="sm" variant="ghost" onClick={onCancel}>
          <Square /> Cancelar
        </Button>
      </div>
      <div className="h-1 overflow-hidden rounded bg-hover">
        <div className={cn('h-full bg-accent transition-all', frac == null && 'w-1/3 animate-pulse')} style={frac != null ? { width: `${frac * 100}%` } : undefined} />
      </div>
    </div>
  )
}

function Card({ title, icon, action, children }: { title: string; icon: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="space-y-3 rounded-lg border border-line bg-panel p-4">
      <div className="flex items-center gap-2 [&_svg]:size-4 [&_svg]:text-accent-soft">
        {icon}
        <h3 className="flex-1 text-[11px] font-semibold uppercase tracking-wider text-muted">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

function Info({ label, value, sub, icon }: { label: string; value: string; sub?: string; icon?: ReactNode }) {
  return (
    <div className="rounded-md border border-line bg-elevated p-3 text-xs [&_svg]:size-3.5">
      <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-subtle">
        {icon}
        {label}
      </div>
      <div className="mt-1 font-medium text-fg">{value}</div>
      {sub && <div className="mt-0.5 break-all text-subtle">{sub}</div>}
    </div>
  )
}

function Loading() {
  return <Loader2 className="size-4 animate-spin text-subtle" />
}
