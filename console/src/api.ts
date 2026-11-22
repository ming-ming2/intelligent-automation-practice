/** 백엔드 /api 호출과 응답 형식. 형식은 docs/ARCHITECTURE.md 4·10·12절을 따른다. */

export type CaseStatus =
  | 'RUNNING'
  | 'WAITING_INFO'
  | 'WAITING_REVIEW'
  | 'COMPLETED'
  | 'ON_HOLD'
  | 'EMERGENCY_ONLY'
  | 'FAILED'
  | 'STOPPED'

export type ReviewDecision = 'APPROVED' | 'REVISION_REQUESTED' | 'REJECTED'

export interface CaseSummary {
  case_id: string
  input_text: string
  created_at: string
  status: CaseStatus
  case_type: string | null
  is_urgent: boolean
  error: string | null
}

export interface TraceEntry {
  node: string
  summary: string
  at: string
}

export interface RetrievedDoc {
  chunk_id: string
  document_id: string
  title: string
  section: string
  publisher: string
  source_url: string
  version: string
  content: string
  score: number
}

export interface PublicApiItem {
  occrde: string | null
  occrAdres: string | null
  age: number | null
  ageNow: number | null
  sexdstnDscd: string | null
  writngTrgetDscd: string | null
  alldressingDscd: string | null
}

export interface PublicApiSection {
  status: 'SUCCESS' | 'NO_RESULT' | 'FAILED' | 'SKIPPED'
  notice: string
  target?: 'ALERT' | 'SEARCH'
  conditions?: Record<string, string | string[]>
  queried_at?: string
  total_count?: number
  items?: PublicApiItem[]
  error?: string | null
  attribution?: string
}

export interface ReportSource {
  chunk_id: string
  title: string
  section: string
  publisher: string
  source_url: string
  version: string
  retrieved_at: string
}

export interface ValidationRecord {
  passed: boolean
  issues: string[]
}

export interface ReviewRecord {
  status: ReviewDecision
  feedback: string
}

/** 보고서 초안. 담당자 승인 뒤의 최종 보고서는 FinalReport다(ARCHITECTURE 10절). */
export interface Report {
  case_id: string
  case_type: string
  summary: string
  emergency: { provided: boolean; notice: string }
  public_api: PublicApiSection
  guidance: { text: string; chunk_ids: string[] }[]
  sources: ReportSource[]
  unconfirmed: string[]
}

export interface FinalReport extends Report {
  validation: ValidationRecord
  validation_history: ValidationRecord[]
  review_history: ReviewRecord[]
  status: 'COMPLETED'
}

export interface CaseState {
  input_text: string
  case_type?: string
  case_summary?: string
  case_facts?: Record<string, string | null>
  is_urgent: boolean
  emergency_notice?: string
  missing_information: string[]
  clarification_answers?: string[]
  api_status?: PublicApiSection['status']
  retrieved_docs: RetrievedDoc[]
  evidence_assessment?: {
    covered: Record<string, string[]>
    missing_topics: string[]
    relevant_chunk_ids: string[]
  }
  draft_report: Report | null
  final_report: FinalReport | null
  validation_history: ValidationRecord[]
  review_history: ReviewRecord[]
  hold_reason?: string
  execution_status?: string
  execution_trace: TraceEntry[]
}

/** 지금 기다리는 입력. id는 답변·검토 요청에 함께 보내, 지난 대기에 대한 늦은 요청을 서버가 거른다. */
export type Waiting =
  | { id: string; kind: 'clarification'; questions: string[] }
  | { id: string; kind: 'review'; draft_report: Report; validation_result: ValidationRecord }

export interface CaseDetail extends CaseSummary {
  waiting: Waiting | null
  next: string[]
  public_api: PublicApiSection | null
  state: CaseState
}

export interface GraphStructure {
  nodes: string[]
  edges: { source: string; target: string; label: string | null; conditional: boolean }[]
}

export interface OfficialDocument {
  document_id: string
  title: string
  source_type: string
  publisher: string
  source_url: string
  version: string
  retrieved_at: string
  chunks: { chunk_id: string; chunk_index: number; section: string; content: string }[]
}

export type Position3D = [number, number, number]

export interface EmbeddingPoint {
  chunk_id: string
  document_id: string
  title: string
  section: string
  excerpt: string
  position: Position3D
}

export interface EmbeddingSpace {
  points: EmbeddingPoint[]
  explained_variance: number
}

export interface RetrievalQuery {
  query: string
  position: Position3D | null
  hits: { chunk_id: string; rank: number | null; score: number }[]
}

export interface RetrievalSpace {
  rounds: {
    round: number | null
    queries: RetrievalQuery[]
    assessment?: {
      candidate_chunk_ids?: string[]
      relevant_chunk_ids: string[]
      excluded_chunk_ids?: string[]
      covered?: Record<string, string[]>
    } | null
  }[]
  legacy: boolean
  cited: string[]
  report_status: 'draft' | 'final' | null
}

export type RegionSource = 'ALERT' | 'SEARCH'
export type RegionTarget = '010' | '060' | '070'
export interface RegionTotals {
  source: RegionSource
  target: RegionTarget
  queried_at: string
  total: number
  regions: { name: string; count: number }[]
  unknown: number
  mock: boolean
  complete: boolean
  received: number
  reported_total: number | null
  cached: boolean
}

export interface TestResult {
  id: string
  title: string
  input: string
  expected_nodes: string[]
  executed_at?: string
  status?: string
  api_status?: string | null
  path?: string[]
  matched?: boolean
  result_file?: string
  read_error?: boolean
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

const API_ERROR_MESSAGES: Record<number, string> = {
  404: '요청한 항목을 찾을 수 없습니다.',
  422: '입력값을 확인해 주세요.',
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' && /[가-힣]/.test(body.detail)
      ? body.detail
      : API_ERROR_MESSAGES[response.status] ?? `요청을 처리하지 못했습니다. (HTTP ${response.status})`
    throw new ApiError(response.status, detail)
  }
  if (!response.headers.get('Content-Type')?.includes('application/json')) {
    throw new ApiError(response.status, 'API 응답 형식이 올바르지 않습니다. 서버 주소와 버전을 확인해 주세요.')
  }
  return response.json() as Promise<T>
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: 'POST', body: JSON.stringify(body) })

export const api = {
  listCases: () => request<CaseSummary[]>('/cases'),
  getCase: (caseId: string) => request<CaseDetail>(`/cases/${encodeURIComponent(caseId)}`),
  createCase: (inputText: string) => post<{ case_id: string }>('/cases', { input_text: inputText }),
  answer: (caseId: string, interruptId: string, answer: string) =>
    post<{ case_id: string }>(`/cases/${encodeURIComponent(caseId)}/answer`, { interrupt_id: interruptId, answer }),
  review: (caseId: string, interruptId: string, status: ReviewDecision, feedback: string) =>
    post<{ case_id: string }>(`/cases/${encodeURIComponent(caseId)}/review`, {
      interrupt_id: interruptId,
      status,
      feedback,
    }),
  getGraph: () => request<GraphStructure>('/graph'),
  listDocuments: () => request<OfficialDocument[]>('/documents'),
  getEmbeddingSpace: () => request<EmbeddingSpace>('/embedding-space'),
  getRetrievalSpace: (caseId: string) =>
    request<RetrievalSpace>(`/cases/${encodeURIComponent(caseId)}/retrieval-space`),
  getRegionTotals: (source: RegionSource, target: RegionTarget) =>
    request<RegionTotals>(`/public-api/regions?source=${source}&target=${target}`),
  listTestResults: () => request<TestResult[]>('/test-results'),
}

export function errorMessage(error: unknown): string {
  if (error instanceof TypeError && error.message === 'Failed to fetch') return '서버에 연결할 수 없습니다.'
  return error instanceof Error ? error.message : String(error)
}
