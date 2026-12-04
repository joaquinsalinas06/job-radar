import type {
  ATSResult,
  CVGeneration,
  GenerateCVResult,
  Job,
  JobListResponse,
  KnowledgeEntryMeta,
  PipelineState,
  SchedulerState,
  SettingsPreferences,
  SuperPromptResult,
} from './types'

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { ...init, cache: 'no-store' })
  if (!res.ok) {
    const body = await res.text().catch(() => 'Unknown error')
    throw new Error(`API ${res.status}: ${body}`)
  }
  return res.json() as Promise<T>
}

export interface ListJobsParams {
  min_score?: number
  remote?: string
  seniority?: string
  sort?: string
  limit?: number
  offset?: number
}

export function listJobs(params?: ListJobsParams): Promise<JobListResponse> {
  const q = new URLSearchParams()
  if (params?.min_score != null) q.set('min_score', String(params.min_score))
  if (params?.remote) q.set('remote', params.remote)
  if (params?.seniority) q.set('seniority', params.seniority)
  if (params?.sort) q.set('sort', params.sort)
  if (params?.limit != null) q.set('limit', String(params.limit))
  if (params?.offset != null) q.set('offset', String(params.offset))
  const qs = q.toString()
  return apiFetch<JobListResponse>(`/api/jobs${qs ? `?${qs}` : ''}`)
}

export function getJob(id: number): Promise<Job> {
  return apiFetch<Job>(`/api/jobs/${id}`)
}

export function updateJobStatus(id: number, status: string): Promise<Job> {
  return apiFetch<Job>(`/api/jobs/${id}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  })
}

export function listCVs(): Promise<CVGeneration[]> {
  return apiFetch<CVGeneration[]>('/api/cv/history')
}

export function generateCV(jobId: number): Promise<GenerateCVResult> {
  return apiFetch<GenerateCVResult>(`/api/cv/generate/${jobId}`, { method: 'POST' })
}

export function getCVATS(cvId: number): Promise<ATSResult> {
  return apiFetch<ATSResult>(`/api/cv/${cvId}/ats`)
}

export function getPipelineStatus(): Promise<PipelineState> {
  return apiFetch<PipelineState>('/api/pipeline/status')
}

export function runPipeline(sources?: string[]): Promise<{ status: string }> {
  return apiFetch<{ status: string }>('/api/pipeline/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: sources ? JSON.stringify(sources) : '{}',
  })
}

export function runEmbedPipeline(): Promise<{ status: string }> {
  return apiFetch<{ status: string }>('/api/pipeline/embed', { method: 'POST' })
}

export function pdfUrl(cvId: number): string {
  return `${API_URL}/api/cv/${cvId}/pdf`
}

// CV extras
export function generateSuperPrompt(jobId: number): Promise<SuperPromptResult> {
  return apiFetch<SuperPromptResult>(`/api/cv/super-prompt/${jobId}`, { method: 'POST' })
}

export function generateAll(jobId: number): Promise<{ job_id: number; super_prompt: SuperPromptResult; llm_direct: GenerateCVResult }> {
  return apiFetch(`/api/cv/generate-all/${jobId}`, { method: 'POST' })
}

// Settings
export function getSettingsProfile(): Promise<Record<string, unknown>> {
  return apiFetch('/api/settings/profile')
}

export function updateSettingsProfile(body: Record<string, unknown>): Promise<{ status: string }> {
  return apiFetch('/api/settings/profile', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function getKnowledgeEntries(): Promise<KnowledgeEntryMeta[]> {
  return apiFetch('/api/settings/knowledge')
}

export function createKnowledgeEntry(body: Record<string, unknown>): Promise<{ status: string }> {
  return apiFetch('/api/settings/knowledge', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function updateKnowledgeEntry(id: string, body: Record<string, unknown>): Promise<{ status: string }> {
  return apiFetch(`/api/settings/knowledge/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function deleteKnowledgeEntry(id: string): Promise<{ status: string }> {
  return apiFetch(`/api/settings/knowledge/${id}`, { method: 'DELETE' })
}

export function getSettingsSources(): Promise<Record<string, unknown>> {
  return apiFetch('/api/settings/sources')
}

export function updateSettingsSources(body: Record<string, unknown>): Promise<{ status: string }> {
  return apiFetch('/api/settings/sources', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function getSettingsPreferences(): Promise<SettingsPreferences> {
  return apiFetch('/api/settings/preferences')
}

export function updateSettingsPreferences(body: SettingsPreferences): Promise<{ status: string; note?: string }> {
  return apiFetch('/api/settings/preferences', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// Scheduler
export function getSchedulerStatus(): Promise<SchedulerState> {
  return apiFetch<SchedulerState>('/api/scheduler/status')
}

export function schedulerRunNow(
  job: 'ingestion' | 'embedding' = 'ingestion',
): Promise<{ status: string; job: string }> {
  return apiFetch<{ status: string; job: string }>(
    `/api/scheduler/run-now?job=${job}`,
    { method: 'POST' },
  )
}

export function schedulerPauseJob(job: 'ingestion' | 'embedding'): Promise<SchedulerState> {
  return apiFetch<SchedulerState>(`/api/scheduler/pause?job=${job}`, { method: 'POST' })
}

export function schedulerResumeJob(job: 'ingestion' | 'embedding'): Promise<SchedulerState> {
  return apiFetch<SchedulerState>(`/api/scheduler/resume?job=${job}`, { method: 'POST' })
}
