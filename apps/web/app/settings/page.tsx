'use client'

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
import { Trash2, Plus, Save } from 'lucide-react'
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
    name: '', email: '', github: '', linkedin: '', location: '',
    remote_pref: 'Remote', target_seniority: 'mid', target_remote: 'remote',
    target_salary_min: 80000, preferred_roles: '', preferred_stack: '',
  })

  useEffect(() => {
    getSettingsProfile()
      .then((data) => {
        setForm({
          name: String(data.name ?? ''),
          email: String(data.email ?? ''),
          github: String(data.github ?? ''),
          linkedin: String(data.linkedin ?? ''),
          location: String(data.location ?? ''),
          remote_pref: String(data.remote_pref ?? 'Remote'),
          target_seniority: String(data.target_seniority ?? 'mid'),
          target_remote: String(data.target_remote ?? 'remote'),
          target_salary_min: Number(data.target_salary_min ?? 80000),
          preferred_roles: Array.isArray(data.preferred_roles) ? (data.preferred_roles as string[]).join(', ') : '',
          preferred_stack: Array.isArray(data.preferred_stack) ? (data.preferred_stack as string[]).join(', ') : '',
        })
      })
      .catch(() => toast.error('Failed to load profile'))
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
      toast.success('Profile saved')
    } catch {
      toast.error('Failed to save profile')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="space-y-3">{Array.from({length: 6}).map((_, i) => <Skeleton key={i} className="h-9 w-full" />)}</div>

  return (
    <div className="space-y-4 max-w-lg">
      {([
        ['name', 'Name'], ['email', 'Email'], ['github', 'GitHub'], ['linkedin', 'LinkedIn'], ['location', 'Location'],
      ] as [keyof typeof form, string][]).map(([key, label]) => (
        <div key={key} className="space-y-1.5">
          <Label className="text-xs">{label}</Label>
          <Input
            value={String(form[key])}
            onChange={(e) => setForm((p) => ({ ...p, [key]: e.target.value }))}
            className="h-8 text-xs"
          />
        </div>
      ))}

      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-1.5">
          <Label className="text-xs">Seniority target</Label>
          <Select value={form.target_seniority} onValueChange={(v) => setForm((p) => ({ ...p, target_seniority: v }))}>
            <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {['junior', 'mid', 'senior', 'staff'].map((v) => (
                <SelectItem key={v} value={v} className="text-xs">{v}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Remote preference</Label>
          <Select value={form.target_remote} onValueChange={(v) => setForm((p) => ({ ...p, target_remote: v }))}>
            <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              {['remote', 'hybrid', 'any'].map((v) => (
                <SelectItem key={v} value={v} className="text-xs">{v}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="space-y-1.5">
        <Label className="text-xs">Target salary min (USD)</Label>
        <Input
          type="number"
          value={form.target_salary_min}
          onChange={(e) => setForm((p) => ({ ...p, target_salary_min: Number(e.target.value) }))}
          className="h-8 text-xs"
        />
      </div>

      <div className="space-y-1.5">
        <Label className="text-xs">Preferred roles (comma-separated)</Label>
        <Input
          value={form.preferred_roles}
          onChange={(e) => setForm((p) => ({ ...p, preferred_roles: e.target.value }))}
          className="h-8 text-xs"
          placeholder="Backend Engineer, Full Stack Engineer"
        />
      </div>

      <div className="space-y-1.5">
        <Label className="text-xs">Preferred stack (comma-separated)</Label>
        <Input
          value={form.preferred_stack}
          onChange={(e) => setForm((p) => ({ ...p, preferred_stack: e.target.value }))}
          className="h-8 text-xs"
          placeholder="Python, TypeScript, React"
        />
      </div>

      <Button size="sm" onClick={save} disabled={saving} className="gap-1.5">
        <Save className="w-3.5 h-3.5" />
        {saving ? 'Saving...' : 'Save Profile'}
      </Button>
    </div>
  )
}

// ── Knowledge Tab ────────────────────────────────────────────────────────────

function KnowledgeTab() {
  const [entries, setEntries] = useState<KnowledgeEntryMeta[]>([])
  const [loading, setLoading] = useState(true)

  const load = () => {
    getKnowledgeEntries()
      .then(setEntries)
      .catch(() => toast.error('Failed to load knowledge'))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const remove = async (id: string) => {
    try {
      await deleteKnowledgeEntry(id)
      toast.success('Entry deleted')
      setEntries((prev) => prev.filter((e) => e.id !== id))
    } catch {
      toast.error('Failed to delete')
    }
  }

  const grouped = entries.reduce<Record<string, KnowledgeEntryMeta[]>>((acc, e) => {
    ;(acc[e.type] ??= []).push(e)
    return acc
  }, {})

  if (loading) return <div className="space-y-2">{Array.from({length: 5}).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}</div>

  return (
    <div className="space-y-6">
      {Object.entries(grouped).map(([type, items]) => (
        <div key={type}>
          <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">{type}</p>
          <div className="space-y-1.5">
            {items.map((entry) => (
              <div key={entry.id} className="flex items-center justify-between px-3 py-2 bg-card border border-border rounded-lg">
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
                      <AlertDialogTitle>Delete entry?</AlertDialogTitle>
                      <AlertDialogDescription>
                        This permanently removes <strong>{entry.title}</strong> from the knowledge base. This action cannot be undone.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>Cancel</AlertDialogCancel>
                      <AlertDialogAction onClick={() => remove(entry.id)} className="bg-destructive text-destructive-foreground hover:bg-destructive/90">
                        Delete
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
        <p className="text-xs text-muted-foreground">No knowledge entries found.</p>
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
      .catch(() => toast.error('Failed to load sources'))
      .finally(() => setLoading(false))
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      await updateSettingsSources(JSON.parse(raw))
      toast.success('Sources saved')
    } catch (e) {
      toast.error(e instanceof SyntaxError ? 'Invalid JSON' : 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <Skeleton className="h-64 w-full" />

  return (
    <div className="space-y-3 max-w-xl">
      <p className="text-xs text-muted-foreground">Edit sources configuration as JSON (mirrors config/sources.yaml).</p>
      <Textarea
        value={raw}
        onChange={(e) => setRaw(e.target.value)}
        className="font-mono text-xs min-h-64 resize-y"
      />
      <Button size="sm" onClick={save} disabled={saving} className="gap-1.5">
        <Save className="w-3.5 h-3.5" />
        {saving ? 'Saving...' : 'Save Sources'}
      </Button>
    </div>
  )
}

// ── Preferences Tab ──────────────────────────────────────────────────────────

function PreferencesTab() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [prefs, setPrefs] = useState<SettingsPreferences>({
    ai_provider: 'gemini',
    scheduler_enabled: false,
    ingestion_cron: '0 8 * * *',
    embedding_cron: '30 8 * * *',
  })

  useEffect(() => {
    getSettingsPreferences()
      .then(setPrefs)
      .catch(() => toast.error('Failed to load preferences'))
      .finally(() => setLoading(false))
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      const res = await updateSettingsPreferences(prefs)
      toast.success(res.note ?? 'Preferences saved')
    } catch {
      toast.error('Failed to save preferences')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="space-y-3">{Array.from({length: 4}).map((_, i) => <Skeleton key={i} className="h-9 w-full" />)}</div>

  return (
    <div className="space-y-5 max-w-sm">
      <div className="space-y-1.5">
        <Label className="text-xs">AI Provider</Label>
        <Select value={prefs.ai_provider} onValueChange={(v) => setPrefs((p) => ({ ...p, ai_provider: v }))}>
          <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
          <SelectContent>
            {['gemini', 'openrouter', 'groq', 'ollama'].map((v) => (
              <SelectItem key={v} value={v} className="text-xs capitalize">{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="flex items-center justify-between py-1">
        <div>
          <p className="text-xs font-medium">Scheduler enabled</p>
          <p className="text-xs text-muted-foreground">Auto-sync daily at configured time</p>
        </div>
        <Switch
          checked={prefs.scheduler_enabled}
          onCheckedChange={(v) => setPrefs((p) => ({ ...p, scheduler_enabled: v }))}
        />
      </div>

      {prefs.scheduler_enabled && (
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label className="text-xs">Ingestion cron</Label>
            <Input
              value={prefs.ingestion_cron}
              onChange={(e) => setPrefs((p) => ({ ...p, ingestion_cron: e.target.value }))}
              className="h-8 text-xs font-mono"
              placeholder="0 8 * * *"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">Embedding cron</Label>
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
        {saving ? 'Saving...' : 'Save Preferences'}
      </Button>
    </div>
  )
}

// ── Page ─────────────────────────────────────────────────────────────────────

export default function SettingsPage() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h2 className="text-base font-medium text-foreground">Settings</h2>
        <p className="text-xs text-muted-foreground mt-1">Configure your profile, knowledge base, sources, and AI preferences.</p>
      </div>

      <Tabs defaultValue="profile" className="space-y-6">
        <TabsList className="h-8">
          <TabsTrigger value="profile" className="text-xs px-3">Profile</TabsTrigger>
          <TabsTrigger value="knowledge" className="text-xs px-3">Knowledge</TabsTrigger>
          <TabsTrigger value="sources" className="text-xs px-3">Sources</TabsTrigger>
          <TabsTrigger value="preferences" className="text-xs px-3">Preferences</TabsTrigger>
        </TabsList>

        <TabsContent value="profile"><ProfileTab /></TabsContent>
        <TabsContent value="knowledge"><KnowledgeTab /></TabsContent>
        <TabsContent value="sources"><SourcesTab /></TabsContent>
        <TabsContent value="preferences"><PreferencesTab /></TabsContent>
      </Tabs>
    </div>
  )
}
