'use client'

import { useState, useEffect, useRef, useCallback } from 'react'
import {
  getPipelineStatus,
  getQuality,
  runPipeline,
  runEmbedPipeline,
  getSchedulerStatus,
  schedulerRunNow,
  schedulerPauseJob,
  schedulerResumeJob,
} from '@/lib/api'
import type { PipelineState, QualityReport, SchedulerState } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Activity, Play, RefreshCw, Loader2, Cpu, Clock, Pause, CirclePlay } from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'

const STATUS_COLOR: Record<string, string> = {
  idle: 'text-muted-foreground',
  running: 'text-amber-400',
  done: 'text-emerald-400',
  error: 'text-destructive',
}

const STATUS_LABEL: Record<string, string> = { idle: 'En espera', running: 'En marcha', done: 'Terminada', error: 'Con error' }

const STATUS_BG: Record<string, string> = {
  idle: 'bg-muted/30 border border-border',
  running: 'bg-amber-950/30 border border-amber-900/40',
  done: 'bg-emerald-950/30 border border-emerald-900/40',
  error: 'bg-destructive/10 border border-destructive/20',
}

function formatCountdown(isoString: string | null): string {
  if (!isoString) return '—'
  const diff = new Date(isoString).getTime() - Date.now()
  if (diff <= 0) return 'now'
  const h = Math.floor(diff / 3_600_000)
  const m = Math.floor((diff % 3_600_000) / 60_000)
  const s = Math.floor((diff % 60_000) / 1_000)
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

function formatTime(isoString: string | null): string {
  if (!isoString) return '—'
  return new Date(isoString).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function SchedulerJobRow({
  label,
  state,
  onPause,
  onResume,
  onRunNow,
  schedulerRunning,
}: {
  label: string
  state: SchedulerState['ingestion']
  onPause: () => void
  onResume: () => void
  onRunNow: () => void
  schedulerRunning: boolean
}) {
  const [countdown, setCountdown] = useState(formatCountdown(state.next_run_time))

  useEffect(() => {
    setCountdown(formatCountdown(state.next_run_time))
    const id = setInterval(() => setCountdown(formatCountdown(state.next_run_time)), 1000)
    return () => clearInterval(id)
  }, [state.next_run_time])

  const isPaused = !state.next_run_time && schedulerRunning

  return (
    <div className="flex items-center gap-3 py-2 border-b border-border last:border-0">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium">{label}</span>
          <span className={cn('text-xs font-mono ', STATUS_COLOR[state.status])}>
            {STATUS_LABEL[state.status] ?? state.status}
          </span>
        </div>
        <div className="flex gap-4 mt-0.5 text-xs text-muted-foreground font-mono">
          {state.next_run_time && (
            <span className="flex items-center gap-1">
              <Clock className="size-3" />
              en {countdown}
            </span>
          )}
          {state.last_run && <span>última {formatTime(state.last_run)}</span>}
        </div>
      </div>
      <div className="flex gap-1">
        <Button size="icon" variant="ghost" onClick={onRunNow} title="Ejecutar ahora">
          <CirclePlay className="size-3" />
        </Button>
        {isPaused ? (
          <Button size="icon" variant="ghost" onClick={onResume} title="Reanudar">
            <Play className="size-3" />
          </Button>
        ) : (
          <Button size="icon" variant="ghost" onClick={onPause} title="Pausar">
            <Pause className="size-3" />
          </Button>
        )}
      </div>
    </div>
  )
}

const PERU = ['computrabajo', 'bumeran', 'indeed', 'linkedin', 'linkedin_post', 'getonbrd', 'successfactors', 'informal', 'reddit', 'jooble']

function LastRun({ run, stored }: { run: QualityReport['last_run']; stored: Record<string, number> }) {
  // Primero lo de Perú; dentro de cada grupo, lo que más tienes guardado.
  const rank = (name: string) => (PERU.includes(name) ? 1e9 : 0) + (stored[name] ?? 0)
  const sources = [...(run.sources ?? [])].sort((a, b) => rank(b.source) - rank(a.source))
  const max = Math.max(1, ...sources.map((s) => s.new + s.skipped))
  const added = sources.reduce((sum, s) => sum + s.new, 0)
  return (
    <section className="surface rise space-y-2 p-4">
      <h2 className="text-sm font-medium">
        Última búsqueda · {added} nuevas
        {run.finished_at && (
          <span className="ml-2 font-mono text-xs text-muted-foreground">
            {new Date(run.finished_at).toLocaleString('es-PE', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
          </span>
        )}
      </h2>
      <p className="text-xs text-muted-foreground">Primero las fuentes de Perú. Barra: lo que devolvió la última vez (la parte clara es nueva). A la derecha, lo guardado.</p>
      {sources.map((s, i) => (
        <div key={s.source} className="grid grid-cols-[7rem_minmax(2rem,1fr)_4.5rem_3.5rem] items-center gap-2 text-xs">
          <span className="truncate font-mono">{s.source}</span>
          <span className="flex h-2 overflow-hidden rounded-full bg-border">
            <span className="grow-x block bg-primary" style={{ width: `${(s.new / max) * 100}%`, '--i': i } as React.CSSProperties} />
            <span className="grow-x block bg-sage/50" style={{ width: `${(s.skipped / max) * 100}%`, '--i': i } as React.CSSProperties} />
          </span>
          <span className={cn('text-right font-mono tabular-nums', s.error && 'text-destructive')} title={s.error ?? undefined}>
            {s.error ? 'falló' : `${s.new} · ${s.new + s.skipped}`}
          </span>
          <span className="text-right font-mono tabular-nums text-foreground">{stored[s.source] ?? 0}</span>
        </div>
      ))}
      {run.warnings?.map((w) => <p key={w} className="text-xs text-amber-400">{w}</p>)}
    </section>
  )
}

export default function PipelinePage() {
  const [pipeline, setPipeline] = useState<PipelineState | null>(null)
  const [scheduler, setScheduler] = useState<SchedulerState | null>(null)
  const [lastRun, setLastRun] = useState<QualityReport['last_run'] | null>(null)
  const [stored, setStored] = useState<Record<string, number>>({})
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [embedding, setEmbedding] = useState(false)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const fetchAll = useCallback(async () => {
    try {
      const [p, s] = await Promise.all([getPipelineStatus(), getSchedulerStatus()])
      setPipeline(p)
      setScheduler(s)
    } catch {
      // ignore polling errors
    }
  }, [])

  useEffect(() => {
    getQuality().then((q) => { setLastRun(q.last_run); setStored(q.stored) }).catch((e) => toast.error(e instanceof Error ? e.message : 'Falló'))
    fetchAll().finally(() => setLoading(false))
  }, [fetchAll])

  // Auto-refresh every 5s while pipeline running
  useEffect(() => {
    if (intervalRef.current) clearInterval(intervalRef.current)
    if (pipeline?.status === 'running') {
      intervalRef.current = setInterval(fetchAll, 5000)
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
    }
  }, [pipeline?.status, fetchAll])

  const handleRun = async () => {
    setRunning(true)
    try {
      const r = await runPipeline()
      toast.info(r.status === 'already_running' ? 'Ya hay una búsqueda en marcha' : 'Trayendo ofertas')
      await fetchAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'No se pudo iniciar')
    } finally {
      setRunning(false)
    }
  }

  const handleEmbed = async () => {
    setEmbedding(true)
    try {
      await runEmbedPipeline()
      toast.info('Puntuando')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'No se pudo puntuar')
    } finally {
      setEmbedding(false)
    }
  }

  const handleSchedulerAction = async (
    action: 'run' | 'pause' | 'resume',
    job: 'ingestion' | 'embedding',
  ) => {
    try {
      if (action === 'run') {
        await schedulerRunNow(job)
        toast.info('Tarea lanzada')
      } else if (action === 'pause') {
        const s = await schedulerPauseJob(job)
        setScheduler(s)
        toast.info('Tarea pausada')
      } else {
        const s = await schedulerResumeJob(job)
        setScheduler(s)
        toast.info('Tarea reanudada')
      }
      await fetchAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Falló')
    }
  }

  const status = pipeline?.status ?? 'idle'

  return (
    <div className="h-full overflow-y-auto">
    <div className="mx-auto max-w-2xl space-y-6 px-8 py-6">
      <PageHeader icon={Activity} title="Historial" description="Qué trajo cada fuente la última vez.">
        <Button variant="ghost" size="icon" onClick={fetchAll} aria-label="Actualizar">
          <RefreshCw className="size-3.5" />
        </Button>
      </PageHeader>

      {lastRun?.sources && <LastRun run={lastRun} stored={stored} />}

      {/* Manual pipeline status */}
      {loading ? (
        <Skeleton className="h-36" />
      ) : (
        <div className={cn('rounded-lg p-4 space-y-3', STATUS_BG[status])}>
          <div className="flex items-center gap-2">
            {status === 'running' && <Loader2 className="size-4 animate-spin text-amber-400" />}
            <span className={cn('text-sm font-mono font-semibold', STATUS_COLOR[status])}>
              {STATUS_LABEL[status] ?? status}
            </span>
            <span className="text-sm text-muted-foreground">· corrida manual</span>
          </div>

          <div className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm">
            {pipeline?.started_at && (
              <>
                <span className="text-muted-foreground">Inicio</span>
                <span className="font-mono">{new Date(pipeline.started_at).toLocaleTimeString()}</span>
              </>
            )}
            {pipeline?.finished_at && (
              <>
                <span className="text-muted-foreground">Fin</span>
                <span className="font-mono">{new Date(pipeline.finished_at).toLocaleTimeString()}</span>
              </>
            )}
          </div>

          {pipeline?.result && !pipeline.result.error && (
            <div className="grid grid-cols-3 gap-2 pt-1">
              {[
                { label: 'Nuevas', val: pipeline.result.total_inserted },
                { label: 'Repetidas', val: pipeline.result.total_skipped },
                { label: 'Errores', val: pipeline.result.total_errors },
              ].map(({ label, val }) => (
                <div key={label} className="bg-background/60 rounded p-2 text-center">
                  <p className="text-base font-mono font-semibold">{val ?? '—'}</p>
                  <p className="text-xs text-muted-foreground">{label}</p>
                </div>
              ))}
            </div>
          )}

          {pipeline?.result?.error && (
            <p className="text-xs text-destructive font-mono break-all">{pipeline.result.error}</p>
          )}
        </div>
      )}

      {/* Manual actions */}
      <div className="flex gap-3">
        <Button onClick={handleRun} disabled={running || pipeline?.status === 'running'} size="sm">
          {running ? (
            <><Loader2 className="size-3.5 animate-spin" /> Iniciando…</>
          ) : (
            <><Play className="size-3.5" /> Solo traer ofertas</>
          )}
        </Button>
        <Button variant="outline" onClick={handleEmbed} disabled={embedding} size="sm">
          {embedding ? (
            <><Loader2 className="size-3.5 animate-spin" /> Iniciando…</>
          ) : (
            <><Cpu className="size-3.5" /> Solo puntuar</>
          )}
        </Button>
      </div>

      {/* Scheduler status */}
      {!loading && scheduler && (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <p className="text-sm font-medium uppercase tracking-wider text-muted-foreground">
              Tareas programadas
            </p>
            <span
              className={cn(
                'text-xs font-mono px-1.5 py-0.5 rounded',
                scheduler.running
                  ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-900/40'
                  : 'bg-muted text-muted-foreground',
              )}
            >
              {scheduler.running ? 'activas' : 'apagadas'}
            </span>
          </div>
          <div className="surface px-4">
            <SchedulerJobRow
              label="Búsqueda"
              state={scheduler.ingestion}
              schedulerRunning={scheduler.running}
              onRunNow={() => handleSchedulerAction('run', 'ingestion')}
              onPause={() => handleSchedulerAction('pause', 'ingestion')}
              onResume={() => handleSchedulerAction('resume', 'ingestion')}
            />
            <SchedulerJobRow
              label="Puntuación"
              state={scheduler.embedding}
              schedulerRunning={scheduler.running}
              onRunNow={() => handleSchedulerAction('run', 'embedding')}
              onPause={() => handleSchedulerAction('pause', 'embedding')}
              onResume={() => handleSchedulerAction('resume', 'embedding')}
            />
          </div>
        </div>
      )}

    </div>
    </div>
  )
}
