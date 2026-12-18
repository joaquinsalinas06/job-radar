import {
  Brain, Check, CircleAlert, Gauge, Globe, Radio, ScanSearch, Sparkles, Tags, Waypoints, type LucideIcon,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { EmptyState } from '@/components/page-header'
import type { ActivityEntry, SearchState } from '@/lib/search-store'

const STEPS: { key: string; label: string; icon: LucideIcon }[] = [
  { key: 'sources', label: 'Fuentes', icon: Globe },
  { key: 'classify', label: 'Relevancia con Kev', icon: ScanSearch },
  { key: 'embed', label: 'Similitud', icon: Waypoints },
  { key: 'score', label: 'Puntaje', icon: Gauge },
  { key: 'review', label: 'Revisión de Claude', icon: Sparkles },
  { key: 'tag', label: 'Etiquetado', icon: Tags },
]

const ENTRY_ICON: Record<string, LucideIcon> = {
  ingester_error: CircleAlert,
  error: CircleAlert,
  warning: CircleAlert,
  ingester_done: Check,
  complete: Check,
  memory: Brain,
}

export function ActivityPanel({ entries, running, step, progress }: {
  entries: ActivityEntry[]
  running: boolean
  step: string | null
  progress: SearchState['progress']
}) {
  const current = step === 'done' ? STEPS.length : STEPS.findIndex((s) => s.key === step)

  return (
    <aside className="flex w-72 shrink-0 flex-col border-l border-border bg-sidebar max-xl:hidden">
      <div className="flex h-16 items-center justify-between px-5">
        <h2 className="text-sm font-medium">Actividad</h2>
        {running && (
          <span className="flex items-center gap-1.5 text-xs text-emerald-400">
            <Radio className="size-3 motion-safe:animate-pulse" /> En vivo
          </span>
        )}
      </div>

      <ol className="space-y-0.5 border-y border-border px-3 py-3">
        {STEPS.map(({ key, label, icon: Icon }, i) => {
          const done = current > i
          const active = current === i && running
          return (
            <li key={key} className={cn('rounded-md px-2 py-1.5 transition-colors', active && 'bg-accent')}>
              <div className={cn('flex items-center gap-2.5 text-xs', done || active ? 'text-foreground' : 'text-muted-foreground')}>
                {done ? <Check className="size-3.5 text-sage" /> : <Icon className={cn('size-3.5', active && 'text-sage motion-safe:animate-pulse')} />}
                <span className="flex-1">{label}</span>
                {active && progress && <span className="font-mono tabular-nums">{progress.done}/{progress.total}</span>}
              </div>
              {active && progress && progress.total > 0 && (
                <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-border">
                  <div className="h-full origin-left rounded-full bg-sage transition-transform duration-300 ease-out"
                    style={{ transform: `scaleX(${progress.done / progress.total})` }} />
                </div>
              )}
            </li>
          )
        })}
      </ol>

      <div className="flex-1 overflow-y-auto">
        {entries.length === 0 ? (
          <EmptyState icon={Radio} title="Sin actividad">Aquí verás cada fuente mientras busca.</EmptyState>
        ) : (
          <ul aria-live="polite" className="py-2">
            {entries.map((entry) => {
              const Icon = ENTRY_ICON[entry.event] ?? Radio
              const bad = entry.event === 'error' || entry.event === 'ingester_error'
              return (
                <li key={entry.id} className="rise flex gap-2.5 px-5 py-2">
                  <Icon className={cn('mt-0.5 size-3.5 shrink-0',
                    bad ? 'text-destructive' : entry.event === 'warning' ? 'text-amber-400' : 'text-muted-foreground')} />
                  <div className="min-w-0 flex-1">
                    <p className="text-xs leading-relaxed break-words">{entry.message}</p>
                    <p className="font-mono text-[10px] text-muted-foreground">{entry.time}</p>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </aside>
  )
}
