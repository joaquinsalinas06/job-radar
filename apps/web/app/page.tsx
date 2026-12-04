'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { listJobs, runPipeline } from '@/lib/api'
import type { JobListItem, JobListResponse } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Skeleton } from '@/components/ui/skeleton'
import { Search, Play, ChevronLeft, ChevronRight, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'
const PAGE_SIZE = 50

interface ActivityEntry {
  id: number
  event: string
  source?: string
  message: string
  time: string
}

function eventToMessage(data: Record<string, unknown>): string {
  switch (data.event) {
    case 'start': return 'Pipeline started'
    case 'ingester_start': return `Fetching from ${data.source}...`
    case 'ingester_done': return `${data.source}: ${data.new ?? 0} new, ${data.skipped ?? 0} skipped`
    case 'ingester_error': return `${data.source} failed: ${data.error}`
    case 'complete': return 'Pipeline complete'
    default: return JSON.stringify(data)
  }
}

type SortMode = 'date' | 'score'

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-md border border-border bg-card/30 text-xs text-muted-foreground">
      {children}
    </span>
  )
}

export default function JobsPage() {
  const router = useRouter()
  const [data, setData] = useState<JobListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [remote, setRemote] = useState('')
  const [seniority, setSeniority] = useState('')
  const [minScore, setMinScore] = useState('')
  const [sort, setSort] = useState<SortMode>('date')
  const [offset, setOffset] = useState(0)
  const [running, setRunning] = useState(false)
  const [activityLog, setActivityLog] = useState<ActivityEntry[]>([])
  const esRef = useRef<EventSource | null>(null)

  const fetchJobs = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listJobs({
        remote: remote || undefined,
        seniority: seniority || undefined,
        min_score: minScore ? parseFloat(minScore) : undefined,
        sort,
        limit: PAGE_SIZE,
        offset,
      })
      setData(res)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load jobs')
    } finally {
      setLoading(false)
    }
  }, [remote, seniority, minScore, sort, offset])

  useEffect(() => { fetchJobs() }, [fetchJobs])

  useEffect(() => { setOffset(0) }, [remote, seniority, minScore, sort])

  const startPipeline = () => {
    if (running) return
    setRunning(true)

    const es = new EventSource(`${API_URL}/api/pipeline/run-stream`)
    esRef.current = es

    es.onmessage = (e) => {
      const raw = JSON.parse(e.data) as Record<string, unknown>
      const entry: ActivityEntry = {
        id: Date.now() + Math.random(),
        event: String(raw.event ?? ''),
        source: raw.source as string | undefined,
        message: eventToMessage(raw),
        time: new Date().toLocaleTimeString(),
      }
      setActivityLog((prev) => [entry, ...prev.slice(0, 30)])
      if (raw.event === 'complete') {
        es.close()
        esRef.current = null
        setRunning(false)
        fetchJobs()
      }
    }

    es.onerror = () => {
      es.close()
      esRef.current = null
      setRunning(false)
      setActivityLog((prev) => [
        { id: Date.now(), event: 'error', message: 'Connection lost', time: new Date().toLocaleTimeString() },
        ...prev,
      ])
    }
  }

  useEffect(() => () => { esRef.current?.close() }, [])

  const jobs = data?.jobs ?? []
  const filtered = search
    ? jobs.filter(
        (j) =>
          j.title.toLowerCase().includes(search.toLowerCase()) ||
          j.company.toLowerCase().includes(search.toLowerCase()),
      )
    : jobs

  const total = data?.total ?? 0
  const page = Math.floor(offset / PAGE_SIZE) + 1
  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="flex flex-col h-screen">
      {/* Sticky header */}
      <div className="sticky top-0 z-40 border-b border-border bg-background/95 backdrop-blur-sm">
        <div className="px-8 py-4 flex items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-medium text-foreground">Posiciones disponibles</h2>
            {!loading && data && (
              <p className="text-sm text-muted-foreground mt-0.5">{data.total} vacantes</p>
            )}
          </div>

          <div className="flex items-center gap-2 flex-1 max-w-xl">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
              <Input
                placeholder="Buscar título o empresa..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-8 h-9 text-sm"
              />
            </div>

            <select
              value={remote}
              onChange={(e) => setRemote(e.target.value)}
              className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="">All remote</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="office">Office</option>
            </select>

            <select
              value={seniority}
              onChange={(e) => setSeniority(e.target.value)}
              className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="">All levels</option>
              <option value="intern">Intern</option>
              <option value="junior">Junior</option>
              <option value="mid">Mid</option>
              <option value="senior">Senior</option>
              <option value="lead">Lead</option>
            </select>

            <select
              value={minScore}
              onChange={(e) => setMinScore(e.target.value)}
              className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="">Min score</option>
              <option value="0.85">85%+</option>
              <option value="0.70">70%+</option>
              <option value="0.50">50%+</option>
            </select>

            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as SortMode)}
              className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="date">Date</option>
              <option value="score">Score</option>
            </select>
          </div>

          <Button
            variant="outline"
            onClick={startPipeline}
            disabled={running}
            className="shrink-0"
          >
            {running ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5" />
            )}
            {running ? 'Running...' : 'Run Pipeline'}
          </Button>
        </div>
      </div>

      {/* Content: job list + activity panel */}
      <div className="flex flex-1 overflow-hidden">
        {/* Job list */}
        <div className="flex-1 overflow-y-auto">
          {error && (
            <div className="m-4 text-sm text-destructive bg-destructive/10 border border-destructive/20 rounded px-3 py-2">
              {error}
            </div>
          )}

          <div className="divide-y divide-border">
            {loading
              ? Array.from({ length: 10 }).map((_, i) => (
                  <div key={i} className="px-6 py-4">
                    <div className="flex items-start justify-between gap-4 mb-2">
                      <div className="flex-1 space-y-1.5">
                        <Skeleton className="h-4 w-48" />
                        <Skeleton className="h-3 w-28" />
                      </div>
                      <Skeleton className="h-6 w-12" />
                    </div>
                    <div className="flex gap-1.5 mt-3">
                      <Skeleton className="h-5 w-16" />
                      <Skeleton className="h-5 w-12" />
                    </div>
                  </div>
                ))
              : filtered.length === 0
                ? (
                    <div className="flex items-center justify-center py-24 text-sm text-muted-foreground">
                      No jobs found
                    </div>
                  )
                : filtered.map((job) => (
                    <JobCard
                      key={job.id}
                      job={job}
                      onClick={() => router.push(`/jobs/${job.id}`)}
                    />
                  ))}
          </div>

          {/* Pagination */}
          {!loading && totalPages > 1 && (
            <div className="flex items-center justify-between px-6 py-3 border-t border-border">
              <span className="text-sm text-muted-foreground">
                Page {page} of {totalPages}
              </span>
              <div className="flex gap-1">
                <Button
                  variant="outline"
                  size="icon"
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  disabled={offset === 0}
                >
                  <ChevronLeft className="size-3.5" />
                </Button>
                <Button
                  variant="outline"
                  size="icon"
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                  disabled={offset + PAGE_SIZE >= total}
                >
                  <ChevronRight className="size-3.5" />
                </Button>
              </div>
            </div>
          )}
        </div>

        {/* Activity panel */}
        <aside className="w-72 border-l border-border flex flex-col flex-shrink-0 bg-background">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between">
            <h3 className="text-base font-medium text-foreground">Activity</h3>
            {running && (
              <span className="flex items-center gap-1.5 text-sm text-emerald-400">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                Live
              </span>
            )}
          </div>

          <ScrollArea className="flex-1">
            <div className="divide-y divide-border">
              {activityLog.length === 0 ? (
                <div className="px-6 py-8 text-sm text-muted-foreground text-center">
                  Run the pipeline to see activity
                </div>
              ) : (
                activityLog.map((entry) => (
                  <div key={entry.id} className="px-6 py-3 hover:bg-card/50 transition-colors">
                    <div className="flex gap-3">
                      <div className="mt-1.5 flex-shrink-0">
                        <div
                          className={cn(
                            'w-1.5 h-1.5 rounded-full',
                            entry.event === 'ingester_error' || entry.event === 'error'
                              ? 'bg-red-500'
                              : entry.event === 'complete'
                                ? 'bg-emerald-500'
                                : 'bg-zinc-500',
                          )}
                        />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-foreground leading-relaxed">{entry.message}</p>
                        <p className="text-xs text-muted-foreground mt-0.5">{entry.time}</p>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </ScrollArea>
        </aside>
      </div>
    </div>
  )
}

function JobCard({ job, onClick }: { job: JobListItem; onClick: () => void }) {
  return (
    <div
      onClick={onClick}
      className="px-6 py-4 cursor-pointer hover:bg-card/50 transition-colors"
    >
      <div className="flex items-start justify-between gap-4 mb-2">
        <div className="flex-1 min-w-0">
          <h3 className="text-base font-medium text-foreground truncate">{job.title}</h3>
          <p className="text-sm text-muted-foreground mt-0.5">{job.company}</p>
        </div>
        <ScoreBadge score={job.match_score} />
      </div>

      <div className="flex flex-wrap gap-1.5 mt-2">
        {job.remote_type && <Tag>{job.remote_type}</Tag>}
        {job.seniority && <Tag>{job.seniority}</Tag>}
        {job.salary_min && (
          <Tag>${(job.salary_min / 1000).toFixed(0)}k+</Tag>
        )}
        <Tag>{job.source}</Tag>
      </div>
    </div>
  )
}
