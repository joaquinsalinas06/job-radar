'use client'

import { useState, useEffect } from 'react'
import { useParams, useRouter } from 'next/navigation'
import { getJob, generateCV, pdfUrl } from '@/lib/api'
import type { Job, GenerateCVResult } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Button } from '@/components/ui/button'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'
import { ArrowLeft, FileText, Loader2, ExternalLink, Download } from 'lucide-react'
import { toast } from 'sonner'

const SCORE_KEYS = ['semantic', 'keyword', 'skill', 'seniority', 'preferences'] as const

export default function JobDetailPage() {
  const params = useParams<{ id: string }>()
  const router = useRouter()
  const jobId = parseInt(params.id)

  const [job, setJob] = useState<Job | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [generating, setGenerating] = useState(false)
  const [cvResult, setCvResult] = useState<GenerateCVResult | null>(null)

  useEffect(() => {
    getJob(jobId)
      .then(setJob)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load job'))
      .finally(() => setLoading(false))
  }, [jobId])

  const handleGenerate = async () => {
    setGenerating(true)
    try {
      const result = await generateCV(jobId)
      setCvResult(result)
      toast.success(`CV generated — ATS ${Math.round(result.ats_score * 100)}%`)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'CV generation failed')
    } finally {
      setGenerating(false)
    }
  }

  const chartData = job?.score_breakdown
    ? SCORE_KEYS.map((k) => ({
        key: k,
        value: Math.round((job.score_breakdown![k] ?? 0) * 100),
      }))
    : null

  if (error) {
    return (
      <div className="p-6 text-xs text-destructive">{error}</div>
    )
  }

  return (
    <div className="p-6 space-y-4 max-w-4xl">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => router.back()}
        className="text-muted-foreground -ml-1"
      >
        <ArrowLeft className="size-3.5" />
        Back
      </Button>

      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          {loading ? (
            <>
              <Skeleton className="h-6 w-64" />
              <Skeleton className="h-4 w-32" />
            </>
          ) : (
            <>
              <h1 className="text-xl font-mono font-semibold">{job?.title}</h1>
              <p className="text-sm text-muted-foreground">{job?.company}</p>
            </>
          )}
        </div>
        {loading ? (
          <Skeleton className="h-7 w-16" />
        ) : (
          <ScoreBadge score={job?.match_score ?? null} size="md" />
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
        {/* Left: details + chart */}
        <div className="md:col-span-3 space-y-4">
          {/* Meta */}
          <div className="bg-card border border-border rounded-lg p-4">
            {loading ? (
              <div className="space-y-2">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-4 w-full" />
                ))}
              </div>
            ) : (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                <div>
                  <dt className="text-muted-foreground">Remote</dt>
                  <dd className="capitalize font-medium mt-0.5">
                    {job?.remote_type ?? '—'}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Level</dt>
                  <dd className="capitalize font-medium mt-0.5">
                    {job?.seniority ?? '—'}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Salary</dt>
                  <dd className="font-mono font-medium mt-0.5">
                    {job?.salary_min
                      ? `$${(job.salary_min / 1000).toFixed(0)}k`
                      : '—'}
                    {job?.salary_max
                      ? ` – $${(job.salary_max / 1000).toFixed(0)}k`
                      : ''}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Source</dt>
                  <dd className="font-medium mt-0.5">{job?.source ?? '—'}</dd>
                </div>
                {job?.url && (
                  <div className="col-span-2 mt-1">
                    <a
                      href={job.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary hover:underline flex items-center gap-1"
                    >
                      View job posting{' '}
                      <ExternalLink className="size-3" />
                    </a>
                  </div>
                )}
              </dl>
            )}
          </div>

          {/* Score breakdown chart */}
          {loading ? (
            <Skeleton className="h-44 w-full" />
          ) : chartData ? (
            <div className="bg-card border border-border rounded-lg p-4">
              <p className="text-[10px] text-muted-foreground uppercase tracking-wider mb-3">
                Score breakdown
              </p>
              <ResponsiveContainer width="100%" height={150}>
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ left: 0, right: 8 }}
                >
                  <XAxis
                    type="number"
                    domain={[0, 100]}
                    tick={{ fontSize: 10, fill: '#555' }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="key"
                    tick={{ fontSize: 10, fill: '#777' }}
                    tickLine={false}
                    axisLine={false}
                    width={72}
                  />
                  <Tooltip
                    cursor={{ fill: 'rgba(255,255,255,0.03)' }}
                    contentStyle={{
                      background: '#0a0a0a',
                      border: '1px solid #222',
                      borderRadius: 4,
                      fontSize: 11,
                    }}
                    formatter={(val) => [`${val}%`, 'Score']}
                  />
                  <Bar dataKey="value" radius={[0, 2, 2, 0]}>
                    {chartData.map((entry, i) => (
                      <Cell
                        key={i}
                        fill={
                          entry.value >= 75
                            ? '#10b981'
                            : entry.value >= 50
                              ? '#d97706'
                              : '#ef4444'
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : null}

          {/* Stack */}
          {!loading && job?.stack && job.stack.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-[10px] text-muted-foreground uppercase tracking-wider">
                Stack
              </p>
              <div className="flex flex-wrap gap-1.5">
                {job.stack.map((s) => (
                  <span
                    key={s}
                    className="text-[11px] px-2 py-0.5 rounded bg-secondary text-secondary-foreground font-mono"
                  >
                    {s}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* ATS keywords */}
          {!loading && job?.ats_keywords && job.ats_keywords.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-[10px] text-muted-foreground uppercase tracking-wider">
                ATS Keywords
              </p>
              <div className="flex flex-wrap gap-1.5">
                {job.ats_keywords.map((k) => (
                  <span
                    key={k}
                    className="text-[11px] px-2 py-0.5 rounded bg-primary/10 text-primary border border-primary/20 font-mono"
                  >
                    {k}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Skill gaps */}
          {!loading && job?.skill_gaps && job.skill_gaps.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-[10px] text-muted-foreground uppercase tracking-wider">
                Skill gaps
              </p>
              <div className="flex flex-wrap gap-1.5">
                {job.skill_gaps.map((k) => (
                  <span
                    key={k}
                    className="text-[11px] px-2 py-0.5 rounded bg-destructive/10 text-destructive border border-destructive/20 font-mono"
                  >
                    {k}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right: CV generation panel */}
        <div className="md:col-span-2">
          <div className="bg-card border border-border rounded-lg p-4 space-y-3 sticky top-6">
            <p className="text-[10px] text-muted-foreground uppercase tracking-wider flex items-center gap-1.5">
              <FileText className="size-3.5" />
              Generate CV
            </p>

            {cvResult ? (
              <>
                <div className="text-xs space-y-1.5">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">ATS score</span>
                    <ScoreBadge score={cvResult.ats_score} />
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Keyword coverage</span>
                    <span className="font-mono text-[11px]">
                      {Math.round(cvResult.keyword_coverage * 100)}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Bullets selected</span>
                    <span className="font-mono text-[11px]">{cvResult.bullets_selected}</span>
                  </div>
                  {cvResult.missing_keywords.length > 0 && (
                    <div className="pt-1">
                      <p className="text-muted-foreground mb-1">Missing keywords</p>
                      <div className="flex flex-wrap gap-1">
                        {cvResult.missing_keywords.map((k) => (
                          <span
                            key={k}
                            className="text-[11px] px-1.5 py-0.5 rounded bg-destructive/10 text-destructive border border-destructive/20 font-mono"
                          >
                            {k}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
                <a href={pdfUrl(cvResult.id)} target="_blank" rel="noopener noreferrer">
                  <Button size="sm" className="w-full">
                    <Download className="size-3.5" />
                    Download PDF
                  </Button>
                </a>
                <Button
                  variant="outline"
                  size="sm"
                  className="w-full"
                  onClick={handleGenerate}
                  disabled={generating}
                >
                  {generating ? (
                    <Loader2 className="size-3.5 animate-spin" />
                  ) : null}
                  Regenerate
                </Button>
              </>
            ) : (
              <>
                <p className="text-xs text-muted-foreground">
                  Generates a tailored CV selecting bullets from your knowledge base, optimized for
                  this job&apos;s ATS keywords.
                </p>
                <Button
                  size="sm"
                  className="w-full"
                  onClick={handleGenerate}
                  disabled={generating || loading}
                >
                  {generating ? (
                    <>
                      <Loader2 className="size-3.5 animate-spin" />
                      Generating...
                    </>
                  ) : (
                    <>
                      <FileText className="size-3.5" />
                      Generate CV
                    </>
                  )}
                </Button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
