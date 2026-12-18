'use client'

import { useEffect, useState } from 'react'
import { Check, FileCode2, Tags } from 'lucide-react'
import { toast } from 'sonner'
import { compileLatex, cvKeywords, cvLatex } from '@/lib/api'
import type { CVKeyword, GenerateCVResult } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Working } from '@/components/working'
import { cn } from '@/lib/utils'

const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')

/** ¿Está escrito en el LaTeX? Sin confundir "Java" con "JavaScript". */
export function mentions(latex: string, term: string): boolean {
  const plain = latex.replace(/\\([#&%_$])/g, '$1').toLowerCase()
  const escaped = term.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(?<![\\p{L}\\p{N}+#])${escaped}(?![\\p{L}\\p{N}+#])`, 'u').test(plain)
}

/** Las palabras clave del aviso y tu CV entero para editarlo como quieras. */
export function CVLatex({ jobId, cvId, onCompiled }: { jobId: number; cvId: number | null; onCompiled: (r: GenerateCVResult) => void }) {
  const [keywords, setKeywords] = useState<CVKeyword[] | null>(null)
  const [latex, setLatex] = useState('')
  const [busy, setBusy] = useState<'keywords' | 'compile' | null>(null)
  const [edited, setEdited] = useState(false)

  useEffect(() => {
    if (cvId && !edited) cvLatex(cvId).then((r) => setLatex(r.latex_source)).catch(fail)
  }, [cvId, edited])

  const read = () => {
    setBusy('keywords')
    cvKeywords(jobId).then((r) => setKeywords(r.keywords)).catch(fail).finally(() => setBusy(null))
  }
  const compile = () => {
    setBusy('compile')
    compileLatex(jobId, latex)
      .then((r) => { onCompiled(r); toast.success('PDF listo con tus cambios') })
      .catch(fail)
      .finally(() => setBusy(null))
  }

  return (
    <div className="surface space-y-3 p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="eyebrow flex items-center gap-1.5"><Tags className="size-3.5 text-sage" /> Palabras clave del aviso</p>
        <Button variant="outline" size="sm" onClick={read} disabled={busy !== null}>{keywords ? 'Volver a leer' : 'Pedir a Claude'}</Button>
      </div>
      {busy === 'keywords' && <Working title="Claude está leyendo el aviso" detail="Saca las palabras que buscaría un filtro ATS" />}
      {keywords && (
        <>
          <div className="flex flex-wrap gap-1.5">
            {keywords.map((k) => {
              const written = latex !== '' && mentions(latex, k.term)
              return (
                <span key={k.term} title={k.required ? 'Lo exigen' : 'Es un plus'}
                  className={cn('chip', written ? 'border-emerald-500/50 text-emerald-400' : k.known ? 'border-amber-500/50 text-amber-400' : '')}>
                  {written && <Check className="size-3" />}{k.term}{k.required && ' *'}
                </span>
              )
            })}
          </div>
          <p className="text-xs text-muted-foreground">
            Verde: ya está en el CV. Ámbar: lo tienes en tus datos pero no en este CV. Gris: no está en tus datos. * lo exigen.
          </p>
        </>
      )}
      <p className="eyebrow flex items-center gap-1.5 pt-1"><FileCode2 className="size-3.5 text-sage" /> Todo el LaTeX</p>
      {latex === '' ? (
        <p className="text-xs text-muted-foreground">Primero crea el PDF con tus logros; aquí aparece su código para editarlo.</p>
      ) : (
        <>
          <textarea value={latex} spellCheck={false} aria-label="Código LaTeX del CV" onChange={(e) => { setLatex(e.target.value); setEdited(true) }}
            className="field h-96 w-full resize-y py-2 font-mono text-xs" />
          <Button onClick={compile} disabled={busy !== null}>Compilar mis cambios</Button>
          {busy === 'compile' && <Working title="Compilando tu LaTeX" detail="Este será el CV que se use al postular" />}
        </>
      )}
    </div>
  )
}
