'use client'

import { useRouter } from 'next/navigation'
import { Radar } from 'lucide-react'
import { listCache, startSearch, useSearchRun } from '@/lib/search-store'
import { Button } from '@/components/ui/button'

interface Request { terminos: string[]; zona: string; nivel: string; sueldo_minimo: number; beneficio: string }

/** El bloque ```busqueda del chat, validado: es texto de un modelo, no una orden. */
export function parseSearch(json: string): Request | null {
  try {
    const raw = JSON.parse(json)
    const text = (v: unknown, allowed?: string[]) => typeof v === 'string' && (!allowed || allowed.includes(v)) ? v : ''
    const terminos = Array.isArray(raw.terminos)
      ? raw.terminos.filter((t: unknown) => typeof t === 'string' && t.trim()).map((t: string) => t.trim().slice(0, 60)).slice(0, 5)
      : []
    if (!terminos.length) return null
    return {
      terminos,
      zona: text(raw.zona, ['peru', 'remoto']),
      nivel: text(raw.nivel, ['intern', 'junior', 'mid', 'senior', 'lead']),
      sueldo_minimo: Number(raw.sueldo_minimo) > 0 ? Number(raw.sueldo_minimo) : 0,
      beneficio: text(raw.beneficio),
    }
  } catch {
    return null
  }
}

const ZONE: Record<string, string> = { peru: 'En Perú', remoto: 'Remotas' }

export function SearchRequest({ request }: { request: Request }) {
  const router = useRouter()
  const { running } = useSearchRun()
  const filters = [ZONE[request.zona], request.nivel, request.sueldo_minimo > 0 && `desde S/ ${request.sueldo_minimo}`, request.beneficio].filter(Boolean)
  const run = () => {
    listCache.data = null
    listCache.scroll = 0
    listCache.filters = {
      ...listCache.filters, search: '', pages: 1, discarded: false, rating: '', remote: '', minScore: '', sort: 'date',
      area: request.zona === 'peru' ? 'home' : request.zona === 'remoto' ? 'remote' : '',
      seniority: request.nivel, minSalary: request.sueldo_minimo, benefit: request.beneficio,
    }
    startSearch(request.terminos)
    router.push('/')
  }
  return (
    <div className="surface rise my-1 space-y-2 p-3 whitespace-normal">
      <div className="flex flex-wrap gap-1.5">
        {request.terminos.map((t) => <span key={t} className="chip border-sage/50 text-foreground">{t}</span>)}
        {filters.map((f) => <span key={String(f)} className="chip">{f}</span>)}
      </div>
      <Button size="sm" onClick={run} disabled={running}><Radar /> {running ? 'Hay una búsqueda en marcha' : 'Buscar'}</Button>
    </div>
  )
}
