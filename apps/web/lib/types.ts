export interface ScoreBreakdown {
  semantic: number
  keyword: number
  skill: number
  seniority: number
  preferences: number
}

export interface Job {
  id: number
  title: string
  company: string
  source: string
  url: string
  seniority: string | null
  remote_type: string | null
  salary_min: number | null
  salary_max: number | null
  stack: string[] | null
  ats_keywords: string[] | null
  match_score: number | null
  score_breakdown: ScoreBreakdown | null
  skill_gaps: string[] | null
  status: string
  posted_at: string | null
  ingested_at: string | null
}

export interface JobListItem {
  id: number
  title: string
  company: string
  source: string
  url: string
  seniority: string | null
  remote_type: string | null
  salary_min: number | null
  match_score: number | null
  skill_gaps: string[] | null
}

export interface JobListResponse {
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
}

export interface GenerateCVResult {
  id: number
  job_id: number
  pdf_path: string
  ats_score: number
  keyword_coverage: number
  missing_keywords: string[]
  bullets_selected: number
}

export interface ATSResult {
  cv_id: number
  job_id: number
  ats_score: number
  keyword_coverage: number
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
