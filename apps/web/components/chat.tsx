'use client'

import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { ArrowUp, Globe, MessageSquarePlus, MessagesSquare, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { deleteThread, getThread, listThreads, streamChat } from '@/lib/api'
import type { ChatMessage, ChatThread } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { parseSearch, SearchRequest } from '@/components/search-request'
import { EmptyState } from '@/components/page-header'
import { cn } from '@/lib/utils'

/** Claude escribe **negritas** y `código`; lo demás ya se lee bien como texto. */
function rich(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}>{part.slice(2, -2)}</strong>
    if (part.startsWith('`') && part.endsWith('`')) return <code key={i} className="font-mono text-xs">{part.slice(1, -1)}</code>
    return part.replace(/^#{1,4} /gm, '')
  })
}

/** Un bloque ```busqueda se vuelve un botón; mientras llega a medias, no se muestra. */
function reply(text: string): React.ReactNode {
  return text.split(/```busqueda\s*([\s\S]*?)```/).map((part, i) => {
    if (i % 2 === 0) return <Fragment key={i}>{rich(part.split('```busqueda')[0])}</Fragment>
    const request = parseSearch(part)
    return request ? <SearchRequest key={i} request={request} /> : <Fragment key={i}>{part}</Fragment>
  })
}

const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')

/** Chat con tu Claude (suscripción). El historial queda guardado en tu base. */
export function Chat({ jobId, suggestions, className }: { jobId?: number; suggestions: string[]; className?: string }) {
  const [threads, setThreads] = useState<ChatThread[]>([])
  const [threadId, setThreadId] = useState<number | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [web, setWeb] = useState(false)
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)

  const refresh = useCallback(() => { listThreads(jobId).then(setThreads).catch(fail) }, [jobId])
  useEffect(refresh, [refresh])
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [messages])

  const open = (id: number | null) => {
    setThreadId(id)
    if (id == null) setMessages([])
    else getThread(id).then(setMessages).catch(fail)
  }

  const ask = async (text: string) => {
    const message = text.trim()
    if (!message || busy) return
    setBusy(true)
    setDraft('')
    setMessages((m) => [...m, { role: 'user', content: message }, { role: 'assistant', content: '' }])
    const append = (piece: string) =>
      setMessages((m) => [...m.slice(0, -1), { role: 'assistant', content: m[m.length - 1].content + piece }])
    try {
      await streamChat({ message, thread_id: threadId, job_id: jobId, web }, (event) => {
        if (event.type === 'thread') setThreadId(event.id)
        if (event.type === 'text') append(event.text)
        if (event.type === 'error') append(`\nNo pude responder: ${event.error}`)
      })
    } catch (e) {
      fail(e)
      append('No pude conectar con la API.')
    } finally {
      setBusy(false)
      refresh()
    }
  }

  return (
    <div className={cn('flex min-h-0 gap-4', className)}>
      <aside className="w-52 shrink-0 space-y-1 overflow-y-auto max-md:hidden">
        <Button variant="outline" className="w-full justify-start" onClick={() => open(null)} disabled={busy}>
          <MessageSquarePlus /> Nueva conversación
        </Button>
        {threads.map((thread) => (
          <div key={thread.id} className={cn('rise group flex items-center rounded-lg', thread.id === threadId && 'bg-accent')}>
            <button type="button" onClick={() => open(thread.id)} disabled={busy}
              className="min-w-0 flex-1 truncate px-2.5 py-2 text-left text-xs text-muted-foreground hover:text-foreground">
              {thread.title}
            </button>
            <Button variant="ghost" size="icon-sm" aria-label="Borrar conversación" disabled={busy}
              className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
              onClick={() => deleteThread(thread.id).then(() => { if (thread.id === threadId) open(null); refresh() }).catch(fail)}>
              <Trash2 />
            </Button>
          </div>
        ))}
      </aside>

      <div className="surface flex min-w-0 flex-1 flex-col">
        <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
          {messages.length === 0 ? (
            <EmptyState icon={MessagesSquare} title="Pregúntale a tu Claude">
              <div className="mt-2 flex flex-wrap justify-center gap-2">
                {suggestions.map((s, i) => (
                  <button key={s} type="button" onClick={() => ask(s)} className="chip rise py-1 hover:border-sage hover:text-foreground"
                    style={{ '--i': i } as React.CSSProperties}>
                    {s}
                  </button>
                ))}
              </div>
            </EmptyState>
          ) : (
            messages.map((m, i) => (
              <div key={i} className={cn('rise flex', m.role === 'user' && 'justify-end')}>
                <div className={cn('max-w-[85%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed whitespace-pre-wrap',
                  m.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-raised')}>
                  {m.content ? (m.role === 'assistant' ? reply(m.content) : rich(m.content)) : (
                    <span className="flex gap-1 py-1.5" aria-label="Escribiendo">
                      {[0, 1, 2].map((d) => (
                        <span key={d} className="size-1.5 animate-bounce rounded-full bg-sage" style={{ animationDelay: `${d * 120}ms` }} />
                      ))}
                    </span>
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={end} />
        </div>

        <form className="flex items-end gap-2 border-t border-border p-3" onSubmit={(e) => { e.preventDefault(); ask(draft) }}>
          <Button type="button" variant="ghost" size="icon" aria-pressed={web} onClick={() => setWeb(!web)}
            aria-label="Permitir buscar en internet" title={web ? 'Puede buscar en internet' : 'Sin internet'}
            className="aria-pressed:bg-accent aria-pressed:text-sage">
            <Globe />
          </Button>
          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={1} aria-label="Mensaje"
            placeholder={web ? 'Pregunta (puede buscar en internet)…' : 'Escribe tu pregunta…'}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(draft) } }}
            className="field h-auto max-h-32 min-h-9 flex-1 resize-none py-2 [field-sizing:content]" />
          <Button type="submit" size="icon" aria-label="Enviar" disabled={busy || !draft.trim()}><ArrowUp /></Button>
        </form>
      </div>
    </div>
  )
}
