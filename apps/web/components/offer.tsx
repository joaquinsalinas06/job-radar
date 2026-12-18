'use client'

import { useEffect, useRef, useState } from 'react'
import { Banknote, Check, Gift, Minus, Pause, Sparkles, ThumbsDown, ThumbsUp, TriangleAlert } from 'lucide-react'
import { toast } from 'sonner'
import { analyzeOffers, getOfferStatus, stopOffers } from '@/lib/api'
import type { Job, OfferStatus, Salary } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const SYMBOL: Record<string, string> = { PEN: 'S/', USD: 'US$', EUR: '€' }
const PERIOD: Record<string, string> = { month: 'al mes', year: 'al año', hour: 'por hora' }
const RATING = {
  buena: { label: 'Buena oferta', icon: ThumbsUp, style: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' },
  regular: { label: 'Regular', icon: Minus, style: 'border-amber-500/40 bg-amber-500/10 text-amber-300' },
  mala: { label: 'Mala oferta', icon: ThumbsDown, style: 'border-zinc-500/40 bg-zinc-500/10 text-zinc-400' },
}

/** "S/ 2,800 – 3,800 al mes", o null si el aviso no lo dice. */
export function salaryText(job: Salary): string | null {
  if (!job.salary_min) return null
  const money = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 0 })
  const range = job.salary_max ? `${money(job.salary_min)} – ${money(job.salary_max)}` : money(job.salary_min)
  return `${SYMBOL[job.salary_currency ?? ''] ?? job.salary_currency ?? ''} ${range} ${PERIOD[job.salary_period ?? ''] ?? ''}`.trim()
}

export function RatingChip({ rating }: { rating: Job['rating'] }) {
  if (!rating) return null
  const { label, icon: Icon, style } = RATING[rating]
  return <span className={cn('chip font-medium', style)}><Icon /> {label}</span>
}

/** Lo primero que quieres saber: cuánto pagan, qué dan y si vale la pena. */
export function OfferPanel({ job }: { job: Job }) {
  const salary = salaryText(job)
  const offer = job.offer
  const inSoles = salary && job.salary_monthly && (job.salary_currency !== 'PEN' || job.salary_period !== 'month')
  return (
    <section className="surface rise space-y-4 p-5">
      <div className="flex flex-wrap items-start gap-x-8 gap-y-3">
        <div className="min-w-48">
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><Banknote className="size-3.5" /> Sueldo</p>
          <p className={cn('text-xl font-medium tracking-tight', !salary && 'text-muted-foreground')}>{salary ?? 'No lo dice'}</p>
          {inSoles && <p className="text-xs text-muted-foreground">≈ S/ {Math.round(job.salary_monthly!).toLocaleString('en-US')} al mes</p>}
        </div>
        <div className="min-w-60 flex-1">
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><Gift className="size-3.5" /> Beneficios</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {job.benefits.map((b) => <span key={b} className="chip border-sage/50 text-foreground"><Check className="text-emerald-400" /> {b}</span>)}
            {job.benefits.length === 0 && <span className="text-sm text-muted-foreground">{offer ? 'El aviso no menciona ninguno' : 'Aún sin analizar'}</span>}
          </div>
          {(offer?.contract || offer?.schedule) && (
            <p className="mt-2 text-xs text-muted-foreground">{[offer.contract, offer.schedule].filter(Boolean).join(' · ')}</p>
          )}
        </div>
        <RatingChip rating={job.rating} />
      </div>
      {offer && (offer.reasons.length > 0 || offer.alerts.length > 0) && (
        <div className="grid gap-4 border-t border-border pt-3 text-sm sm:grid-cols-3">
          {([['Por qué', offer.reasons], ['A favor', offer.pros], ['En contra', offer.cons]] as const).map(([title, items]) => items.length > 0 && (
            <div key={title}>
              <p className="mb-1 text-xs text-muted-foreground">{title}</p>
              <ul className="space-y-1">{items.map((item) => <li key={item}>{item}</li>)}</ul>
            </div>
          ))}
          {offer.alerts.map((alert) => (
            <p key={alert} className="flex items-start gap-2 text-amber-400 sm:col-span-3">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" /> {alert}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}

/** Progreso real del análisis en segundo plano. `onAdvance` refresca la lista. */
export function AnalysisBar({ onAdvance }: { onAdvance: () => void }) {
  const [status, setStatus] = useState<OfferStatus | null>(null)
  const done = useRef(0)
  const advance = useRef(onAdvance)
  useEffect(() => { advance.current = onAdvance })

  useEffect(() => {
    let alive = true
    const read = () => getOfferStatus().then((s) => {
      if (!alive) return
      setStatus(s)
      if (s.done > done.current) advance.current()
      done.current = s.done
    }).catch(() => { /* la barra lateral ya avisa si la API está caída */ })
    read()
    const timer = setInterval(read, 5000)
    return () => { alive = false; clearInterval(timer) }
  }, [])

  if (!status) return null
  const running = status.status === 'running'
  if (!running && status.pending === 0) return null
  const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')
  return (
    <div className="surface rise mb-4 flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
      <Sparkles className={cn('size-4 shrink-0 text-sage', running && 'motion-safe:animate-pulse')} />
      <div className="min-w-48 flex-1">
        <p>{running ? `Claude revisa sueldos y beneficios: ${status.done} de ${status.total}` : `${status.pending} ofertas sin analizar`}</p>
        {status.error && <p className="text-xs text-amber-400">{status.error}</p>}
        {running && (
          <span className="mt-1.5 block h-1 overflow-hidden rounded-full bg-border">
            <span className="block h-full bg-sage transition-[width] duration-500" style={{ width: `${status.total ? (status.done / status.total) * 100 : 0}%` }} />
          </span>
        )}
      </div>
      {running
        ? <Button variant="ghost" size="sm" onClick={() => stopOffers().catch(fail)}><Pause /> Pausar</Button>
        : <Button variant="outline" size="sm" onClick={() => analyzeOffers().then(() => setStatus({ ...status, status: 'running', done: 0, total: status.pending })).catch(fail)}><Sparkles /> Analizar</Button>}
    </div>
  )
}
