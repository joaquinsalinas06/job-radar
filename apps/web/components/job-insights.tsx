'use client'

import { useState } from 'react'
import { toast } from 'sonner'
import { ThumbsDown, ThumbsUp, Copy } from 'lucide-react'
import { Picker } from '@/components/picker'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { generateSuperPrompt, sendFeedback, updateJobStatus } from '@/lib/api'
import type { Job } from '@/lib/types'

const STATUSES: [string, string][] = [['new', 'Nueva'], ['reviewing', 'Revisando'], ['applied', 'Postulé'], ['rejected', 'Rechazada'], ['offer', 'Oferta recibida']]

export function JobInsights({ job }: { job: Job }) {
  const [comment, setComment] = useState('')
  const [status, setStatus] = useState(job.status)

  const run = async (action: () => Promise<unknown>, ok: string) => {
    try {
      await action()
      toast.success(ok)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Falló')
    }
  }

  const react = (signal: string) =>
    run(async () => {
      await sendFeedback(job.id, signal, comment)
      setComment('')
    }, 'Anotado: se aprende en la próxima búsqueda')

  return (
    <div className="space-y-4">
      {job.review && (
        <div className="surface p-4">
          <p className="eyebrow mb-1.5">Opinión de Claude</p>
          <p className="text-sm">{job.review}</p>
        </div>
      )}

      <div className="surface p-4 space-y-2">
        <Textarea
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="¿Por qué sí o por qué no? (opcional)"
          className="text-xs"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => react('up')}>
            <ThumbsUp className="size-3.5" /> Me interesa
          </Button>
          <Button size="sm" variant="outline" onClick={() => react('down')}>
            <ThumbsDown className="size-3.5" /> No es para mí
          </Button>
          <Picker label="Estado" size="sm" value={status} options={STATUSES}
            onChange={(next) => { setStatus(next); run(() => updateJobStatus(job.id, next), 'Estado actualizado') }} />
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              run(async () => {
                const { prompt } = await generateSuperPrompt(job.id)
                await navigator.clipboard.writeText(prompt)
              }, 'Super prompt copiado')
            }
          >
            <Copy className="size-3.5" /> Super prompt
          </Button>
        </div>
      </div>

      {job.description && (
        <details className="surface p-4">
          <summary className="text-xs text-muted-foreground cursor-pointer">Descripción</summary>
          <p className="text-sm mt-2 whitespace-pre-wrap">{job.description}</p>
        </details>
      )}
    </div>
  )
}
