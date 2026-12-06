import { Wordmark } from '@/components/brand/Logo'
import { Badge } from '@/components/ui/badge'
import type { ModuleDef } from '@/lib/modules'

export function TopBar({ module }: { module: ModuleDef }) {
  return (
    <header className="flex h-11 shrink-0 items-center border-b border-line bg-panel pl-4 pr-3">
      <Wordmark />
      <div className="mx-5 h-5 w-px bg-line" />
      <div key={module.id} className="flex animate-fade-in items-center gap-2.5">
        <span className="text-[13px] font-semibold text-fg">{module.name}</span>
        <span className="hidden text-xs text-subtle md:inline">{module.tagline}</span>
        {module.status !== 'available' && <Badge tone="accent">Fase {module.phase}</Badge>}
      </div>
    </header>
  )
}
