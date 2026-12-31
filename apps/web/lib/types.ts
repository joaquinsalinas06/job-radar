export interface ScoreBreakdown {
  semantic: number
  keyword: number
  skill: number
  seniority: number
  preferences: number
  location?: number
  weights?: Record<string, number>
  why?: Record<string, string>
}

export interface Salary {
  salary_min: number | null
  salary_max: number | null
  salary_currency: string | null
  salary_period: string | null
  salary_monthly: number | null
}

export type Rating = 'buena' | 'regular' | 'mala'

export interface Offer {
  reasons: string[]
  pros: string[]
  cons: string[]
  alerts: string[]
  contract: string | null
  schedule: string | null
}

export interface OfferStatus {
  status: 'idle' | 'running' | 'done' | 'stopped' | 'error'
  done: number
  total: number
  pending: number
  error: string | null
}

export interface Job extends Salary {
  benefits: string[]
  rating: Rating | null
  offer: Offer | null
  id: number
  title: string
  company: string
  source: string
  url: string
  seniority: string | null
  remote_type: string | null
  stack: string[] | null
  ats_keywords: string[] | null
  match_score: number | null
  score_breakdown: ScoreBreakdown | null
  skill_gaps: string[] | null
  status: string
  posted_at: string | null
  ingested_at: string | null
  location: string | null
  apply_email: string | null
  description: string | null
  relevance_prob: number | null
  category: string | null
  discard_reason: string | null
  location_note: string | null
  review: string | null
}

export interface JobListItem extends Salary {
  benefits: string[]
  rating: Rating | null
  also_in: string[]
  id: number
  title: string
  company: string
  source: string
  url: string
  seniority: string | null
  remote_type: string | null
  match_score: number | null
  skill_gaps: string[] | null
  location: string | null
  category: string | null
  relevance_prob: number | null
  discard_reason: string | null
  location_note: string | null
  tags: string[]
  matched?: string[]
  home?: boolean
}

export interface JobListResponse {
  counts: { all: number; home: number; remote: number }
  total: number
  offset: number
  limit: number
  jobs: JobListItem[]
}

export interface CVGeneration {
  id: number
  job_id: number
  ats_score: number | null
  pdf_path: string | null
  created_at: string | null
  custom: boolean
  title: string
  company: string
}

export interface GenerateCVResult {
  id: number
  job_id: number
  pdf_path: string
  ats_score: number | null
  keyword_coverage: number | null
  missing_keywords: string[]
  formatting_issues: string[]
  notes: string
  bullets_selected: number
}

export interface ATSResult {
  cv_id: number
  job_id: number
  ats_score: number | null
  keyword_coverage: number | null
  missing_keywords: string[]
  formatting_issues: string[]
}

export interface PipelineResult {
  total_inserted?: number
  total_skipped?: number
  total_errors?: number
  error?: string
}

export interface PipelineState {
  status: 'idle' | 'running' | 'done' | 'error'
  started_at: string | null
  finished_at: string | null
  result: PipelineResult | null
}

export interface SchedulerJobState {
  status: 'idle' | 'running' | 'done' | 'error'
  last_run: string | null
  last_result: Record<string, unknown> | null
  next_run_time: string | null
}

export interface SchedulerState {
  running: boolean
  ingestion: SchedulerJobState
  embedding: SchedulerJobState
}

export interface HealthStats {
  total_jobs: number
  scored_jobs: number
  applied_jobs: number
}

export interface SuperPromptResult {
  job_id: number
  prompt: string
  char_count: number
  estimated_tokens: number
  recommended_model: string
}

export interface KnowledgeEntryMeta {
  id: string
  type: string
  title: string
  source_file: string
  metadata: Record<string, unknown>
}

export interface SettingsPreferences {
  ai_provider: string
  scheduler_enabled: boolean
  ingestion_cron: string
  embedding_cron: string
}

export interface BatchPlan {
  understood?: boolean
  action: 'tailor' | 'apply' | 'email'
  mode: 'review' | 'auto'
  filter: Record<string, unknown>
  explanation: string
}

export interface PreviewJob {
  id: number
  title: string
  company: string
  match_score: number | null
  remote_type: string | null
  source: string
}

export interface Proposal {
  id: number
  code: string
  application_id: number
  status: 'pending' | 'approved' | 'rejected' | 'changes' | 'expired' | 'superseded'
  summary: {
    company?: string
    title?: string
    form_url?: string
    cv?: string
    answers?: Record<string, string>
    open_answers?: Record<string, string>
  } | null
  answer_text: string | null
  expires_at: string
}

export interface ApplicationRow {
  id: number
  job_id: number
  cv_generation_id: number | null
  mode: string
  status: 'drafted' | 'sent' | 'needs_review' | 'failed'
  answers: { filled?: Record<string, string>; unknown?: string[]; notes?: string; draft?: string } | null
  screenshot_path: string | null
  error: string | null
  title: string
  company: string
  url: string
  source: string
}

export interface JobBrief {
  summary: string
  tags: string[]
  must_have: string[]
  nice_to_have: string[]
  responsibilities: string[]
  red_flags: string[]
  benefits?: string[]
  interview_topics?: string[]
  salary?: string | null
  experience?: string | null
  english?: string | null
  contract?: string | null
  work_mode?: string | null
  how_to_apply?: string | null
}

export interface Requirement {
  text: string
  have: boolean | null
}

export interface JobContext {
  insights: JobBrief | null
  better_than: number | null
  compared_with: number
  skills: { name: string; have: boolean; demand: number }[]
  age_days: number | null
  posted: boolean
  requirements: Requirement[]
  nice: Requirement[]
  similar: { id: number; title: string; company: string; match_score: number }[]
}

export interface CVBulletRow {
  id: number
  section: string
  at: string | null
  role: string | null
  text: string
  keywords: string[]
  selected: boolean
}

export interface ChatThread {
  id: number
  job_id: number | null
  title: string
  updated_at: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface QualityReport {
  stored: Record<string, number>
  last_run: { finished_at?: string; sources?: { source: string; new: number; skipped: number; error: string | null }[]; warnings?: string[] }
  score: number
  checks: { group: string; name: string; ok: boolean; detail: string; fix: string }[]
  claude: {
    api_key_source?: string
    model?: string
    checked_at?: string
    batch_account?: { api_key_source?: string; model?: string; config_dir?: string }
    rate_limit?: { status?: string; resets_at?: number; rate_limit_type?: string; utilization?: number | null }
  }
  selftest: { ran_at?: string; passed?: number; total?: number; cases?: { key: string; name: string; ok: boolean; detail: string; seconds: number }[] }
  overview: {
    total: number
    relevant: number
    discarded: number
    tagged: number
    cvs: number
    avg_ats: number | null
    histogram: number[]
    sources: [string, number][]
    modes: [string, number][]
    skills: { name: string; count: number; have: boolean }[]
  }
}

export interface BatchStatus {
  status: string
  error: string | null
  step?: string | null
  current?: string | null
  done?: number
  total?: number
}

export interface CVKeyword { term: string; required: boolean; known: boolean }
