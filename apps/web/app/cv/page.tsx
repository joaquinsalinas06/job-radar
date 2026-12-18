'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { listCVs, pdfUrl } from '@/lib/api'
import type { CVGeneration } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Button } from '@/components/ui/button'
import { Download, FileCode, FileText } from 'lucide-react'
import { EmptyState, PageHeader } from '@/components/page-header'

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

export default function CVPage() {
  const [cvs, setCvs] = useState<CVGeneration[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listCVs()
      .then(setCvs)
      .catch((e) => setError(e instanceof Error ? e.message : 'No se pudieron cargar los CVs'))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="h-full overflow-y-auto">
    <div className="mx-auto max-w-5xl space-y-5 px-8 py-6">
      <PageHeader icon={FileText} title="Mis CVs" description={loading ? 'Cargando…' : `${cvs.length} generados`} />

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
        <EmptyState icon={FileText} title="Aún no generaste ningún CV">Abre una oferta, entra a «Mi CV» y pulsa «Crear PDF».</EmptyState>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {cvs.map((cv, i) => (
            <div
              key={cv.id}
              className="surface surface-hover rise p-4 space-y-3"
              style={{ '--i': i } as React.CSSProperties}
            >
              <div className="flex items-start justify-between gap-2">
                <Link href={`/jobs/${cv.job_id}`} className="min-w-0 space-y-0.5 text-sm hover:underline">
                  <p className="line-clamp-2 font-medium">{cv.title}</p>
                  <p className="truncate text-muted-foreground">{cv.company}</p>
                </Link>
                <ScoreBadge score={cv.ats_score} />
              </div>
              {cv.created_at && (
                <p className="text-xs text-muted-foreground font-mono">
                  {new Date(`${cv.created_at.replace(/Z$/, '')}Z`).toLocaleString('es-PE', {
                    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
                  })} · {cv.custom ? 'editado por ti' : 'automático'}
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
    </div>
  )
}
