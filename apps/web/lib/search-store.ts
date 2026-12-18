'use client'

// La búsqueda vive fuera de las páginas: navegar no la corta.
import { useSyncExternalStore } from 'react'
import { API_URL } from './api'
import type { JobListItem, JobListResponse } from './types'

export interface ActivityEntry {
  id: number
  event: string
  message: string
  time: string
}

export interface SourceState {
  name: string
  status: 'running' | 'done' | 'error'
  found: number
}

export interface SearchState {
  running: boolean
  sources: SourceState[]
  /** Cambia en cada búsqueda: reinicia la animación. */
  runId: number
  step: string | null
  progress: { done: number; total: number } | null
  entries: ActivityEntry[]
  /** Sube cada vez que hay ofertas nuevas o puntajes nuevos que mostrar. */
  version: number
  /** Algo que solo tú puedes hacer (captcha, iniciar sesión). */
  attention: string | null
}

const STEP_LABELS: Record<string, string> = {
  classify: 'Kev filtrando relevancia',
  embed: 'Generando embeddings',
  score: 'Puntuando',
  review: 'Claude revisando el top',
  tag: 'Claude etiquetando el top',
}

function describe(data: Record<string, unknown>): string {
  switch (data.event) {
    case 'start': return 'Búsqueda iniciada'
    case 'ingester_start': return `Consultando ${data.source}…`
    case 'ingester_done': return `${data.source}: ${data.new ?? 0} nuevas, ${data.skipped ?? 0} repetidas`
    case 'ingester_error': return `${data.source} falló: ${data.error}`
    case 'error': return data.error === 'already_running' ? 'Ya hay una búsqueda en curso' : `La búsqueda falló: ${data.error}`
    case 'complete': return 'Búsqueda completa'
    case 'step_start': return STEP_LABELS[String(data.step)] ?? String(data.step)
    case 'progress': return `${STEP_LABELS[String(data.step)] ?? data.step} ${data.done}/${data.total}`
    case 'warning': return String(data.message)
    case 'attention': return data.message ? String(data.message) : 'Listo, sigo buscando'
    case 'memory': return `Memoria actualizada: ${data.message}`
    case 'scored': return `${data.total} ofertas puntuadas`
    case 'reviewed': return `Claude revisó ${data.total} ofertas`
    case 'tagged': return `Claude etiquetó ${data.total} ofertas`
    default: return JSON.stringify(data)
  }
}

const IDLE: SearchState = { running: false, sources: [], runId: 0, step: null, progress: null, entries: [], version: 0, attention: null }
let state = IDLE
const listeners = new Set<() => void>()

function set(patch: Partial<SearchState>) {
  state = { ...state, ...patch }
  listeners.forEach((notify) => notify())
}

function log(event: string, message: string) {
  const entry = { id: Date.now() + Math.random(), event, message, time: new Date().toLocaleTimeString('es-PE') }
  const previous = event === 'progress' && state.entries[0]?.event === 'progress' ? state.entries.slice(1) : state.entries
  set({ entries: [entry, ...previous].slice(0, 40) })
}

export function startSearch(terms?: string[]) {
  if (state.running) return
  set({ running: true, step: 'sources', progress: null, entries: [], sources: [], runId: state.runId + 1 })
  const query = terms?.length ? `?terms=${encodeURIComponent(terms.join(','))}` : ''
  const source = new EventSource(`${API_URL}/api/pipeline/run-stream${query}`)

  const finish = (step: string | null) => {
    source.close()
    set({ running: false, step, attention: null, version: state.version + 1 })
  }

  source.onmessage = (message) => {
    const data = JSON.parse(message.data) as Record<string, unknown>
    const event = String(data.event ?? '')
    log(event, describe(data))
    if (event === 'attention') set({ attention: data.message ? String(data.message) : null })
    if (event === 'ingester_start') {
      set({ sources: [...state.sources, { name: String(data.source), status: 'running', found: 0 }] })
    }
    if (event === 'ingester_done' || event === 'ingester_error') {
      const status = event === 'ingester_done' ? 'done' : 'error'
      set({ sources: state.sources.map((s) => (s.name === data.source ? { ...s, status, found: Number(data.new ?? 0) } : s)) })
    }
    if (event === 'step_start') set({ step: String(data.step), progress: null })
    if (event === 'progress') set({ progress: { done: Number(data.done), total: Number(data.total) } })
    if (event === 'ingester_done' || event === 'scored') set({ version: state.version + 1 })
    if (event === 'complete') finish('done')
    if (event === 'error') finish(null)
  }
  source.onerror = () => {
    log('error', 'Se perdió la conexión con la API')
    finish(null)
  }
}

export function useSearchRun(): SearchState {
  return useSyncExternalStore(
    (notify) => {
      listeners.add(notify)
      return () => void listeners.delete(notify)
    },
    () => state,
    () => IDLE,
  )
}

/** Última vista de la lista: volver atrás es instantáneo y el morph encuentra su pareja. */
export const listCache: {
  data: JobListResponse | null
  filters: { search: string; area: string; remote: string; seniority: string; minScore: string; sort: 'date' | 'score' | 'salary'; benefit: string; rating: string; minSalary: number; discarded: boolean; pages: number }
  scroll: number
} = {
  data: null,
  filters: { search: '', area: '', remote: '', seniority: '', minScore: '', sort: 'score', benefit: '', rating: '', minSalary: 0, discarded: false, pages: 1 },
  scroll: 0,
}

/** Datos de la tarjeta pulsada, para pintar el encabezado del detalle sin esperar a la API. */
export const previews = new Map<number, JobListItem>()
