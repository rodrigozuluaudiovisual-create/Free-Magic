import { Tip } from '@/components/ui/tooltip'
import { useBackend } from '@/lib/backend'
import { MODULES, type ModuleDef, type ModuleId } from '@/lib/modules'
import { cn } from '@/lib/utils'

interface SidebarProps {
  active: ModuleId
  onSelect: (id: ModuleId) => void
}

export function Sidebar({ active, onSelect }: SidebarProps) {
  const create = MODULES.filter((m) => m.group === 'create')
  const manage = MODULES.filter((m) => m.group === 'manage')
  return (
    <nav aria-label="Módulos" className="flex w-[60px] shrink-0 flex-col items-center gap-1 border-r border-line bg-panel py-3">
      {create.map((m) => (
        <NavItem key={m.id} module={m} active={active === m.id} onSelect={onSelect} />
      ))}
      <div className="my-2 h-px w-8 bg-line" />
      {manage.map((m) => (
        <NavItem key={m.id} module={m} active={active === m.id} onSelect={onSelect} />
      ))}
    </nav>
  )
}

function NavItem({ module: m, active, onSelect }: { module: ModuleDef; active: boolean; onSelect: (id: ModuleId) => void }) {
  const Icon = m.icon
  const { jobs } = useBackend()
  const pending = m.id === 'queue' ? jobs.filter((j) => j.status === 'running' || j.status === 'queued').length : 0
  return (
    <Tip
      side="right"
      label={
        <span>
          {m.name}
          {m.status !== 'available' && <span className="ml-1.5 text-subtle">· Fase {m.phase}</span>}
        </span>
      }
    >
      <button
        type="button"
        aria-label={m.name}
        aria-current={active ? 'page' : undefined}
        onClick={() => onSelect(m.id)}
        className={cn(
          'group relative flex size-10 cursor-default items-center justify-center rounded-lg transition-all duration-150',
          active ? 'bg-accent-glow text-accent-soft' : 'text-subtle hover:bg-hover hover:text-fg',
        )}
      >
        {active && <span className="absolute -left-[10px] h-5 w-[3px] rounded-r bg-accent shadow-[0_0_10px_var(--color-accent)]" />}
        <Icon className="size-[18px] transition-transform duration-150 group-hover:scale-110" strokeWidth={1.75} />
        {pending > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[9px] font-bold text-white">
            {pending}
          </span>
        )}
      </button>
    </Tip>
  )
}
