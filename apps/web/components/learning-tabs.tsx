'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Picker } from '@/components/picker'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import {
  getMemory, getRanking, readKnowledgeFile, saveMemory, saveRanking, updateMemory, writeKnowledgeFile,
} from '@/lib/api'

const fail = (e: unknown) => toast.error(e instanceof Error ? e.message : 'Falló')

export function RankingTab() {
  const [yaml, setYaml] = useState('')
  const [learned, setLearned] = useState<Record<string, unknown>>({})

  useEffect(() => {
    getRanking().then((r) => { setYaml(r.yaml); setLearned(r.learned_overrides) }).catch(fail)
  }, [])

  return (
    <div className="space-y-3 max-w-2xl">
      <p className="text-xs text-muted-foreground">
        Todos los pesos y umbrales. Se aplican en la próxima búsqueda.
      </p>
      {Object.keys(learned).length > 0 && (
        <p className="text-xs text-amber-400">
          La memoria sobreescribe: <span className="font-mono">{JSON.stringify(learned)}</span>
        </p>
      )}
      <Textarea value={yaml} onChange={(e) => setYaml(e.target.value)} className="font-mono text-xs min-h-96" />
      <Button size="sm" onClick={() => saveRanking(yaml).then(() => toast.success('Guardado')).catch(fail)}>
        Guardar
      </Button>
    </div>
  )
}

export function MemoryTab() {
  const [content, setContent] = useState('')
  const [history, setHistory] = useState<{ id: string; content: string }[]>([])
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    getMemory().then((m) => { setContent(m.content); setHistory(m.history) }).catch(fail)
  }, [])
  useEffect(load, [load])

  const learn = async () => {
    setBusy(true)
    try {
      toast.success((await updateMemory()).summary)
      load()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-3 max-w-2xl">
      <p className="text-xs text-muted-foreground">
        Lo que el sistema aprendió de ti (knowledge/memoria.md). Puedes corregirlo o volver atrás.
      </p>
      <Textarea value={content} onChange={(e) => setContent(e.target.value)} className="font-mono text-xs min-h-72"
        placeholder="Aún vacío: marca ofertas con 'Me interesa' o 'No es para mí'." />
      <div className="flex gap-2">
        <Button size="sm" onClick={() => saveMemory(content).then(() => { toast.success('Guardado'); load() }).catch(fail)}>
          Guardar
        </Button>
        <Button size="sm" variant="outline" onClick={learn} disabled={busy}>
          {busy ? 'Aprendiendo...' : 'Aprender del feedback ahora'}
        </Button>
      </div>
      {history.map((version) => (
        <details key={version.id} className="surface px-3 py-2">
          <summary className="text-xs font-mono cursor-pointer">{version.id}</summary>
          <pre className="text-xs whitespace-pre-wrap mt-2">{version.content}</pre>
          <Button size="sm" variant="ghost" onClick={() => setContent(version.content)}>
            Cargar esta versión (luego Guardar)
          </Button>
        </details>
      ))}
    </div>
  )
}

const TEMPLATE = `---
company: Empresa
role: Rol
start_date: 2025-01
end_date: 2025-06
location: Lima
---

## Logros

- Un logro real y medible
`

export function KnowledgeEditor({ files, onSaved }: { files: string[]; onSaved: () => void }) {
  const [path, setPath] = useState('')
  const [content, setContent] = useState('')

  const open = (file: string) => {
    setPath(file)
    if (file) readKnowledgeFile(file).then((r) => setContent(r.content)).catch(fail)
  }

  return (
    <div className="space-y-2 max-w-2xl surface p-3">
      <div className="flex gap-2">
        <Picker label="Abrir archivo" size="sm" value={files.includes(path) ? path : ''} onChange={open}
          options={[['', 'Abrir…'], ...['profile.md', ...files.filter((f) => f !== 'profile.md')].map((f) => [f, f] as [string, string])]} />
        <Input value={path} onChange={(e) => setPath(e.target.value)} placeholder="experience/mi-practica.md"
          className="h-8 text-xs font-mono" />
        <Button size="sm" variant="ghost" onClick={() => setContent(TEMPLATE)}>Plantilla</Button>
      </div>
      <Textarea value={content} onChange={(e) => setContent(e.target.value)} className="font-mono text-xs min-h-48" />
      <Button size="sm" disabled={!path || !content}
        onClick={() => writeKnowledgeFile(path, content).then(() => { toast.success('Guardado'); onSaved() }).catch(fail)}>
        Guardar archivo
      </Button>
    </div>
  )
}
