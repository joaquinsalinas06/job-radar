'use client'

import { useState, useEffect } from 'react'
import { listCVs, pdfUrl } from '@/lib/api'
import type { CVGeneration } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Button } from '@/components/ui/button'
import { Download, FileCode } from 'lucide-react'

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

export default function CVPage() {
  const [cvs, setCvs] = useState<CVGeneration[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listCVs()
      .then(setCvs)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load CVs'))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-mono font-semibold">CV History</h1>
        {!loading && (
          <span className="text-sm text-muted-foreground font-mono">
            {cvs.length} generated
          </span>
        )}
      </div>

      {error && (
        <div className="text-sm text-destructive bg-destructive/10 border border-destructive/20 rounded px-3 py-2">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : cvs.length === 0 ? (
        <div className="text-center py-20 text-sm text-muted-foreground">
          No CVs generated yet. Go to a job and click Generate CV.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {cvs.map((cv) => (
            <div
              key={cv.id}
              className="bg-card border border-border rounded-lg p-4 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm space-y-0.5">
                  <p className="font-mono font-medium">CV #{cv.id}</p>
                  <p className="text-muted-foreground">Job #{cv.job_id}</p>
                </div>
                <ScoreBadge score={cv.ats_score} />
              </div>
              {cv.created_at && (
                <p className="text-xs text-muted-foreground font-mono">
                  {new Date(cv.created_at).toLocaleDateString('en-US', {
                    year: 'numeric',
                    month: 'short',
                    day: 'numeric',
                  })}
                </p>
              )}
              <div className="flex gap-2">
                {cv.pdf_path && (
                  <a
                    href={pdfUrl(cv.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex-1"
                  >
                    <Button size="sm" variant="outline" className="w-full text-xs">
                      <Download className="size-3" />
                      PDF
                    </Button>
                  </a>
                )}
                <a
                  href={`${API_URL}/api/cv/${cv.id}/latex`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex-1"
                >
                  <Button size="sm" variant="ghost" className="w-full text-xs">
                    <FileCode className="size-3" />
                    LaTeX
                  </Button>
                </a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
