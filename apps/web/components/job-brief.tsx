'use client'

import Link from 'next/link'
import {
  Banknote, BriefcaseBusiness, CalendarClock, Check, CircleHelp, FileSignature, Flag, Gift, Globe, GraduationCap,
  Languages, ListChecks, MessageCircleQuestion, Send, X, type LucideIcon,
} from 'lucide-react'
import type { Job, JobContext, Requirement } from '@/lib/types'
import { ScoreBadge } from '@/components/score-badge'
import { cn } from '@/lib/utils'

function Card({ icon: Icon, title, children, className, index = 0 }: {
  icon: LucideIcon
  title: string
  children: React.ReactNode
  className?: string
  index?: number
}) {
  return (
    <section className={cn('surface rise space-y-2.5 p-4', className)} style={{ '--i': index } as React.CSSProperties}>
      <h2 className="eyebrow flex items-center gap-1.5"><Icon className="size-3.5 text-sage" /> {title}</h2>
      {children}
    </section>
  )
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1.5 text-sm">
      {items.map((item) => (
        <li key={item} className="flex gap-2">
          <span className="mt-2 size-1 shrink-0 rounded-full bg-sage" /> {item}
        </li>
      ))}
    </ul>
  )
}

/** Lo que dice el aviso, ya ordenado. */
export function Overview({ context }: { context: JobContext }) {
  const brief = context.insights
  const age = context.age_days
  const facts: [LucideIcon, string, string | null | undefined][] = [
    [CalendarClock, context.posted ? 'Publicado' : 'Visto', age == null ? null : age === 0 ? 'hoy' : `hace ${age} d`],
    [Banknote, 'Sueldo', brief?.salary],
    [GraduationCap, 'Experiencia', brief?.experience],
    [Languages, 'Inglés', brief?.english],
    [FileSignature, 'Contrato', brief?.contract],
    [Globe, 'Modalidad', brief?.work_mode],
  ]

  return (
    <div className="space-y-4">
      {brief && (
        <>
          <p className="rise text-base leading-relaxed text-pretty">{brief.summary}</p>
          <div className="flex flex-wrap gap-1.5">
            {brief.tags.map((tag, i) => (
              <span key={tag} className="chip rise border-sage/40 text-foreground" style={{ '--i': i } as React.CSSProperties}>{tag}</span>
            ))}
          </div>
        </>
      )}

      <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {facts.filter(([, , value]) => brief || value).map(([Icon, label, value], i) => (
          <div key={label} className="surface rise px-3 py-2.5" style={{ '--i': i } as React.CSSProperties}>
            <dt className="flex items-center gap-1.5 text-xs text-muted-foreground"><Icon className="size-3.5" /> {label}</dt>
            <dd className={cn('mt-1 text-sm', !value && 'text-muted-foreground')}>{value || 'No lo dice'}</dd>
          </div>
        ))}
      </dl>

      {brief && (
        <div className="grid gap-4 md:grid-cols-2">
          {brief.red_flags.length > 0 && (
            <Card icon={Flag} title="Ojo con esto" className="border-amber-400/30 md:col-span-2">
              <Bullets items={brief.red_flags} />
            </Card>
          )}
          {brief.responsibilities.length > 0 && (
            <Card icon={BriefcaseBusiness} title="Lo que harías" index={1}><Bullets items={brief.responsibilities} /></Card>
          )}
          {brief.benefits && brief.benefits.length > 0 && (
            <Card icon={Gift} title="Beneficios" index={2}><Bullets items={brief.benefits} /></Card>
          )}
          {brief.interview_topics && brief.interview_topics.length > 0 && (
            <Card icon={MessageCircleQuestion} title="Para preparar la entrevista" index={3}>
              <Bullets items={brief.interview_topics} />
            </Card>
          )}
          {brief.how_to_apply && (
            <Card icon={Send} title="Cómo postular" index={4}><p className="text-sm">{brief.how_to_apply}</p></Card>
          )}
        </div>
      )}
    </div>
  )
}

function Checklist({ items }: { items: Requirement[] }) {
  return (
    <ul className="space-y-1.5 text-sm">
      {items.map(({ text, have }) => {
        const Icon = have === true ? Check : have === false ? X : CircleHelp
        return (
          <li key={text} className="flex gap-2">
            <Icon aria-label={have === true ? 'Lo tienes' : have === false ? 'Te falta' : 'Revísalo tú'}
              className={cn('mt-0.5 size-4 shrink-0', have === true ? 'text-emerald-400' : have === false ? 'text-destructive' : 'text-muted-foreground')} />
            {text}
          </li>
        )
      })}
    </ul>
  )
}

const PARTS: [string, string][] = [
  ['semantic', 'Similitud'], ['keyword', 'Palabras clave'], ['skill', 'Habilidades'],
  ['location', 'Ubicación'], ['seniority', 'Nivel'], ['preferences', 'Preferencias'],
]

/** Qué tan tuya es: contra tus datos y contra el resto de tu búsqueda. */
export function Fit({ job, context }: { job: Job; context: JobContext }) {
  const have = context.skills.filter((s) => s.have).length
  const better = context.better_than == null ? null : Math.round(context.better_than * 100)

  return (
    <div className="space-y-4">
      <div className="grid gap-2.5 sm:grid-cols-3">
        {[
          ['Mejor que', better == null ? '—' : `${better}%`, `de tus ${context.compared_with} ofertas`],
          ['Tecnologías que tienes', context.skills.length ? `${have}/${context.skills.length}` : '—', 'de las que nombra el aviso'],
          ['Relevancia según Kev', job.relevance_prob == null ? '—' : `${Math.round(job.relevance_prob * 100)}%`, job.category ?? 'sin categoría'],
        ].map(([label, value, hint], i) => (
          <div key={label} className="surface rise p-4" style={{ '--i': i } as React.CSSProperties}>
            <p className="eyebrow">{label}</p>
            <p className="mt-1 font-mono text-3xl tabular-nums">{value}</p>
            <p className="text-xs text-muted-foreground">{hint}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {job.score_breakdown && (
          <Card icon={ListChecks} title="Cómo se armó el puntaje">
            {PARTS.map(([key, label], i) => {
              const value = Math.round(Number(job.score_breakdown?.[key as 'semantic'] ?? 0) * 100)
              const weight = Math.round((job.score_breakdown?.weights?.[key] ?? 0) * 100)
              return (
                <div key={key} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span>{label} <span className="text-muted-foreground">· pesa {weight}%</span></span>
                    <span className="font-mono tabular-nums">{value}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-border">
                    <div className="grow-x h-full rounded-full bg-sage" style={{ width: `${value}%`, '--i': i } as React.CSSProperties} />
                  </div>
                  {job.score_breakdown?.why?.[key] && <p className="text-xs text-muted-foreground">{job.score_breakdown.why[key]}</p>}
                </div>
              )
            })}
          </Card>
        )}

        {context.skills.length > 0 && (
          <Card icon={Globe} title="Cuánto piden esto en el mercado" index={1}>
            <p className="text-xs text-muted-foreground">Barra llena: la tienes. Rayada: te falta.</p>
            {context.skills.slice(0, 10).map((skill, i) => (
              <div key={skill.name} className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-2 text-xs">
                <span className="truncate font-mono">{skill.name}</span>
                <span className="h-2 overflow-hidden rounded-full bg-border">
                  <span className={cn('grow-x block h-full rounded-full', skill.have ? 'bg-sage' : 'border border-sage/70')}
                    style={{
                      width: `${Math.max(3, skill.demand * 100)}%`,
                      backgroundImage: skill.have ? undefined : 'repeating-linear-gradient(135deg, var(--sage) 0 2px, transparent 2px 5px)',
                      '--i': i,
                    } as React.CSSProperties} />
                </span>
                <span className="text-right font-mono tabular-nums">{Math.round(skill.demand * 100)}%</span>
              </div>
            ))}
          </Card>
        )}

        {context.requirements.length > 0 && (
          <Card icon={Check} title="Requisitos" index={2}><Checklist items={context.requirements} /></Card>
        )}
        {context.nice.length > 0 && (
          <Card icon={Gift} title="Deseables" index={3}><Checklist items={context.nice} /></Card>
        )}
      </div>

      {context.similar.length > 0 && (
        <section className="space-y-2">
          <h2 className="eyebrow">Parecidas</h2>
          {context.similar.map((other) => (
            <Link key={other.id} href={`/jobs/${other.id}`} className="surface surface-hover flex items-center gap-3 px-3 py-2">
              <ScoreBadge score={other.match_score} />
              <span className="min-w-0 flex-1 truncate text-sm">{other.title}</span>
              <span className="truncate text-xs text-muted-foreground">{other.company}</span>
            </Link>
          ))}
        </section>
      )}
    </div>
  )
}
