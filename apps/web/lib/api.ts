import type { CVKeyword,
  ApplicationRow,
  ATSResult,
  BatchPlan,
  BatchStatus,
  Proposal,
  ChatMessage,
  ChatThread,
  CVBulletRow,
  JobContext,
  QualityReport,
  PreviewJob,
  CVGeneration,
  GenerateCVResult,
  Job,
  JobListResponse,
  KnowledgeEntryMeta,
  PipelineState,
  SchedulerState,
  SettingsPreferences,
  SuperPromptResult, OfferStatus } from './types'

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

/** El mensaje que escribió la API, sin el envoltorio JSON. */
async function apiError(res: Response): Promise<Error> {
  const body = await res.text().catch(() => '')
  try {
    const detail = JSON.parse(body).detail
    if (typeof detail === 'string') return new Error(detail)
  } catch {
    // no era JSON
  }
  return new Error(`API ${res.status}: ${body}`)
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { ...init, cache: 'no-store' })
  if (!res.ok) {
    throw await apiError(res)
  }
  return res.json() as Promise<T>
}

export interface ListJobsParams {
  min_score?: number
  remote?: string
  seniority?: string
  sort?: string
  discarded?: boolean
  area?: string
  q?: string
  limit?: number
  offset?: number
  with_salary?: boolean
  benefit?: string
  rating?: string
  min_salary?: number
}

export function listJobs(params?: ListJobsParams): Promise<JobListResponse> {
  const q = new URLSearchParams()
  if (params?.min_score != null) q.set('min_score', String(params.min_score))
  if (params?.remote) q.set('remote', params.remote)
  if (params?.seniority) q.set('seniority', params.seniority)
  if (params?.sort) q.set('sort', params.sort)
  if (params?.discarded) q.set('discarded', 'true')
  if (params?.area) q.set('area', params.area)
  if (params?.q) q.set('q', params.q)
  if (params?.with_salary) q.set('with_salary', 'true')
  if (params?.benefit) q.set('benefit', params.benefit)
  if (params?.rating) q.set('rating', params.rating)
  if (params?.min_salary) q.set('min_salary', String(params.min_salary))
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

export function getOfferStatus(): Promise<OfferStatus> {
  return apiFetch<OfferStatus>('/api/offers/status')
}

export function analyzeOffers(): Promise<{ started: boolean }> {
  return apiFetch<{ started: boolean }>('/api/offers/analyze', { method: 'POST' })
}

export function stopOffers(): Promise<{ status: string }> {
  return apiFetch<{ status: string }>('/api/offers/stop', { method: 'POST' })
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
    body: sources ? JSON.stringify(sources) : undefined,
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

function send<T>(path: string, method: 'POST' | 'PUT', body?: unknown): Promise<T> {
  return apiFetch<T>(path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

// Feedback and learning
export const sendFeedback = (jobId: number, signal: string, comment?: string) =>
  send<{ status: string }>(`/api/jobs/${jobId}/feedback`, 'POST', { signal, comment: comment || null })
export const getMemory = () =>
  apiFetch<{ content: string; history: { id: string; content: string }[] }>('/api/memory')
export const saveMemory = (content: string) => send<{ status: string }>('/api/memory', 'PUT', { content })
export const updateMemory = () => send<{ summary: string }>('/api/memory/update', 'POST')
export const getRanking = () =>
  apiFetch<{ yaml: string; learned_overrides: Record<string, unknown> }>('/api/ranking')
export const saveRanking = (yaml: string) => send<{ status: string }>('/api/ranking', 'PUT', { yaml })

// Knowledge files
export const readKnowledgeFile = (id: string) => apiFetch<{ content: string }>(`/api/settings/file/${id}`)
export const writeKnowledgeFile = (id: string, content: string) =>
  send<{ status: string }>(`/api/settings/file/${id}`, 'PUT', { content })

// Batch
export const planBatch = (command: string) =>
  send<{ plan: BatchPlan; jobs: PreviewJob[] }>('/api/batch/plan', 'POST', { command })
export const runBatch = (jobIds: number[], action: string, mode: string) =>
  send<{ status: string }>('/api/batch/run', 'POST', { job_ids: jobIds, action, mode })
export const getBatchStatus = () => apiFetch<BatchStatus>('/api/batch/status')
export const markSent = (id: number) => send<{ status: string }>(`/api/applications/${id}/mark-sent`, 'POST', {})
export const listApplications = () => apiFetch<ApplicationRow[]>('/api/applications')
export const sendApplications = (ids: number[]) =>
  send<{ status: string }>('/api/applications/send', 'POST', { application_ids: ids })
export const screenshotUrl = (id: number) => `${API_URL}/api/applications/${id}/screenshot`
export const runAgent = (jobIds: number[]) => send<{ status: string }>('/api/agent/run', 'POST', { job_ids: jobIds })
export const listApprovals = () => apiFetch<Proposal[]>('/api/approvals')
export const answerApproval = (id: number, decision: 'approve' | 'reject') =>
  send<{ status: string }>(`/api/approvals/${id}/${decision}`, 'POST', {})

// Insights
export const getJobContext = (id: number) => apiFetch<JobContext>(`/api/jobs/${id}/context`)
export const makeInsights = (id: number, force = false) =>
  send<JobContext>(`/api/jobs/${id}/insights${force ? '?force=true' : ''}`, 'POST')
export const openInBrowser = (id: number) => send<{ status: string }>(`/api/jobs/${id}/open`, 'POST')

// CV editor
export const getCVBullets = (jobId: number) => apiFetch<{ bullets: CVBulletRow[]; skills: string[] }>(`/api/cv/bullets/${jobId}`)
export const suggestCV = (jobId: number, instructions: string) =>
  send<{ bullets: { id: number; text: string }[]; notes: string; skills: string[] | null }>(`/api/cv/suggest/${jobId}`, 'POST', { instructions })
export const customCV = (jobId: number, bullets: { id: number; text: string }[], skills: string[] | null) =>
  send<GenerateCVResult>(`/api/cv/custom/${jobId}`, 'POST', { bullets, skills })

// Chat
export const listThreads = (jobId?: number) =>
  apiFetch<ChatThread[]>(`/api/chat/threads${jobId == null ? '' : `?job_id=${jobId}`}`)
export const getThread = (id: number) => apiFetch<ChatMessage[]>(`/api/chat/threads/${id}`)
export const deleteThread = (id: number) => apiFetch<{ status: string }>(`/api/chat/threads/${id}`, { method: 'DELETE' })

export type ChatEvent =
  | { type: 'thread'; id: number }
  | { type: 'text'; text: string }
  | { type: 'error'; error: string }
  | { type: 'done' }

export async function streamChat(
  body: { message: string; thread_id?: number | null; job_id?: number | null; web?: boolean },
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const res = await fetch(`${API_URL}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok || !res.body) throw await apiError(res)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    buffer += value
    const parts = buffer.split('\n\n')
    buffer = parts.pop() ?? ''
    for (const part of parts) {
      if (part.startsWith('data: ')) onEvent(JSON.parse(part.slice(6)) as ChatEvent)
    }
  }
}

// Quality
export const getQuality = () => apiFetch<QualityReport>('/api/quality')
export const runSelftestCase = (key: string) =>
  send<QualityReport['selftest']>(`/api/quality/selftest?case=${key}`, 'POST')

export const cvKeywords = (jobId: number) => send<{ keywords: CVKeyword[] }>(`/api/cv/keywords/${jobId}`, 'POST', {})
export const cvLatex = (cvId: number) => apiFetch<{ latex_source: string }>(`/api/cv/${cvId}/latex`)
export const compileLatex = (jobId: number, latex: string) => send<GenerateCVResult>(`/api/cv/latex/${jobId}`, 'POST', { latex })
