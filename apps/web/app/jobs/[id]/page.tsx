'use client'

import { useCallback, useEffect, useState } from 'react'
import { useParams, useRouter } from 'next/navigation'
import {
  AppWindow, ArrowLeft, ExternalLink, Globe, GraduationCap, Mail, MapPin, RefreshCw, TriangleAlert,
} from 'lucide-react'
import { toast } from 'sonner'
import { getJob, getJobContext, makeInsights, openInBrowser } from '@/lib/api'
import { previews } from '@/lib/search-store'
import type { Job, JobContext } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { JobInsights } from '@/components/job-insights'
import { Fit, Overview } from '@/components/job-brief'
import { CVEditor } from '@/components/cv-editor'
import { Chat } from '@/components/chat'
import { OfferPanel } from '@/components/offer'
import { Morph } from '@/components/morph'
import { Working } from '@/components/working'
import { EmptyState } from '@/components/page-header'
import { Skeleton } from '@/components/ui/skeleton'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

const REMOTE_LABEL: Record<string, string> = { remote: 'Remoto', hybrid: 'Híbrido', onsite: 'Presencial' }

export default function JobDetailPage() {
  const params = useParams<{ id: string }>()
  const router = useRouter()
  const jobId = parseInt(params.id)

  const [job, setJob] = useState<Job | null>(null)
  const [context, setContext] = useState<JobContext | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tagging, setTagging] = useState(false)
  const [tagError, setTagError] = useState<string | null>(null)

  const tag = useCallback((force: boolean) => {
    setTagging(true)
    setTagError(null)
    makeInsights(jobId, force)
      .then(setContext)
      .catch((e) => setTagError(e instanceof Error ? e.message : 'Claude no respondió'))
      .finally(() => setTagging(false))
  }, [jobId])

  useEffect(() => {
    getJob(jobId)
      .then(setJob)
      .catch((e) => setError(e instanceof Error ? e.message : 'No se pudo cargar la oferta'))
    // Si aún no está etiquetada, se etiqueta sola.
    getJobContext(jobId)
      .then((c) => { setContext(c); if (!c.insights) tag(false) })
      .catch((e) => setTagError(e instanceof Error ? e.message : 'No se pudo cargar el análisis'))
  }, [jobId, tag])

  // La tarjeta pulsada pinta el encabezado antes de que responda la API.
  const header = job ?? previews.get(jobId) ?? null

  if (error) {
    return (
      <EmptyState icon={TriangleAlert} title="No se pudo abrir la oferta">
        <p className="mb-3 break-words">{error}</p>
        <Button variant="outline" onClick={() => router.push('/')}><ArrowLeft /> Volver a ofertas</Button>
      </EmptyState>
    )
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-5 px-8 py-6">
        <Button variant="ghost" size="sm" onClick={() => router.back()} className="-ml-2 text-muted-foreground">
          <ArrowLeft /> Volver
        </Button>

        <header className="flex flex-wrap items-center gap-5">
          {header ? (
            <>
              <Morph name={`job-${jobId}-score`}>
                <ScoreBadge score={header.match_score} size="md" />
              </Morph>
              <div className="min-w-60 flex-1">
                <Morph name={`job-${jobId}-title`}>
                  <h1 className="w-fit max-w-full text-2xl font-medium tracking-tight text-balance">{header.title}</h1>
                </Morph>
                <p className="text-sm text-muted-foreground">{header.company}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {header.location && <span className="chip"><MapPin /> {header.location}</span>}
                  {header.remote_type && <span className="chip"><Globe /> {REMOTE_LABEL[header.remote_type] ?? header.remote_type}</span>}
                  {header.seniority && <span className="chip"><GraduationCap /> {header.seniority}</span>}
                  {job?.apply_email && <span className="chip"><Mail /> {job.apply_email}</span>}
                  <span className="chip font-mono">{header.source}</span>
                </div>
              </div>
              {job?.url && (
                <div className="flex gap-2">
                  <Button variant="outline" asChild>
                    <a href={job.url} target="_blank" rel="noopener noreferrer"><ExternalLink /> Ver aviso</a>
                  </Button>
                  <Button variant="outline" title="Abre el aviso en el navegador donde ya iniciaste sesión"
                    onClick={() => openInBrowser(jobId)
                      .then(() => toast.success('Abriendo en tu navegador de postulación…'))
                      .catch((e) => toast.error(e instanceof Error ? e.message : 'No se pudo abrir'))}>
                    <AppWindow /> Con mi sesión
                  </Button>
                </div>
              )}
            </>
          ) : (
            <Skeleton className="h-24 w-full" />
          )}
        </header>

        {(job?.location_note || job?.discard_reason) && (
          <p className="surface rise flex items-center gap-2 px-4 py-2.5 text-sm text-amber-400">
            <TriangleAlert className="size-4 shrink-0" /> {job.discard_reason ?? job.location_note}
          </p>
        )}

        {job && <OfferPanel job={job} />}

        {!job ? (
          <Skeleton className="h-72 w-full" />
        ) : (
          <Tabs defaultValue="resumen" className="gap-4">
            <TabsList className="max-w-full">
              <TabsTrigger value="resumen" className="px-2 sm:px-4">Resumen</TabsTrigger>
              <TabsTrigger value="encaje" className="px-2 sm:px-4">Encaje</TabsTrigger>
              <TabsTrigger value="cv" className="px-2 sm:px-4">Mi CV</TabsTrigger>
              <TabsTrigger value="chat" className="px-2 sm:px-4">Chat</TabsTrigger>
            </TabsList>

            <TabsContent value="resumen" className="space-y-4">
              {tagging && <Working title="Claude está leyendo el aviso" detail="Resumen, etiquetas, requisitos y alertas" />}
              {tagError && !tagging && (
                <div className="surface flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
                  <TriangleAlert className="size-4 shrink-0 text-amber-400" />
                  <span className="min-w-48 flex-1 break-words">{tagError}</span>
                  <Button variant="outline" size="sm" onClick={() => tag(false)}><RefreshCw /> Reintentar</Button>
                </div>
              )}
              {context ? <Overview context={context} /> : !tagError && <Skeleton className="h-40 w-full" />}
              {context?.insights && !tagging && (
                <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => tag(true)}>
                  <RefreshCw /> Volver a analizar
                </Button>
              )}
              <JobInsights job={job} />
            </TabsContent>

            <TabsContent value="encaje">
              {context ? <Fit job={job} context={context} /> : <Skeleton className="h-72 w-full" />}
            </TabsContent>

            <TabsContent value="cv">
              <CVEditor jobId={jobId}
                apply={job.apply_email ? 'email' : ['greenhouse', 'lever', 'ashby'].includes(job.source) ? 'apply' : null} />
            </TabsContent>

            <TabsContent value="chat">
              <Chat jobId={jobId} className="h-[65vh]" suggestions={[
                '¿Encajo en esta oferta? Sé honesto',
                '¿Qué preguntas me harían en la entrevista?',
                'Escribe un mensaje corto al reclutador',
              ]} />
            </TabsContent>
          </Tabs>
        )}
      </div>
    </div>
  )
}
