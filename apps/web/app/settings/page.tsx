'use client'

import { KnowledgeEditor, MemoryTab, RankingTab } from '@/components/learning-tabs'
import { PageHeader } from '@/components/page-header'
import { Settings as SettingsIcon } from 'lucide-react'
import { useState, useEffect } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Switch } from '@/components/ui/switch'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from '@/components/ui/alert-dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { toast } from 'sonner'
import { Brain, BriefcaseBusiness, Gauge, Radar, Save, SlidersHorizontal, Trash2, TriangleAlert, User } from 'lucide-react'
import {
  getSettingsProfile,
  updateSettingsProfile,
  getKnowledgeEntries,
  deleteKnowledgeEntry,
  getSettingsSources,
  updateSettingsSources,
  getSettingsPreferences,
  updateSettingsPreferences,
} from '@/lib/api'
import type { KnowledgeEntryMeta, SettingsPreferences } from '@/lib/types'

// ── Profile Tab ──────────────────────────────────────────────────────────────

function ProfileTab() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({
    name: '', email: '', phone: '', github: '', linkedin: '', location: '',
    remote_pref: 'Remote', target_seniority: 'mid', target_remote: 'remote',
    target_salary_min: 0, preferred_roles: '', preferred_stack: '',
  })

  useEffect(() => {
    getSettingsProfile()
      .then((data) => {
        setForm({
          name: String(data.name ?? ''),
          email: String(data.email ?? ''),
          phone: String(data.phone ?? ''),
          github: String(data.github ?? ''),
          linkedin: String(data.linkedin ?? ''),
          location: String(data.location ?? ''),
          remote_pref: String(data.remote_pref ?? 'Remote'),
          target_seniority: String(data.target_seniority ?? 'mid'),
          target_remote: String(data.target_remote ?? 'remote'),
          target_salary_min: Number(data.target_salary_min ?? 0),
          preferred_roles: Array.isArray(data.preferred_roles) ? (data.preferred_roles as string[]).join(', ') : '',
          preferred_stack: Array.isArray(data.preferred_stack) ? (data.preferred_stack as string[]).join(', ') : '',
        })
      })
      .catch(() => toast.error('No se pudo cargar el perfil'))
      .finally(() => setLoading(false))
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      await updateSettingsProfile({
        ...form,
        preferred_roles: form.preferred_roles.split(',').map((s) => s.trim()).filter(Boolean),
        preferred_stack: form.preferred_stack.split(',').map((s) => s.trim()).filter(Boolean),
      })
      toast.success('Perfil guardado', { description: 'Los puntajes se actualizan en la próxima búsqueda o en Historial → Solo puntuar.' })
    } catch {
      toast.error('No se pudo guardar el perfil')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="space-y-3">{Array.from({length: 6}).map((_, i) => <Skeleton key={i} className="h-11 w-full" />)}</div>

  const field = (key: keyof typeof form, label: string, hint?: string, type = 'text') => (
    <div key={key} className="space-y-2">
      <Label className="text-sm">{label}</Label>
      <Input type={type} value={String(form[key])} placeholder={hint}
        onChange={(e) => setForm((p) => ({ ...p, [key]: type === 'number' ? Number(e.target.value) : e.target.value }))} className="h-10" />
    </div>
  )
  const choice = (key: 'target_seniority' | 'target_remote', label: string, options: [string, string][]) => (
    <div className="space-y-2">
      <Label className="text-sm">{label}</Label>
      <Select value={form[key]} onValueChange={(v) => setForm((p) => ({ ...p, [key]: v }))}>
        <SelectTrigger className="h-10 w-full"><SelectValue /></SelectTrigger>
        <SelectContent>{options.map(([v, text]) => <SelectItem key={v} value={v}>{text}</SelectItem>)}</SelectContent>
      </Select>
    </div>
  )
  const missing = ([['name', 'nombre'], ['email', 'correo'], ['phone', 'teléfono'], ['location', 'ubicación']] as const)
    .filter(([key]) => !form[key].trim()).map(([, label]) => label)

  return (
    <div className="space-y-5">
      {missing.length > 0 && (
        <p className="surface rise flex items-center gap-2 px-4 py-3 text-sm text-amber-400">
          <TriangleAlert className="size-4 shrink-0" /> Falta: {missing.join(', ')}. Se usa para llenar formularios y en tu CV.
        </p>
      )}
      <Card title="Quién eres" detail="Aparece en tu CV y en los formularios.">
        <div className="grid gap-5 sm:grid-cols-2">
          {field('name', 'Nombre')}{field('email', 'Correo')}{field('phone', 'Teléfono', '+51 …')}
          {field('location', 'Ubicación')}{field('github', 'GitHub', 'usuario')}{field('linkedin', 'LinkedIn', 'usuario')}
        </div>
      </Card>
      <Card title="Qué buscas" detail="Con esto se puntúan las ofertas.">
        <div className="grid gap-5 sm:grid-cols-2">
          {choice('target_seniority', 'Nivel', [['junior', 'Junior'], ['mid', 'Semi senior'], ['senior', 'Senior'], ['staff', 'Staff']])}
          {choice('target_remote', 'Modalidad preferida', [['remote', 'Remoto'], ['hybrid', 'Híbrido'], ['onsite', 'Presencial'], ['any', 'Cualquiera']])}
          {field('target_salary_min', 'Sueldo mínimo (soles al mes)', '0 = sin mínimo', 'number')}
        </div>
        {field('preferred_roles', 'Roles que quieres (separados por coma)', 'Backend, Full Stack')}
        {field('preferred_stack', 'Tus favoritas (opcional, separadas por coma)', 'Python, TypeScript, React')}
        <p className="text-sm text-muted-foreground">No hace falta listar todo: el puntaje usa todas las tecnologías de «Mi experiencia».</p>
      </Card>
      <Button onClick={save} disabled={saving}><Save /> {saving ? 'Guardando…' : 'Guardar perfil'}</Button>
    </div>
  )
}

function Card({ title, detail, children }: { title: string; detail?: string; children: React.ReactNode }) {
  return (
    <section className="surface rise space-y-5 p-6">
      <div>
        <h2 className="text-base font-medium">{title}</h2>
        {detail && <p className="text-sm text-muted-foreground">{detail}</p>}
      </div>
      {children}
    </section>
  )
}

// ── Knowledge Tab ────────────────────────────────────────────────────────────

function KnowledgeTab() {
  const [entries, setEntries] = useState<KnowledgeEntryMeta[]>([])
  const [loading, setLoading] = useState(true)

  const load = () => {
    getKnowledgeEntries()
      .then(setEntries)
      .catch(() => toast.error('No se pudieron cargar tus logros'))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const remove = async (id: string) => {
    try {
      await deleteKnowledgeEntry(id)
      toast.success('Entrada borrada')
      setEntries((prev) => prev.filter((e) => e.id !== id))
    } catch {
      toast.error('No se pudo borrar')
    }
  }

  const grouped = entries.reduce<Record<string, KnowledgeEntryMeta[]>>((acc, e) => {
    ;(acc[e.type] ??= []).push(e)
    return acc
  }, {})

  if (loading) return <div className="space-y-2">{Array.from({length: 5}).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}</div>

  return (
    <div className="space-y-6">
      <KnowledgeEditor files={entries.map((e) => e.source_file)} onSaved={load} />
      {Object.entries(grouped).map(([type, items]) => (
        <div key={type}>
          <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">{type}</p>
          <div className="space-y-1.5">
            {items.map((entry) => (
              <div key={entry.id} className="flex items-center justify-between px-3 py-2 surface">
                <div className="flex-1 min-w-0">
                  <p className="text-xs font-medium text-foreground truncate">{entry.title}</p>
                  <p className="text-xs text-muted-foreground">{entry.source_file}</p>
                </div>
                <AlertDialog>
                  <AlertDialogTrigger asChild>
                    <Button variant="ghost" size="icon-sm" className="text-muted-foreground hover:text-destructive shrink-0">
                      <Trash2 className="w-3.5 h-3.5" />
                    </Button>
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>¿Borrar entrada?</AlertDialogTitle>
                      <AlertDialogDescription>
                        Se borra <strong>{entry.title}</strong> de tus logros. No se puede deshacer.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>Cancelar</AlertDialogCancel>
                      <AlertDialogAction onClick={() => remove(entry.id)} className="bg-destructive text-destructive-foreground hover:bg-destructive/90">
                        Borrar
                      </AlertDialogAction>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
              </div>
            ))}
          </div>
        </div>
      ))}

      {entries.length === 0 && (
        <p className="text-xs text-muted-foreground">Todavía no hay entradas.</p>
      )}
    </div>
  )
}

// ── Sources Tab ──────────────────────────────────────────────────────────────

function SourcesTab() {
  const [raw, setRaw] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getSettingsSources()
      .then((data) => setRaw(JSON.stringify(data, null, 2)))
      .catch(() => toast.error('No se pudieron cargar las fuentes'))
      .finally(() => setLoading(false))
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      await updateSettingsSources(JSON.parse(raw))
      toast.success('Fuentes guardadas')
    } catch (e) {
      toast.error(e instanceof SyntaxError ? 'JSON inválido' : 'No se pudo guardar')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <Skeleton className="h-64 w-full" />

  let config: SourcesConfig | null = null
  try { config = JSON.parse(raw) } catch { /* se está editando el JSON a mano */ }
  const change = (edit: (c: SourcesConfig) => void) => {
    const next = JSON.parse(raw) as SourcesConfig
    edit(next)
    setRaw(JSON.stringify(next, null, 2))
  }
  const lines = (text: string) => text.split('\n')
  const clean = () => change((c) => {
    c.search.terms = c.search.terms.map((t) => t.trim()).filter(Boolean)
    if (c.linkedin?.posts) c.linkedin.posts = c.linkedin.posts.map((t) => t.trim()).filter(Boolean)
  })

  return (
    <div className="space-y-5">
      {config?.search && (
        <>
          <Card title="Qué se busca" detail="Una búsqueda por línea, como las escribirías en un portal.">
            <Textarea rows={8} value={config.search.terms.join('\n')} onBlur={clean}
              onChange={(e) => change((c) => { c.search.terms = lines(e.target.value) })} />
          </Card>
          <Card title="Posts de contratación en LinkedIn" detail="Frases a buscar, o enlaces de perfiles y empresas que quieres vigilar (una por línea).">
            <Textarea rows={5} value={(config.linkedin?.posts ?? []).join('\n')} onBlur={clean}
              placeholder="https://www.linkedin.com/in/reclutadora"
              onChange={(e) => change((c) => { c.linkedin = { ...c.linkedin, posts: lines(e.target.value) } })} />
          </Card>
          <Card title="Dónde se busca">
            <div className="grid gap-x-10 gap-y-3 sm:grid-cols-2">
              {Object.keys(config).filter((name) => name !== 'search').map((name) => {
                const section = config![name] as { enabled?: boolean }
                return (
                  <label key={name} className="flex items-center justify-between gap-3 text-sm">
                    <span className="font-mono">{name}</span>
                    <Switch checked={section.enabled !== false} onCheckedChange={(on) => change((c) => { (c[name] as { enabled?: boolean }).enabled = on })} />
                  </label>
                )
              })}
            </div>
          </Card>
        </>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground">Avanzado: toda la configuración en JSON</summary>
        <Textarea value={raw} onChange={(e) => setRaw(e.target.value)} className="mt-3 min-h-80 resize-y font-mono text-xs" />
      </details>
      <Button onClick={save} disabled={saving}><Save /> {saving ? 'Guardando…' : 'Guardar'}</Button>
    </div>
  )
}

type SourcesConfig = {
  search: { terms: string[] }
  linkedin?: { posts?: string[]; enabled?: boolean }
} & Record<string, unknown>

// ── Preferences Tab ──────────────────────────────────────────────────────────

function PreferencesTab() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [prefs, setPrefs] = useState<SettingsPreferences>({
    ai_provider: 'claude',
    scheduler_enabled: false,
    ingestion_cron: '0 8 * * *',
    embedding_cron: '30 8 * * *',
  })

  useEffect(() => {
    getSettingsPreferences()
      .then(setPrefs)
      .catch(() => toast.error('No se pudo cargar'))
      .finally(() => setLoading(false))
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      const res = await updateSettingsPreferences(prefs)
      toast.success(res.note ?? 'Guardado')
    } catch {
      toast.error('No se pudo guardar')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="space-y-3">{Array.from({length: 4}).map((_, i) => <Skeleton key={i} className="h-9 w-full" />)}</div>

  return (
    <div className="space-y-5 max-w-sm">
      <div className="space-y-1.5">
        <Label className="text-xs">Proveedor de IA</Label>
        <Select value={prefs.ai_provider} onValueChange={(v) => setPrefs((p) => ({ ...p, ai_provider: v }))}>
          <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
          <SelectContent>
            {['claude', 'gemini', 'openrouter', 'groq', 'ollama'].map((v) => (
              <SelectItem key={v} value={v} className="text-xs capitalize">{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="flex items-center justify-between py-1">
        <div>
          <p className="text-xs font-medium">Búsqueda programada</p>
          <p className="text-xs text-muted-foreground">Busca solo cada día a la hora indicada</p>
        </div>
        <Switch
          checked={prefs.scheduler_enabled}
          onCheckedChange={(v) => setPrefs((p) => ({ ...p, scheduler_enabled: v }))}
        />
      </div>

      {prefs.scheduler_enabled && (
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label className="text-xs">Cron de búsqueda</Label>
            <Input
              value={prefs.ingestion_cron}
              onChange={(e) => setPrefs((p) => ({ ...p, ingestion_cron: e.target.value }))}
              className="h-8 text-xs font-mono"
              placeholder="0 8 * * *"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">Cron de puntaje</Label>
            <Input
              value={prefs.embedding_cron}
              onChange={(e) => setPrefs((p) => ({ ...p, embedding_cron: e.target.value }))}
              className="h-8 text-xs font-mono"
              placeholder="30 8 * * *"
            />
          </div>
        </div>
      )}

      <Button size="sm" onClick={save} disabled={saving} className="gap-1.5">
        <Save className="w-3.5 h-3.5" />
        {saving ? 'Guardando…' : 'Guardar'}
      </Button>
    </div>
  )
}

// ── Page ─────────────────────────────────────────────────────────────────────

const SECTIONS = [
  { value: 'profile', label: 'Mi perfil', detail: 'Datos y lo que buscas', icon: User, content: <ProfileTab /> },
  { value: 'knowledge', label: 'Mi experiencia', detail: 'De aquí sale tu CV', icon: BriefcaseBusiness, content: <KnowledgeTab /> },
  { value: 'sources', label: 'Búsqueda', detail: 'Términos y portales', icon: Radar, content: <SourcesTab /> },
  { value: 'ranking', label: 'Puntaje', detail: 'Qué pesa más', icon: Gauge, content: <RankingTab /> },
  { value: 'memory', label: 'Memoria', detail: 'Lo que aprendió de ti', icon: Brain, content: <MemoryTab /> },
  { value: 'preferences', label: 'Sistema', detail: 'IA y programación', icon: SlidersHorizontal, content: <PreferencesTab /> },
]

export default function SettingsPage() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl space-y-8 px-4 py-8 sm:px-8">
        <PageHeader icon={SettingsIcon} title="Ajustes" description="Todo lo que puedes cambiar, por partes." />
        <Tabs defaultValue="profile" orientation="vertical" className="gap-8 md:flex-row md:items-start">
          <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1 bg-transparent p-0 md:sticky md:top-6 md:w-56 md:flex-col md:items-stretch">
            {SECTIONS.map(({ value, label, detail, icon: Icon }) => (
              <TabsTrigger key={value} value={value} className="h-auto flex-none justify-start gap-3 px-3 py-2.5 text-left">
                <Icon />
                <span>
                  <span className="block">{label}</span>
                  <span className="block text-xs font-normal text-muted-foreground max-md:hidden">{detail}</span>
                </span>
              </TabsTrigger>
            ))}
          </TabsList>
          <div className="min-w-0 flex-1">
            {SECTIONS.map(({ value, content }) => <TabsContent key={value} value={value}>{content}</TabsContent>)}
          </div>
        </Tabs>
      </div>
    </div>
  )
}
