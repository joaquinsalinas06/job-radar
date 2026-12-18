'use client'

import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, CircleAlert, FlaskConical, HeartPulse, Loader2, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { getQuality, runSelftestCase } from '@/lib/api'
import type { QualityReport } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/page-header'
import { ScoreBadge } from '@/components/score-badge'
import { Working } from '@/components/working'
import { cn } from '@/lib/utils'

const CASES: [string, string][] = [
  ['claude', 'Claude (suscripción)'], ['kev', 'Kev distingue tu carrera'], ['embed', 'Embeddings'], ['cv', 'CV a PDF'],
]

function Bars({ title, rows }: { title: string; rows: { label: string; value: number; strong?: boolean }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <section className="surface rise space-y-2 p-4">
      <h2 className="eyebrow">{title}</h2>
      {rows.length === 0 && <p className="text-sm text-muted-foreground">Sin datos: haz una búsqueda.</p>}
      {rows.map((row, i) => (
        <div key={row.label} className="grid grid-cols-[7rem_1fr_3rem] items-center gap-2 text-xs">
          <span className="truncate font-mono">{row.label}</span>
          <span className="h-2 overflow-hidden rounded-full bg-border">
            <span className="grow-x block h-full rounded-full"
              style={{
                width: `${(row.value / max) * 100}%`,
                background: row.strong === false ? 'repeating-linear-gradient(135deg, var(--sage) 0 2px, transparent 2px 5px)' : 'var(--sage)',
                '--i': i,
              } as React.CSSProperties} />
          </span>
          <span className="text-right font-mono tabular-nums">{row.value}</span>
        </div>
      ))}
    </section>
  )
}

export default function StatusPage() {
  const [report, setReport] = useState<QualityReport | null>(null)
  const [testing, setTesting] = useState<string | null>(null)
  const [done, setDone] = useState(0)

  const load = useCallback(
    () => getQuality().then(setReport).catch((e) => toast.error(e instanceof Error ? e.message : 'La API no responde')),
    [],
  )
  useEffect(() => { load() }, [load])

  const test = async () => {
    setDone(0)
    for (const [key, name] of CASES) {
      setTesting(name)
      try {
        const selftest = await runSelftestCase(key)
        setReport((r) => (r ? { ...r, selftest } : r))
      } catch (e) {
        toast.error(e instanceof Error ? e.message : 'La autoprueba falló')
      }
      setDone((d) => d + 1)
    }
    setTesting(null)
    await load()
  }

  if (!report) return <div className="space-y-3 p-8">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28 w-full" />)}</div>

  const { overview, claude, selftest } = report
  const groups = [...new Set(report.checks.map((c) => c.group))]
  const resets = claude.rate_limit?.resets_at

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl space-y-5 px-8 py-6">
        <PageHeader icon={HeartPulse} title="Estado" description="Qué funciona, qué falta y qué dicen tus datos.">
          <Button onClick={test} disabled={testing !== null}>
            {testing ? <Loader2 className="animate-spin" /> : <FlaskConical />} Probar todo
          </Button>
        </PageHeader>

        <div className="grid gap-4 md:grid-cols-3">
          <section className="surface rise flex items-center gap-4 p-4">
            <ScoreBadge key={report.score} score={report.score / 100} size="md" />
            <div>
              <p className="text-sm font-medium">Nota del sistema</p>
              <p className="text-xs text-muted-foreground">
                {report.checks.filter((c) => c.ok).length} de {report.checks.length} comprobaciones en verde
              </p>
            </div>
          </section>
          <section className="surface rise flex items-center gap-4 p-4" style={{ '--i': 1 } as React.CSSProperties}>
            <ShieldCheck className={cn('size-10 shrink-0', claude.api_key_source === 'none' ? 'text-emerald-400' : 'text-muted-foreground')} />
            <div>
              <p className="text-sm font-medium">
                {claude.api_key_source === 'none' ? 'Solo suscripción' : 'Sin verificar todavía'}
              </p>
              <p className="text-xs text-muted-foreground">
                {claude.model ? `${claude.model} · sin créditos de API` : 'Corre «Probar todo»'}
                {resets ? ` · cuota se renueva ${new Date(resets * 1000).toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit' })}` : ''}
              </p>
              {claude.batch_account && (
                <p className="text-xs text-muted-foreground">
                  Análisis en lote: {claude.batch_account.model} en {claude.batch_account.config_dir}
                  {claude.batch_account.api_key_source === 'none' ? ' · suscripción' : ''}
                </p>
              )}
            </div>
          </section>
          <section className="surface rise p-4" style={{ '--i': 2 } as React.CSSProperties}>
            <p className="text-sm font-medium">{overview.relevant} para ti · {overview.discarded} descartadas</p>
            <p className="text-xs text-muted-foreground">
              {overview.total} en total · {overview.tagged} etiquetadas · {overview.cvs} CVs
              {overview.avg_ats != null && ` · ATS promedio ${Math.round(overview.avg_ats * 100)}`}
            </p>
          </section>
        </div>

        <section className="surface space-y-2 p-4">
          <h2 className="eyebrow">Autoprueba en vivo {selftest.total != null && `· ${selftest.passed}/${selftest.total}`}</h2>
          {testing && <Working key={testing} title={`Probando: ${testing}`} detail={`Paso ${done + 1} de ${CASES.length}`} />}
          {!testing && !selftest.cases && <p className="text-sm text-muted-foreground">Aún no se corrió. Pulsa «Probar todo».</p>}
          {selftest.cases?.map((c) => (
            <div key={c.key ?? c.name} className="rise flex items-center gap-2.5 text-sm">
              {c.ok ? <CheckCircle2 className="size-4 shrink-0 text-emerald-400" /> : <CircleAlert className="size-4 shrink-0 text-destructive" />}
              <span className="shrink-0">{c.name}</span>
              <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground" title={c.detail}>{c.detail}</span>
              <span className="font-mono text-xs text-muted-foreground">{c.seconds}s</span>
            </div>
          ))}
        </section>

        <div className="grid gap-4 md:grid-cols-2">
          {groups.map((group, g) => (
            <section key={group} className="surface rise space-y-2.5 p-4" style={{ '--i': g } as React.CSSProperties}>
              <h2 className="eyebrow">{group}</h2>
              {report.checks.filter((c) => c.group === group).map((c) => (
                <div key={c.name} className="flex gap-2.5 text-sm">
                  {c.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-400" /> : <CircleAlert className="mt-0.5 size-4 shrink-0 text-amber-400" />}
                  <div className="min-w-0">
                    <p>{c.name}</p>
                    <p className="text-xs break-words text-muted-foreground">{c.detail}</p>
                    {c.fix && <p className="text-xs break-words text-amber-400">{c.fix}</p>}
                  </div>
                </div>
              ))}
            </section>
          ))}
        </div>

        <h2 className="pt-2 text-sm font-medium">Panorama de tu búsqueda</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <Bars title="Reparto de puntajes" rows={overview.histogram.map((value, i) => ({ label: `${i * 10}–${i * 10 + 9}`, value })).filter((r) => r.value > 0)} />
          <Bars title="Lo más pedido (rayado: te falta)" rows={overview.skills.map((s) => ({ label: s.name, value: s.count, strong: s.have }))} />
          <Bars title="Ofertas por fuente" rows={overview.sources.map(([label, value]) => ({ label, value }))} />
          <Bars title="Modalidad" rows={overview.modes.map(([label, value]) => ({ label, value }))} />
        </div>
      </div>
    </div>
  )
}
