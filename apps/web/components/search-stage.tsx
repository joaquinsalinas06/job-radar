'use client'

import { useEffect, useState } from 'react'
import { ChevronUp, Gauge, ScanSearch, Sparkles, Tags, Waypoints, type LucideIcon } from 'lucide-react'
import type { SearchState, SourceState } from '@/lib/search-store'
import { Button } from '@/components/ui/button'

const W = 1000
const H = 440
const MID = H / 2
const ORIGIN = 60
const SOURCE_X = 300
const STAGES: { key: string; label: string; icon: LucideIcon; x: number }[] = [
  { key: 'classify', label: 'Kev', icon: ScanSearch, x: 560 },
  { key: 'embed', label: 'Similitud', icon: Waypoints, x: 665 },
  { key: 'score', label: 'Puntaje', icon: Gauge, x: 760 },
  { key: 'review', label: 'Claude', icon: Sparkles, x: 855 },
  { key: 'tag', label: 'Etiquetas', icon: Tags, x: 945 },
]

const curve = (x1: number, y1: number, x2: number, y2: number) =>
  `M${x1} ${y1} C${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`

function Particles({ path, count = 3, seconds = 1.6 }: { path: string; count?: number; seconds?: number }) {
  return (
    <g className="motion-reduce:hidden">
      {Array.from({ length: count }, (_, i) => (
        <circle key={i} r="2.6" fill="var(--primary)" opacity="0">
          <animateMotion path={path} dur={`${seconds}s`} begin={`${(i * seconds) / count}s`} repeatCount="indefinite" />
          <animate attributeName="opacity" values="0;1;1;0" dur={`${seconds}s`} begin={`${(i * seconds) / count}s`} repeatCount="indefinite" />
        </circle>
      ))}
    </g>
  )
}

function Edge({ path, lit, delay }: { path: string; lit: boolean; delay: number }) {
  return (
    <path d={path} pathLength={1} fill="none" strokeWidth={lit ? 1.6 : 1}
      stroke={lit ? 'var(--sage)' : 'var(--input)'} strokeDasharray="1" className="stage-draw transition-[stroke] duration-500"
      style={{ animationDelay: `${delay}ms` }} />
  )
}

function Source({ source, y, index }: { source: SourceState; y: number; index: number }) {
  const done = source.status === 'done'
  const color = source.status === 'error' ? 'var(--destructive)' : done ? 'var(--sage)' : 'var(--input)'
  return (
    <g className="stage-pop" style={{ animationDelay: `${250 + index * 60}ms`, transformOrigin: `${SOURCE_X}px ${y}px` }}>
      <circle cx={SOURCE_X} cy={y} r="7" fill={done ? color : 'var(--card)'} stroke={color} strokeWidth="1.5" className="transition-all duration-500" />
      {source.status === 'running' && (
        <circle cx={SOURCE_X} cy={y} r="7" fill="none" stroke="var(--sage)" className="stage-ping motion-reduce:hidden"
          style={{ transformOrigin: `${SOURCE_X}px ${y}px` }} />
      )}
      <text x={SOURCE_X + 16} y={y + 4} fontSize="12" fill="var(--foreground)" className="font-mono">{source.name}</text>
      {source.status !== 'running' && (
        <text x={SOURCE_X + 170} y={y + 4} textAnchor="end" fontSize="12" fill={color} className="stage-pop font-mono"
          style={{ transformOrigin: `${SOURCE_X + 160}px ${y}px` }}>
          {source.status === 'error' ? 'falló' : `+${source.found}`}
        </text>
      )}
    </g>
  )
}

/** El recorrido de una búsqueda, en vivo: un punto que se abre en fuentes y converge en tu top. */
export function SearchStage({ sources, step, progress, running, onClose }: {
  sources: SourceState[]
  step: string | null
  progress: SearchState['progress']
  running: boolean
  onClose: () => void
}) {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setOpen(true), 450) // primero, solo el punto
    return () => clearTimeout(timer)
  }, [])

  const spread = Math.min(34, (H - 50) / Math.max(1, sources.length - 1 || 1))
  const yOf = (i: number) => MID + (i - (sources.length - 1) / 2) * spread
  const current = step === 'done' ? STAGES.length : STAGES.findIndex((s) => s.key === step)
  const found = sources.reduce((sum, s) => sum + s.found, 0)
  const finished = sources.filter((s) => s.status !== 'running').length

  const title = step === 'done' ? 'Listo' : !running ? 'Búsqueda interrumpida'
    : current < 0 ? `Buscando en ${sources.length || '…'} fuentes` : `${STAGES[current].label} en marcha`
  const detail = current < 0 && step !== 'done'
    ? `${finished} de ${sources.length} respondieron · ${found} ofertas nuevas`
    : progress ? `${progress.done} de ${progress.total}` : `${found} ofertas nuevas`

  return (
    <section aria-label="Progreso de la búsqueda" className="surface stage-open mb-4 overflow-hidden">
      <div className="flex items-center gap-3 px-4 pt-3">
        <div className="min-w-0 flex-1" aria-live="polite">
          <p key={title} className="rise text-sm font-medium">{title}</p>
          <p className="font-mono text-xs tabular-nums text-muted-foreground">{detail}</p>
        </div>
        <Button variant="ghost" size="sm" onClick={onClose}><ChevronUp /> Ocultar</Button>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="img" aria-label={`${title}. ${detail}`}>
        {/* ondas del punto de partida */}
        <g className="motion-reduce:hidden">
          {running && [0, 1, 2].map((i) => (
            <circle key={i} cx={ORIGIN} cy={MID} r="14" fill="none" stroke="var(--sage)" className="stage-ping"
              style={{ transformOrigin: `${ORIGIN}px ${MID}px`, animationDelay: `${i * 600}ms` }} />
          ))}
        </g>

        {open && sources.map((source, i) => {
          const y = yOf(i)
          const out = curve(ORIGIN, MID, SOURCE_X, y)
          const into = curve(SOURCE_X + 178, y, STAGES[0].x - 24, MID)
          return (
            <g key={source.name}>
              <Edge path={out} lit={source.status === 'done'} delay={i * 60} />
              {source.status === 'running' && running && <Particles path={out} />}
              <Edge path={into} lit={source.status === 'done' && current >= 0} delay={500 + i * 40} />
              {source.status === 'done' && source.found > 0 && current <= 0 && running && <Particles path={into} count={2} seconds={2.2} />}
              <Source source={source} y={y} index={i} />
            </g>
          )
        })}

        {open && STAGES.map(({ key, label, icon: Icon, x }, i) => {
          const done = current > i
          const active = current === i && running
          const ratio = active && progress?.total ? progress.done / progress.total : done ? 1 : 0
          const from = i === 0 ? null : curve(STAGES[i - 1].x + 24, MID, x - 24, MID)
          return (
            <g key={key}>
              {from && <Edge path={from} lit={current >= i} delay={700 + i * 80} />}
              {from && active && <Particles path={from} seconds={0.9} />}
              <g className="stage-pop" style={{ animationDelay: `${600 + i * 90}ms`, transformOrigin: `${x}px ${MID}px` }}>
                {active && (
                  <circle cx={x} cy={MID} r="22" fill="none" stroke="var(--sage)" className="stage-ping motion-reduce:hidden"
                    style={{ transformOrigin: `${x}px ${MID}px` }} />
                )}
                <circle cx={x} cy={MID} r="22" fill={done ? 'var(--accent)' : 'var(--card)'} stroke="var(--input)" strokeWidth="2" />
                <circle cx={x} cy={MID} r="22" fill="none" stroke="var(--sage)" strokeWidth="2.5" pathLength={100}
                  strokeDasharray="100" strokeDashoffset={100 - ratio * 100} transform={`rotate(-90 ${x} ${MID})`}
                  className="transition-[stroke-dashoffset] duration-500 ease-out" />
                <Icon x={x - 9} y={MID - 9} width={18} height={18} color={done || active ? 'var(--primary)' : 'var(--muted-foreground)'} />
                <text x={x} y={MID + 42} textAnchor="middle" fontSize="12"
                  fill={done || active ? 'var(--foreground)' : 'var(--muted-foreground)'}>{label}</text>
              </g>
            </g>
          )
        })}

        {/* el punto */}
        <g className="stage-pop" style={{ transformOrigin: `${open ? ORIGIN : W / 2}px ${MID}px` }}>
          <circle cx={ORIGIN} cy={MID} r="11" fill="var(--primary)" className="stage-dot"
            style={{ transform: open ? 'none' : `translateX(${W / 2 - ORIGIN}px)` }} />
        </g>
      </svg>
    </section>
  )
}
