'use client'

import { useState, useEffect, useRef, useCallback } from 'react'
import {
  getPipelineStatus,
  runPipeline,
  runEmbedPipeline,
  getSchedulerStatus,
  schedulerRunNow,
  schedulerPauseJob,
  schedulerResumeJob,
} from '@/lib/api'
import type { PipelineState, SchedulerState } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Play, RefreshCw, Loader2, Cpu, Clock, Pause, CirclePlay } from 'lucide-react'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'

const STATUS_COLOR: Record<string, string> = {
  idle: 'text-muted-foreground',
  running: 'text-amber-400',
  done: 'text-emerald-400',
  error: 'text-destructive',
}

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
          <span className={cn('text-xs font-mono capitalize', STATUS_COLOR[state.status])}>
            {state.status}
          </span>
        </div>
        <div className="flex gap-4 mt-0.5 text-xs text-muted-foreground font-mono">
          {state.next_run_time && (
            <span className="flex items-center gap-1">
              <Clock className="size-3" />
              in {countdown}
            </span>
          )}
          {state.last_run && <span>last {formatTime(state.last_run)}</span>}
        </div>
      </div>
      <div className="flex gap-1">
        <Button size="icon" variant="ghost" onClick={onRunNow} title="Run now">
          <CirclePlay className="size-3" />
        </Button>
        {isPaused ? (
          <Button size="icon" variant="ghost" onClick={onResume} title="Resume">
            <Play className="size-3" />
          </Button>
        ) : (
          <Button size="icon" variant="ghost" onClick={onPause} title="Pause">
            <Pause className="size-3" />
          </Button>
        )}
      </div>
    </div>
  )
}

export default function PipelinePage() {
  const [pipeline, setPipeline] = useState<PipelineState | null>(null)
  const [scheduler, setScheduler] = useState<SchedulerState | null>(null)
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
      toast.info(r.status === 'already_running' ? 'Pipeline already running' : 'Ingestion started')
      await fetchAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to start pipeline')
    } finally {
      setRunning(false)
    }
  }

  const handleEmbed = async () => {
    setEmbedding(true)
    try {
      await runEmbedPipeline()
      toast.info('Embed pipeline started')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to start embed pipeline')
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
        toast.info(`${job} job triggered`)
      } else if (action === 'pause') {
        const s = await schedulerPauseJob(job)
        setScheduler(s)
        toast.info(`${job} paused`)
      } else {
        const s = await schedulerResumeJob(job)
        setScheduler(s)
        toast.info(`${job} resumed`)
      }
      await fetchAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Action failed')
    }
  }

  const status = pipeline?.status ?? 'idle'

  return (
    <div className="p-6 space-y-6 max-w-2xl">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-mono font-semibold">Pipeline Monitor</h1>
        <Button variant="ghost" size="icon" onClick={fetchAll} title="Refresh">
          <RefreshCw className="size-3.5" />
        </Button>
      </div>

      {/* Manual pipeline status */}
      {loading ? (
        <Skeleton className="h-36" />
      ) : (
        <div className={cn('rounded-lg p-4 space-y-3', STATUS_BG[status])}>
          <div className="flex items-center gap-2">
            {status === 'running' && <Loader2 className="size-4 animate-spin text-amber-400" />}
            <span className={cn('text-sm font-mono font-semibold capitalize', STATUS_COLOR[status])}>
              {status}
            </span>
            <span className="text-sm text-muted-foreground">— manual run</span>
          </div>

          <div className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm">
            {pipeline?.started_at && (
              <>
                <span className="text-muted-foreground">Started</span>
                <span className="font-mono">{new Date(pipeline.started_at).toLocaleTimeString()}</span>
              </>
            )}
            {pipeline?.finished_at && (
              <>
                <span className="text-muted-foreground">Finished</span>
                <span className="font-mono">{new Date(pipeline.finished_at).toLocaleTimeString()}</span>
              </>
            )}
          </div>

          {pipeline?.result && !pipeline.result.error && (
            <div className="grid grid-cols-3 gap-2 pt-1">
              {[
                { label: 'Inserted', val: pipeline.result.total_inserted },
                { label: 'Skipped', val: pipeline.result.total_skipped },
                { label: 'Errors', val: pipeline.result.total_errors },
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
            <><Loader2 className="size-3.5 animate-spin" /> Starting...</>
          ) : (
            <><Play className="size-3.5" /> Run Ingestion</>
          )}
        </Button>
        <Button variant="outline" onClick={handleEmbed} disabled={embedding} size="sm">
          {embedding ? (
            <><Loader2 className="size-3.5 animate-spin" /> Starting...</>
          ) : (
            <><Cpu className="size-3.5" /> Run Embeddings</>
          )}
        </Button>
      </div>

      {/* Scheduler status */}
      {!loading && scheduler && (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <p className="text-sm font-medium uppercase tracking-wider text-muted-foreground">
              Scheduled Jobs
            </p>
            <span
              className={cn(
                'text-xs font-mono px-1.5 py-0.5 rounded',
                scheduler.running
                  ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-900/40'
                  : 'bg-muted text-muted-foreground',
              )}
            >
              {scheduler.running ? 'active' : 'stopped'}
            </span>
          </div>
          <div className="bg-card border border-border rounded-lg px-4">
            <SchedulerJobRow
              label="Ingestion"
              state={scheduler.ingestion}
              schedulerRunning={scheduler.running}
              onRunNow={() => handleSchedulerAction('run', 'ingestion')}
              onPause={() => handleSchedulerAction('pause', 'ingestion')}
              onResume={() => handleSchedulerAction('resume', 'ingestion')}
            />
            <SchedulerJobRow
              label="Embeddings"
              state={scheduler.embedding}
              schedulerRunning={scheduler.running}
              onRunNow={() => handleSchedulerAction('run', 'embedding')}
              onPause={() => handleSchedulerAction('pause', 'embedding')}
              onResume={() => handleSchedulerAction('resume', 'embedding')}
            />
          </div>
        </div>
      )}

      <div className="text-sm text-muted-foreground space-y-1">
        <p>
          <span className="text-foreground">Ingestion</span> — scrapes job boards and stores new listings.
        </p>
        <p>
          <span className="text-foreground">Embeddings</span> — generates vectors and computes match scores.
        </p>
        {pipeline?.status === 'running' && (
          <p className="text-amber-400 mt-2">Auto-refreshing every 5 seconds...</p>
        )}
      </div>
    </div>
  )
}
