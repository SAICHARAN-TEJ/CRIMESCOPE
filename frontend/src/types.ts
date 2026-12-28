export type CaseStatus = 'queued' | 'processing' | 'completed' | 'partial' | 'failed'
export type StageState = 'QUEUED' | 'ACTIVE' | 'WAITING' | 'COMPLETED' | 'FAILED' | 'SKIPPED'
export type Verification = 'quoted' | 'named' | 'unverified'

export interface CaseSummary {
  job_id: string
  owner?: string
  status: CaseStatus
  question: string
  files: string[]
  created_at: string
}

export interface Stage {
  stage: string
  state: StageState
  label: string
  detail: string
}

export interface Entity {
  id: string
  type: string
  name: string
  confidence: number
  votes?: string
  quote?: string
  source?: string
  verification?: Verification
  properties?: Record<string, unknown>
}

export interface Relationship {
  source_id: string
  target_id: string
  type: string
  confidence: number
  quote?: string
  source?: string
  verification?: Verification
}

export interface Quote {
  quote: string
  source: string
}

export interface Contradiction {
  topic: string
  explanation: string
  first: Quote
  second: Quote
}

export interface Report {
  question: string
  summary: string
  timeline: { time: string; event: string; source: string }[]
  key_findings: { finding: string; quote: string; source: string; verified: boolean }[]
  evidence_gaps: string[]
  recommended_actions: string[]
}

export interface Perspective {
  persona_name: string
  persona_role: string
  insight: string
  follow_up_questions: string[]
  suspicions: string[]
  alternative_interpretations: string[]
}

export interface EvidenceFile {
  filename: string
  kind?: string
  sha256?: string
  notes?: string[]
  error?: string
}

export interface CaseResult {
  evidence: EvidenceFile[]
  entities: Entity[]
  relationships: Relationship[]
  perspectives: Perspective[]
  contradictions: Contradiction[]
  report: Report | null
  warnings: string[]
  stages: Stage[]
}

export interface Message {
  role: 'user' | 'assistant'
  content: string
}

export interface CaseDetail {
  job_id: string
  owner?: string
  /** False for a case that a colleague shared. */
  mine?: boolean
  shared_with?: string[]
  status: CaseStatus
  question: string
  files: { filename: string }[]
  result: CaseResult | null
  error: string | null
  conversation: { id: string; messages: Message[] } | null
}

export interface Section {
  source: string
  text: string
}

export interface Person {
  persona_id: string
  name: string
  role: string
}

export interface WhatIf {
  status: 'pending' | 'running' | 'completed' | 'failed'
  hypothesis: string
  result: {
    error?: string
    consensus_verdict?: string
    evaluations?: { persona_name: string; persona_role: string; verdict: string; reasoning: string }[]
    new_entities?: { name?: string; type?: string }[]
    new_edges?: { source?: string; target?: string; type?: string }[]
    removed_entities?: { name?: string; reason?: string }[]
    removed_edges?: { source?: string; target?: string; reason?: string }[]
    warnings?: string[]
  } | null
}

export interface Team {
  plan: 'community' | 'team' | 'enterprise'
  state: 'active' | 'grace' | 'ended'
  customer: string
  expires: string | null
  problem: string
  seats: number
  features: string[]
  people: { username: string; is_admin: boolean; cases: number; two_step: boolean }[]
}

export interface Account {
  username: string
  email: string | null
  app: boolean
  passkeys: { id: string; name: string; created: string }[]
  codes_left: number
  sessions: { id: string; seen: number; ip: string; device: string; how: string; here: boolean }[]
}

export interface Activity {
  id: number
  at: string
  actor: string
  action: string
  target: string
  detail: string
  ip: string
}

/** One event of a running case. */
export interface CaseEvent {
  event: string
  data: Record<string, any>
}

/** Where the workspace gets its data. The app talks to the API, the demo to fixtures. */
export interface CaseSource {
  list(): Promise<CaseSummary[]>
  get(id: string): Promise<CaseDetail>
  evidence(id: string): Promise<Section[]>
  start(files: File[], question: string, progress: (name: string, percent: number) => void): Promise<string>
  retry(id: string): Promise<void>
  remove(id: string): Promise<void>
  share(id: string, username: string): Promise<void>
  unshare(id: string, username: string): Promise<void>
  /** Saves the report as a Word file. */
  download(id: string): Promise<void>
  people(id: string): Promise<Person[]>
  ask(id: string, message: string, conversationId?: string, personId?: string): Promise<{ conversation_id: string; message: string }>
  whatIf(id: string, hypothesis: string): Promise<string>
  whatIfResult(id: string): Promise<WhatIf>
  /** Calls back for every event until the case ends. Returns a function that stops. */
  watch(id: string, onEvent: (e: CaseEvent) => void, onProblem: (message: string) => void): () => void
}
