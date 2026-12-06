import { ModuleStatus } from '@/components/workspace/ModuleStatus'
import type { ModuleDef } from '@/lib/modules'

/** Espaço de trabalho de módulos que ainda não possuem área de visualização funcional. */
export function ModulePlaceholder({ module }: { module: ModuleDef }) {
  const Icon = module.icon
  return (
    <div className="flex flex-1 items-center justify-center bg-canvas p-8">
      <div key={module.id} className="w-full max-w-md animate-rise rounded-xl border border-line bg-panel p-6 shadow-2xl">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex size-11 items-center justify-center rounded-lg bg-accent-glow text-accent-soft">
            <Icon className="size-5" strokeWidth={1.75} />
          </div>
          <div>
            <h2 className="text-base font-semibold text-fg">{module.name}</h2>
            <p className="text-xs text-muted">{module.tagline}</p>
          </div>
        </div>
        <ModuleStatus module={module} />
      </div>
    </div>
  )
}
