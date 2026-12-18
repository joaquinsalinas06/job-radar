'use client'

import { startTransition, useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { ArrowDown, ArrowUp, Download, FileText, Send, Sparkles } from 'lucide-react'
import { toast } from 'sonner'
import { customCV, getCVBullets, pdfUrl, runBatch, suggestCV } from '@/lib/api'
import type { CVBulletRow, GenerateCVResult } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { CVLatex } from '@/components/cv-latex'
import { Textarea } from '@/components/ui/textarea'
import { Skeleton } from '@/components/ui/skeleton'
import { Morph } from '@/components/morph'
import { ScoreBadge } from '@/components/score-badge'
import { Working } from '@/components/working'
import { cn } from '@/lib/utils'

const SECTION: Record<string, string> = { experience: 'Experiencia', projects: 'Proyecto' }
const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')

/** Tú decides qué entra, en qué orden y cómo se dice. Claude propone si se lo pides. */
export function CVEditor({ jobId, apply }: { jobId: number; apply: 'apply' | 'email' | null }) {
  const router = useRouter()
  const [rows, setRows] = useState<CVBulletRow[] | null>(null)
  const [instructions, setInstructions] = useState('')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState<'suggest' | 'render' | null>(null)
  const [result, setResult] = useState<GenerateCVResult | null>(null)
  const [mine, setMine] = useState<string[]>([])
  /** null: sin elegir todavía, el CV usa un recorte automático. */
  const [skills, setSkills] = useState<string[] | null>(null)

  useEffect(() => {
    getCVBullets(jobId).then((r) => { setRows(r.bullets); setMine(r.skills) }).catch((e) => { fail(e); setRows([]) })
  }, [jobId])

  if (!rows) return <Skeleton className="h-64 w-full" />

  const patch = (id: number, change: Partial<CVBulletRow>) =>
    setRows(rows.map((r) => (r.id === id ? { ...r, ...change } : r)))

  const move = (index: number, by: number) => {
    const next = [...rows]
    const [row] = next.splice(index, 1)
    next.splice(index + by, 0, row)
    startTransition(() => setRows(next))
  }

  const toggleSkill = (name: string) =>
    setSkills((current) => (current?.includes(name) ? current.filter((s) => s !== name) : [...(current ?? []), name]))

  const suggest = async () => {
    setBusy('suggest')
    try {
      const proposal = await suggestCV(jobId, instructions)
      const order = new Map(proposal.bullets.map((b, i) => [b.id, { i, text: b.text }]))
      const next = [...rows]
        .map((r) => ({ ...r, selected: order.has(r.id), text: order.get(r.id)?.text ?? r.text }))
        .sort((a, b) => (order.get(a.id)?.i ?? 999) - (order.get(b.id)?.i ?? 999))
      startTransition(() => {
        setRows(next)
        setSkills(proposal.skills)
        setNotes(proposal.notes)
      })
      setBusy('render')
      setResult(await customCV(jobId, next.filter((r) => r.selected).map(({ id, text }) => ({ id, text })), proposal.skills))
      toast.success('Tu CV para esta oferta está listo. Cambia lo que quieras.')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  const render = async () => {
    setBusy('render')
    try {
      setResult(await customCV(jobId, rows.filter((r) => r.selected).map(({ id, text }) => ({ id, text })), skills))
      toast.success('PDF listo')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  const chosen = rows.filter((r) => r.selected).length

  return (
    <div className="grid gap-5 xl:grid-cols-2">
      <div className="space-y-3">
        <div className="surface space-y-2 p-4">
          <label htmlFor="cv-instructions" className="eyebrow flex items-center gap-1.5">
            <Sparkles className="size-3.5 text-sage" /> Claude arma tu CV para esta oferta
          </label>
          <Textarea id="cv-instructions" value={instructions} onChange={(e) => setInstructions(e.target.value)}
            placeholder="Opcional. Ej: enfócalo en IA, destaca WhatsApp y mapas, quita Overcooked" />
          <Button onClick={suggest} disabled={busy !== null || rows.length === 0}>
            <Sparkles /> {result ? 'Rehacer con estas indicaciones' : 'Armar mi CV'}
          </Button>
          {busy === 'suggest' && <Working title="Claude está armando la propuesta" detail="Decide qué logros, proyectos y habilidades convienen, sin inventar nada" />}
          {notes && <p className="rise text-xs whitespace-pre-wrap text-muted-foreground">{notes}</p>}
        </div>

        {skills && (
          <div className="surface rise space-y-2 p-4">
            <p className="eyebrow">Habilidades que salen · toca para quitar</p>
            <div className="flex flex-wrap gap-1.5">
              {skills.map((s) => <button key={s} type="button" className="chip border-sage/50 text-foreground" onClick={() => toggleSkill(s)}>{s} ✕</button>)}
            </div>
            <details>
              <summary className="cursor-pointer text-xs text-muted-foreground">Agregar de las que dejó fuera</summary>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {mine.filter((s) => !skills.includes(s)).map((s) => <button key={s} type="button" className="chip" onClick={() => toggleSkill(s)}>+ {s}</button>)}
              </div>
            </details>
          </div>
        )}

        {rows.length === 0 && (
          <p className="text-sm text-muted-foreground">No hay logros todavía. Agrégalos en Ajustes → Logros.</p>
        )}

        {rows.map((row, index) => (
          <Morph key={row.id}>
            <div className={cn('surface flex gap-3 p-3 transition-opacity', !row.selected && 'opacity-55')}>
              <input type="checkbox" className="mt-1 size-4" checked={row.selected} aria-label="Incluir en el CV"
                onChange={(e) => patch(row.id, { selected: e.target.checked })} />
              <div className="min-w-0 flex-1 space-y-1">
                <p className="text-xs text-muted-foreground">{SECTION[row.section] ?? row.section} · {row.at}</p>
                <textarea value={row.text} aria-label="Texto del logro" rows={2}
                  onChange={(e) => patch(row.id, { text: e.target.value, selected: true })}
                  className="w-full resize-none bg-transparent text-sm [field-sizing:content] focus-visible:outline-1" />
              </div>
              <div className="flex flex-col">
                <Button variant="ghost" size="icon-sm" aria-label="Subir" disabled={index === 0} onClick={() => move(index, -1)}><ArrowUp /></Button>
                <Button variant="ghost" size="icon-sm" aria-label="Bajar" disabled={index === rows.length - 1} onClick={() => move(index, 1)}><ArrowDown /></Button>
              </div>
            </div>
          </Morph>
        ))}
      </div>

      <div className="space-y-3 xl:sticky xl:top-2 xl:self-start">
        <Button size="lg" className="w-full" onClick={render} disabled={busy !== null || chosen === 0}>
          <FileText /> Crear PDF con {chosen} {chosen === 1 ? 'logro' : 'logros'}
        </Button>
        {busy === 'render' && <Working title="Compilando tu CV" detail="LaTeX → PDF → lectura como un ATS" />}
        {result && (
          <div className="rise space-y-3">
            <div className="surface flex items-center gap-3 p-3">
              <ScoreBadge score={result.ats_score} />
              <div className="min-w-0 flex-1 text-xs text-muted-foreground">
                <p>Nota ATS · cubre {result.keyword_coverage == null ? 'sin datos' : `${Math.round(result.keyword_coverage * 100)}%`} de lo que pide</p>
                {result.missing_keywords.length > 0 && <p className="truncate">Faltan: {result.missing_keywords.join(', ')}</p>}
                {result.formatting_issues.map((issue) => <p key={issue} className="text-amber-400">{issue}</p>)}
              </div>
              <Button variant="outline" size="sm" asChild>
                <a href={pdfUrl(result.id)} target="_blank" rel="noopener noreferrer"><Download /> PDF</a>
              </Button>
            </div>
            {apply ? (
              <Button size="lg" className="w-full" onClick={() =>
                runBatch([jobId], apply, 'review').then(() => router.push('/apply')).catch(fail)}>
                <Send /> {apply === 'email' ? 'Preparar correo con este CV' : 'Postular con este CV'}
              </Button>
            ) : (
              <p className="text-xs text-muted-foreground">
                Esta fuente no se llena sola: descarga el PDF y usa <Link href={`/jobs/${jobId}`} className="underline">«Con mi sesión»</Link> arriba.
              </p>
            )}
            {apply === 'apply' && (
              <p className="text-xs text-muted-foreground">Primero llena el formulario y te muestra la captura; se envía cuando lo apruebas.</p>
            )}
            <iframe key={result.id} title="Vista previa del CV" src={`${pdfUrl(result.id)}#toolbar=0&view=FitH`}
              className="surface h-[70vh] w-full bg-white" />
          </div>
        )}
        <CVLatex jobId={jobId} cvId={result?.id ?? null} onCompiled={setResult} />
      </div>
    </div>
  )
}
