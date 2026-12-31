'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Bot, Camera, Check, ExternalLink, FileText, Inbox, Loader2, Send, Sparkles, X } from 'lucide-react'
import { EmptyState, PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ScoreBadge } from '@/components/score-badge'
import {
  answerApproval, getBatchStatus, listApplications, listApprovals, markSent, pdfUrl, planBatch, runAgent, runBatch,
  screenshotUrl, sendApplications,
} from '@/lib/api'
import type { ApplicationRow, BatchPlan, BatchStatus, PreviewJob, Proposal } from '@/lib/types'
import { Working } from '@/components/working'

const ACTIONS = { tailor: 'Generar CVs', apply: 'Llenar postulaciones', email: 'Redactar correos' }
const STATUS_LABEL: Record<string, string> = {
  drafted: 'Lista para revisar', sent: 'Enviada', needs_review: 'Necesita tu revisión', failed: 'Falló',
}
const STATUS_STYLE: Record<ApplicationRow['status'], string> = {
  drafted: 'text-foreground',
  sent: 'text-emerald-400',
  needs_review: 'text-amber-400',
  failed: 'text-destructive',
}

const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')

export default function ApplyPage() {
  const [command, setCommand] = useState('')
  const [plan, setPlan] = useState<BatchPlan | null>(null)
  const [jobs, setJobs] = useState<PreviewJob[]>([])
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [approved, setApproved] = useState<Set<number>>(new Set())
  const [rows, setRows] = useState<ApplicationRow[]>([])
  const [pending, setPending] = useState<Proposal[]>([])
  const [thinking, setThinking] = useState(false)
  const [running, setRunning] = useState(false)
  const [batch, setBatch] = useState<BatchStatus | null>(null)

  const refresh = useCallback(() => {
    listApplications().then(setRows).catch(fail)
    listApprovals().then((all) => setPending(all.filter((p) => p.status === 'pending'))).catch(fail)
    getBatchStatus().then((s) => {
      setRunning(s.status === 'running')
      setBatch(s)
      if (s.status === 'error' && s.error) toast.error(s.error)
    }).catch(fail)
  }, [])

  useEffect(refresh, [refresh])
  useEffect(() => {
    if (!running) return
    const timer = setInterval(refresh, 1500)
    return () => clearInterval(timer)
  }, [running, refresh])

  const interpret = async () => {
    setThinking(true)
    try {
      const result = await planBatch(command)
      setPlan(result.plan)
      setJobs(result.jobs)
      setPicked(new Set(result.jobs.map((j) => j.id)))
    } catch (e) {
      fail(e)
    } finally {
      setThinking(false)
    }
  }

  const execute = () => {
    if (!plan) return
    runBatch([...picked], plan.action, plan.mode)
      .then(() => { setRunning(true); setPlan(null); setJobs([]) })
      .catch(fail)
  }

  const withClaude = () => {
    runAgent([...picked])
      .then(() => { setRunning(true); setPlan(null); setJobs([]) })
      .catch(fail)
  }

  const decide = (proposal: Proposal, decision: 'approve' | 'reject') =>
    answerApproval(proposal.id, decision)
      .then(() => { if (decision === 'approve') setRunning(true); refresh() })
      .catch(fail)

  const toggle = (set: Set<number>, id: number) => {
    const next = new Set(set)
    if (!next.delete(id)) next.add(id)
    return next
  }

  const sendsForReal = plan?.action === 'apply' && plan.mode === 'auto'

  return (
    <div className="h-full overflow-y-auto">
    <div className="mx-auto max-w-4xl space-y-6 px-8 py-6">
      <PageHeader icon={Send} title="Postular" description="Pide en tus palabras qué quieres hacer. Nada se ejecuta sin que veas la lista." />
      <div className="surface space-y-2 p-4">
        <Textarea value={command} onChange={(e) => setCommand(e.target.value)} className="text-sm"
          placeholder="Ej: ajusta mi CV para las 10 mejores remotas de backend, sin consultoras" />
        <Button size="sm" onClick={interpret} disabled={thinking || command.trim().length < 3}>
          {thinking ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
          {thinking ? 'Leyendo tu pedido…' : 'Interpretar'}
        </Button>
      </div>

      {thinking && <Working title="Claude está entendiendo tu pedido" detail={command} />}
      {running && (
        <Working title={batch?.step ? `${batch.step} (${(batch.done ?? 0) + 1} de ${batch.total})` : 'Preparando el lote'}
          detail={batch?.current ?? 'Arrancando…'} />
      )}

      {plan && (
        <div className="surface rise p-4 space-y-3">
          <p className="text-sm">{plan.explanation}</p>
          <p className="text-xs text-muted-foreground">
            {ACTIONS[plan.action]} · modo {plan.mode === 'auto' ? 'automático' : 'con revisión'}
          </p>
          {sendsForReal && (
            <p className="text-xs text-amber-400">
              Las que queden completas te llegan por mensaje con un código. Solo se envía la que apruebes respondiendo «código sí».
            </p>
          )}
          {jobs.length === 0 && plan.understood !== false && <p className="text-xs text-muted-foreground">Ninguna oferta cumple el filtro.</p>}
          {jobs.map((job) => (
            <label key={job.id} className="flex items-center gap-3 text-sm cursor-pointer">
              <input type="checkbox" checked={picked.has(job.id)} onChange={() => setPicked(toggle(picked, job.id))} />
              <span className="flex-1 truncate">{job.title} · {job.company}</span>
              <span className="text-xs text-muted-foreground">{job.source}</span>
              <ScoreBadge score={job.match_score} />
            </label>
          ))}
          {plan.action === 'apply' && (
            <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input type="checkbox" checked={plan.mode === 'auto'}
                onChange={(e) => setPlan({ ...plan, mode: e.target.checked ? 'auto' : 'review' })} />
              Pedirme el sí por mensaje
            </label>
          )}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={execute} disabled={picked.size === 0 || running}>
              {sendsForReal ? `Preparar y pedirme el sí (${picked.size})` : `Ejecutar (${picked.size})`}
            </Button>
            <Button size="sm" variant="outline" onClick={withClaude} disabled={picked.size === 0 || running}
              title="Claude llena cada formulario con tu mini yo y te pide el sí antes de enviar">
              <Bot className="size-3.5" /> Postular con Claude ({picked.size})
            </Button>
          </div>
        </div>
      )}

      {pending.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Esperan tu sí ({pending.length})</h3>
          {pending.map((p) => (
            <div key={p.id} className="surface rise space-y-2 p-3">
              <div className="flex items-center gap-3 text-sm">
                <span className="font-mono text-xs text-muted-foreground">{p.code}</span>
                <span className="flex-1 truncate">{p.summary?.title} · {p.summary?.company}</span>
                <Button size="sm" onClick={() => decide(p, 'approve')} disabled={running}><Check /> Aprobar y enviar</Button>
                <Button size="sm" variant="ghost" onClick={() => decide(p, 'reject')}><X /> Descartar</Button>
              </div>
              {p.summary?.cv && <p className="text-xs text-muted-foreground">CV: {p.summary.cv}</p>}
              <dl className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-3 gap-y-1 text-xs">
                {Object.entries(p.summary?.answers ?? {}).map(([q, a]) => (
                  <div key={q} className="contents"><dt className="truncate text-muted-foreground">{q}</dt><dd className="truncate">{a}</dd></div>
                ))}
              </dl>
              {Object.entries(p.summary?.open_answers ?? {}).map(([q, a]) => (
                <div key={q} className="space-y-1 text-xs">
                  <p className="text-muted-foreground">Me pidieron: {q}</p>
                  <p className="whitespace-pre-wrap">{a}</p>
                </div>
              ))}
              <p className="text-xs text-muted-foreground">
                También puedes responder «{p.code} sí» por tu canal, o «{p.code}» y el cambio para que Claude lo rehaga.
              </p>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium">
            Seguimiento {running && <Loader2 className="inline size-3.5 animate-spin" />}
          </h3>
          <Button size="sm" disabled={approved.size === 0 || running}
            onClick={() => sendApplications([...approved]).then(() => { setApproved(new Set()); setRunning(true) }).catch(fail)}>
            Enviar aprobadas ({approved.size})
          </Button>
        </div>
        {rows.map((row) => (
          <div key={row.id} className="surface rise px-3 py-2.5 space-y-1">
            <div className="flex items-center gap-3 text-sm">
              {row.status === 'drafted' && row.screenshot_path && (
                <input type="checkbox" aria-label="Aprobar" checked={approved.has(row.id)}
                  onChange={() => setApproved(toggle(approved, row.id))} />
              )}
              <a href={row.url} target="_blank" rel="noopener noreferrer" className="flex-1 truncate hover:underline">
                {row.title} · {row.company}
              </a>
              <span className={`text-xs ${STATUS_STYLE[row.status]}`}>{row.status === 'drafted' && !row.screenshot_path ? 'CV listo' : STATUS_LABEL[row.status] ?? row.status}</span>
              {row.cv_generation_id && (
                <a href={pdfUrl(row.cv_generation_id)} target="_blank" rel="noopener noreferrer" className="text-xs underline"><FileText className="inline size-3" /> CV</a>
              )}
              {row.screenshot_path && (
                <a href={screenshotUrl(row.id)} target="_blank" rel="noopener noreferrer" className="text-xs underline"><Camera className="inline size-3" /> Captura</a>
              )}
            </div>
            {row.error && <p className="text-xs text-amber-400">{row.error}</p>}
            {row.status !== 'sent' && !row.screenshot_path && (
              <div className="flex gap-2 pt-1">
                <Button size="sm" variant="outline" asChild>
                  <a href={row.url} target="_blank" rel="noopener noreferrer"><ExternalLink /> Abrir aviso</a>
                </Button>
                <Button size="sm" variant="ghost" onClick={() => markSent(row.id).then(refresh).catch(fail)}><Check /> Ya postulé</Button>
              </div>
            )}
            {row.answers?.draft && <p className="text-xs text-muted-foreground font-mono">{row.answers.draft}</p>}
            {row.answers?.notes && <p className="text-xs text-muted-foreground">{row.answers.notes}</p>}
          </div>
        ))}
        {rows.length === 0 && (
          <EmptyState icon={Inbox} title="Todavía no hay postulaciones">Cuando ejecutes un pedido, aquí verás cada una con su CV y su captura.</EmptyState>
        )}
      </div>
    </div>
    </div>
  )
}
