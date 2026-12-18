'use client'

import { startTransition, useState, useEffect, useRef } from 'react'
import Link from 'next/link'
import { listJobs } from '@/lib/api'
import { listCache, previews, startSearch, useSearchRun } from '@/lib/search-store'
import { Morph } from '@/components/morph'
import type { JobListItem } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { EmptyState, PageHeader } from '@/components/page-header'
import { ActivityPanel } from '@/components/activity-panel'
import { SearchStage } from '@/components/search-stage'
import { Picker } from '@/components/picker'
import { AnalysisBar, RatingChip, salaryText } from '@/components/offer'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  ArrowDownWideNarrow, Banknote, Check, ChevronRight, Gauge, Globe, GraduationCap, House, Loader2, MapPin, Radar, Search,
  Gift, SearchX, Tag, ThumbsUp, TriangleAlert, Wifi,
} from 'lucide-react'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 40
// Los mismos nombres que config/salary.yaml
const BENEFITS = ['planilla', 'EPS', 'seguro', 'bono', 'utilidades', 'capacitación', 'línea de carrera', 'remoto', 'híbrido', 'horario flexible', 'días libres extra', 'alimentación', 'convenio de prácticas']
const REMOTE_LABEL: Record<string, string> = { remote: 'Remoto', hybrid: 'Híbrido', onsite: 'Presencial' }
const AREAS = [
  { value: '', label: 'Todas', icon: Globe },
  { value: 'home', label: 'En Perú', icon: House },
  { value: 'remote', label: 'Remotas', icon: Wifi },
]

export default function JobsPage() {
  const [data, setData] = useState(listCache.data)
  const [loading, setLoading] = useState(!listCache.data)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFilters] = useState(listCache.filters)
  const { running, step, progress, entries, version, sources, runId, attention } = useSearchRun()
  const [hiddenRun, setHiddenRun] = useState(0)
  const scroller = useRef<HTMLDivElement>(null)
  const sentinel = useRef<HTMLDivElement>(null)
  const shown = useRef(listCache.data?.jobs.length ?? 0)

  const { search, area, remote, seniority, minScore, sort, benefit, rating, minSalary, discarded, pages } = filters
  const [refreshed, setRefreshed] = useState(0)
  const update = (patch: Partial<typeof filters>) => {
    scroller.current?.scrollTo({ top: 0, behavior: 'smooth' })
    startTransition(() => setFilters((f) => ({ ...f, pages: 1, ...patch })))
  }

  useEffect(() => { listCache.filters = filters }, [filters])
  useEffect(() => { if (scroller.current) scroller.current.scrollTop = listCache.scroll }, [])

  // Se mantiene la lista anterior mientras llega la nueva: sin parpadeo al filtrar.
  useEffect(() => {
    let stale = false
    const timer = setTimeout(() => {
      listJobs({
        q: search || undefined,
        area: area || undefined,
        remote: remote || undefined,
        seniority: seniority || undefined,
        min_score: minScore ? parseFloat(minScore) : undefined,
        sort,
        benefit: benefit || undefined,
        rating: rating || undefined,
        min_salary: minSalary || undefined,
        discarded,
        limit: PAGE_SIZE * pages,
      })
        .then((res) => {
          if (stale) return
          listCache.data = res
          const growing = res.jobs.length > shown.current && pages > 1
          shown.current = res.jobs.length
          const apply = () => { setData(res); setError(null); setLoading(false) }
          // Al cargar más no se animan: sería capturar cientos de tarjetas y trabar el scroll.
          if (growing) apply()
          else startTransition(apply)
        })
        .catch((e) => {
          if (stale) return
          setError(e instanceof Error ? e.message : 'No se pudieron cargar las ofertas')
          setLoading(false)
        })
    }, search ? 200 : 0)
    return () => { stale = true; clearTimeout(timer) }
  }, [search, area, remote, seniority, minScore, sort, benefit, rating, minSalary, discarded, pages, version, refreshed])

  const jobs = data?.jobs ?? []
  const total = data?.total ?? 0
  const more = jobs.length < total && jobs.length >= PAGE_SIZE * pages

  // Scroll continuo: al acercarse al final llegan las siguientes.
  useEffect(() => {
    const target = sentinel.current
    if (!target || !more) return
    const observer = new IntersectionObserver(
      ([entry]) => { if (entry.isIntersecting) setFilters((f) => ({ ...f, pages: f.pages + 1 })) },
      { root: scroller.current, rootMargin: '600px' },
    )
    observer.observe(target)
    return () => observer.disconnect()
  }, [more, pages])

  return (
    <div className="flex h-full">
      <div ref={scroller} onScroll={(e) => { listCache.scroll = e.currentTarget.scrollTop }}
        className="min-w-0 flex-1 overflow-y-auto overscroll-contain">
        <div className="px-3 pt-6 pb-3 sm:px-8">
          <PageHeader
            icon={Radar}
            title="Ofertas"
            description={data ? `${data.total} ${discarded ? 'descartadas' : 'para ti'}` : 'Cargando…'}
          >
            <Button size="lg" onClick={() => startSearch()} disabled={running}>
              {running ? <Loader2 className="animate-spin" /> : <Radar />}
              {running ? 'Buscando…' : 'Buscar ofertas'}
            </Button>
          </PageHeader>
        </div>

        <div className="sticky top-0 z-20 flex flex-wrap items-center gap-2 border-b border-border bg-background/95 px-3 py-3 sm:px-8">
          <div role="group" aria-label="Zona" className="surface relative flex p-1">
            <span aria-hidden className="absolute inset-y-1 left-1 w-24 rounded-md bg-accent sm:w-32 transition-transform duration-300 ease-[var(--ease-out)]"
              style={{ transform: `translateX(${AREAS.findIndex((a) => a.value === area) * 100}%)` }} />
            {AREAS.map(({ value, label, icon: Icon }) => (
              <button key={label} type="button" aria-pressed={area === value} onClick={() => update({ area: value })}
                className="relative flex w-24 items-center sm:w-32 justify-center gap-1.5 py-1 text-sm text-muted-foreground transition-colors aria-pressed:text-foreground">
                <Icon className="size-3.5" /> {label}
                {data && <span className="font-mono text-xs opacity-60">{data.counts[(value || 'all') as keyof typeof data.counts]}</span>}
              </button>
            ))}
          </div>
          <div className="relative min-w-48 flex-1">
            <Search className="absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <input
              aria-label="Buscar por título o empresa"
              placeholder="Buscar por título o empresa"
              value={search}
              onChange={(e) => setFilters((f) => ({ ...f, pages: 1, search: e.target.value }))}
              className="field w-full pl-8"
            />
          </div>
          <Picker label="Modalidad" icon={Globe} value={remote} onChange={(v) => update({ remote: v })}
            options={[['', 'Toda modalidad'], ['remote', 'Remoto'], ['hybrid', 'Híbrido'], ['onsite', 'Presencial']]} />
          <Picker label="Nivel" icon={GraduationCap} value={seniority} onChange={(v) => update({ seniority: v })}
            options={[['', 'Todo nivel'], ['intern', 'Practicante'], ['junior', 'Junior'], ['mid', 'Semi senior'], ['senior', 'Senior'], ['lead', 'Lead']]} />
          <Picker label="Puntaje mínimo" icon={Gauge} value={minScore} onChange={(v) => update({ minScore: v })}
            options={[['', 'Cualquier puntaje'], ['0.85', '85 o más'], ['0.70', '70 o más'], ['0.50', '50 o más']]} />
          <Picker label="Veredicto" icon={ThumbsUp} value={rating} onChange={(v) => update({ rating: v })}
            options={[['', 'Todo veredicto'], ['buena', 'Buenas'], ['regular', 'Regulares'], ['mala', 'Malas']]} />
          <Picker label="Beneficio" icon={Gift} value={benefit} onChange={(v) => update({ benefit: v })}
            options={[['', 'Cualquier beneficio'], ...BENEFITS.map((b): [string, string] => [b, b])]} />
          <Picker label="Orden" icon={ArrowDownWideNarrow} value={sort} onChange={(v) => update({ sort: v as 'date' | 'score' | 'salary' })}
            options={[['score', 'Mejor puntaje'], ['salary', 'Mayor sueldo'], ['date', 'Más recientes']]} />
          {minSalary > 0 && (
            <button type="button" onClick={() => update({ minSalary: 0 })} className="field flex items-center gap-1.5 border-sage bg-accent" title="Quitar">
              <Banknote className="size-3.5" /> Desde S/ {minSalary.toLocaleString('en-US')} ✕
            </button>
          )}
          <button type="button" aria-pressed={discarded} onClick={() => update({ discarded: !discarded })}
            className="field flex items-center gap-1.5 aria-pressed:border-sage aria-pressed:bg-accent">
            <SearchX className="size-3.5" /> Descartadas
          </button>
        </div>

        <div className="px-3 py-5 sm:px-8">
          {attention && (
            <p role="alert" className="surface rise flex items-center gap-2 border-amber-500/40 px-4 py-3 text-sm text-amber-400">
              <TriangleAlert className="size-4 shrink-0" /> {attention} Resuélvelo en esa ventana y la búsqueda sigue sola.
            </p>
          )}
          {runId > 0 && hiddenRun !== runId && (
            <SearchStage key={runId} sources={sources} step={step} progress={progress} running={running}
              onClose={() => setHiddenRun(runId)} />
          )}

          <AnalysisBar onAdvance={() => setRefreshed((n) => n + 1)} />

          {error && (
            <div className="surface mb-4 flex items-center gap-2 px-4 py-3 text-sm text-destructive-foreground">
              <TriangleAlert className="size-4 shrink-0" /> {error}
            </div>
          )}

          <div className="space-y-2.5">
            {loading
              ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24 w-full rounded-lg" />)
              : jobs.map((job, i) => (
                  <Morph key={job.id}>
                    <JobCard job={job} index={i % PAGE_SIZE} />
                  </Morph>
                ))}
          </div>

          {!loading && !error && jobs.length === 0 && (
            <EmptyState icon={SearchX} title="No hay ofertas con esos filtros">
              {total === 0 && !discarded && !search && !area
                ? 'Pulsa «Buscar ofertas» y aparecerán aquí a medida que lleguen.'
                : 'Quita algún filtro o mira las descartadas.'}
            </EmptyState>
          )}

          <div ref={sentinel} className="flex h-14 items-center justify-center text-xs text-muted-foreground">
            {more ? <Loader2 className="size-4 animate-spin" /> : jobs.length > 6 ? 'Eso es todo' : null}
          </div>
        </div>
      </div>

      <ActivityPanel entries={entries} running={running} step={step} progress={progress} />
    </div>
  )
}

function JobCard({ job, index }: { job: JobListItem; index: number }) {
  const matched = job.matched ?? []
  const missing = job.skill_gaps?.length ?? 0
  const pay = salaryText(job)
  return (
    <Link
      href={`/jobs/${job.id}`}
      onClick={() => previews.set(job.id, job)}
      className="surface surface-hover lazy-card rise group flex items-start gap-3 px-3 py-3.5 sm:items-center sm:gap-4 sm:px-4"
      style={{ '--i': index } as React.CSSProperties}
    >
      <Morph name={`job-${job.id}-score`}>
        <ScoreBadge score={job.match_score} />
      </Morph>
      <div className="min-w-0 flex-1">
        <Morph name={`job-${job.id}-title`}>
          <h3 className="w-fit max-w-full truncate text-sm font-medium">{job.title}</h3>
        </Morph>
        <p className="flex items-center gap-1.5 truncate text-sm text-muted-foreground">
          <span className="truncate">{job.company}</span>
          {job.location && <><span aria-hidden>·</span><MapPin className="size-3 shrink-0" /><span className="truncate">{job.location}</span></>}
        </p>
        {job.discard_reason && <p className="mt-1 text-xs text-amber-400">{job.discard_reason}</p>}
        {job.location_note && (
          <p className="mt-1 flex items-center gap-1 text-xs text-amber-400">
            <TriangleAlert className="size-3 shrink-0" /> {job.location_note}
          </p>
        )}
        <div className="mt-2 flex flex-wrap gap-1.5">
          {job.home && <span className="chip border-sage bg-sage/20 text-foreground"><House /> Perú</span>}
          {job.remote_type && <span className="chip"><Globe /> {REMOTE_LABEL[job.remote_type] ?? job.remote_type}</span>}
          {job.seniority && <span className="chip"><GraduationCap /> {job.seniority}</span>}
          <RatingChip rating={job.rating} />
          {pay && <span className="chip border-sage bg-sage/20 font-medium text-foreground"><Banknote /> {pay}</span>}
          {job.benefits.slice(0, 3).map((b) => <span key={b} className="chip max-sm:hidden"><Gift /> {b}</span>)}
          {matched.slice(0, 5).map((tech) => (
            <span key={tech} className="chip border-sage/40 font-mono text-foreground max-sm:nth-[n+7]:hidden"><Check className="text-emerald-400" /> {tech}</span>
          ))}
          {missing > 0 && <span className="chip">te {missing === 1 ? 'falta 1' : `faltan ${missing}`}</span>}
          {job.category && <span className="chip"><Tag /> {job.category}</span>}
          {job.tags?.slice(0, 3).map((tag) => <span key={tag} className="chip max-sm:hidden">{tag}</span>)}
          <span className="chip font-mono opacity-70">{job.source}{job.also_in.length > 0 && ` +${job.also_in.length}`}</span>
        </div>
      </div>
      <ChevronRight className={cn('size-4 shrink-0 text-muted-foreground transition-transform duration-200 max-sm:hidden', 'group-hover:translate-x-1 group-hover:text-foreground')} />
    </Link>
  )
}
