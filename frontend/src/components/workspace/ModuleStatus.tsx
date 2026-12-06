import { CircleCheck, CircleDashed } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import type { ModuleDef } from '@/lib/modules'

/**
 * Mostra honestamente o estado de implementação de um módulo.
 * Os recursos aparecem como roteiro (texto), não como controles, até que existam de verdade.
 */
export function ModuleStatus({ module }: { module: ModuleDef }) {
  if (module.status === 'available') return null
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">Recursos do módulo</h3>
        <Badge tone="warn">{module.status === 'in-progress' ? 'Em andamento' : 'Planejado'} · Fase {module.phase}</Badge>
      </div>
      <ul className="space-y-1.5">
        {module.features.map((f) => (
          <li key={f} className="flex items-start gap-2 text-xs text-muted">
            {module.done?.includes(f) ? (
              <CircleCheck className="mt-px size-3.5 shrink-0 text-accent-soft" />
            ) : (
              <CircleDashed className="mt-px size-3.5 shrink-0 text-subtle" />
            )}
            {f}
          </li>
        ))}
      </ul>
      <p className="rounded-md border border-line bg-elevated/60 p-2.5 text-[11px] leading-relaxed text-subtle">
        Os controles dos recursos pendentes aparecem quando o motor de IA correspondente estiver implementado e
        testado. A FREE MAGIC não simula resultados.
      </p>
    </section>
  )
}
