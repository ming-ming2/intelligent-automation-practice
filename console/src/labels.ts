/** 화면에 보이는 이름. 코드 값은 백엔드와 같고, 사람이 읽는 이름만 여기서 바꾼다. */

import type { CaseStatus } from './api'
import { articleNumbers } from './format'

export const NODE_LABELS: Record<string, string> = {
  __start__: '시작',
  __end__: '종료',
  check_urgency: '긴급 여부 확인',
  show_emergency_guidance: '긴급 신고 안내',
  classify_case: '문의 분류',
  check_required_info: '필수 정보 확인',
  request_more_info: '추가 질문',
  lookup_police_api: '공개 API 조회',
  retrieve_guidance: '공식 문서 검색',
  evaluate_evidence: '근거 판단',
  refine_search: '재검색',
  create_draft: '초안 작성',
  validate_report: '근거 검증',
  rewrite_draft: '초안 재작성',
  human_review: '담당자 검토',
  revise_report: '보고서 수정',
  finalize_report: '보고서 확정',
  hold_case: '보류 처리',
}

/** 조건부 Edge의 분기 값(routing.py가 돌려주는 값). */
export const ROUTE_LABELS: Record<string, string> = {
  emergency: '긴급',
  normal: '일반',
  classify: '분류 전',
  check_info: '정보 확인',
  hold: '보류',
  ask: '정보 부족',
  lookup: '정보 충분',
  recheck: '답변',
  draft: '근거 충분',
  retry: '근거 부족',
  search: '새 검색어 확보',
  review: '통과',
  rewrite: '실패',
  approve: '승인',
  revise: '수정 요청',
}

export const STATUS_LABELS: Record<CaseStatus, string> = {
  RUNNING: '진행 중',
  WAITING_INFO: '답변 대기',
  WAITING_REVIEW: '검토 대기',
  COMPLETED: '완료',
  ON_HOLD: '보류',
  EMERGENCY_ONLY: '긴급 안내 후 종료',
  FAILED: '오류',
  STOPPED: '중단',
}

export const STATUS_TONES: Record<CaseStatus, string> = {
  RUNNING: 'info',
  WAITING_INFO: 'warn',
  WAITING_REVIEW: 'warn',
  COMPLETED: 'ok',
  ON_HOLD: 'neutral',
  EMERGENCY_ONLY: 'danger',
  FAILED: 'danger',
  STOPPED: 'neutral',
}

export const TERMINAL_STATUSES = new Set<CaseStatus>(['COMPLETED', 'ON_HOLD', 'EMERGENCY_ONLY'])

/** 근거 칩에 쓰는 문서 약칭. 없는 문서는 전체 제목으로 표시한다. */
export const DOCUMENT_SHORT_NAMES: Record<string, string> = {
  'LAW-MISSING-CHILD-ACT': '실종아동법',
  'RULE-MISSING-PERSON-AFFAIRS': '업무처리 규칙',
  'GUIDE-MISSING-RESPONSE': '발견 시 대처법',
  'GUIDE-CHILD-SAFETY-HOUSE': '아동안전지킴이집 안내',
  'GUIDE-PRE-REGISTRATION': '사전등록 안내',
}

/** 근거 칩 이름. 「업무처리 규칙 제10조」처럼 문서 약칭과 조 번호만 보인다. */
export function citationName(doc: { document_id: string; title: string; section: string }): string {
  return [DOCUMENT_SHORT_NAMES[doc.document_id] ?? doc.title, articleNumbers(doc.section)].filter(Boolean).join(' ')
}

export const CASE_TYPE_LABELS: Record<string, string> = {
  FOUND_CHILD: '아동 발견',
  MISSING_CHILD: '아동 실종',
  MISSING_ELDERLY: '고령자 실종',
  SIGHTING_REPORT: '목격 제보',
  GENERAL_INQUIRY: '일반 문의',
  OTHER: '기타',
}

export const API_STATUS_LABELS: Record<string, string> = {
  SUCCESS: '조회 성공',
  NO_RESULT: '조회 결과 없음',
  FAILED: '조회 실패',
  SKIPPED: '조회 생략',
}

export const API_TARGET_LABELS: Record<string, string> = {
  ALERT: '실종경보',
  SEARCH: '실종검색',
}

/** 안전Dream 응답의 대상 구분 코드(writngTrgetDscd). */
export const TARGET_CODE_LABELS: Record<string, string> = {
  '010': '아동(18세 미만)',
  '020': '가출인',
  '040': '시설보호무연고자',
  '060': '지적장애인',
  '061': '지적장애인(18세 미만)',
  '062': '지적장애인(18세 이상)',
  '070': '치매질환자',
  '080': '기타',
}

/** 안전Dream 요청 조건(police_api.build_conditions). */
export const CONDITION_LABELS: Record<string, string> = {
  writngTrgetDscds: '대상',
  occrAdres: '발생 장소',
  occrde: '발생일',
}

export const FACT_LABELS: Record<string, string> = {
  subject: '대상자',
  seen_at: '시각',
  seen_place: '장소',
  appearance: '인상착의',
  current_state: '현재 상황',
}

export const REVIEW_LABELS: Record<string, string> = {
  APPROVED: '승인',
  REVISION_REQUESTED: '수정 요청',
  REJECTED: '반려',
}

export function nodeLabel(node: string): string {
  return NODE_LABELS[node] ?? node
}

const TRACE_LABELS: Record<string, string> = {
  ...CASE_TYPE_LABELS,
  ...REVIEW_LABELS,
  ...API_TARGET_LABELS,
  NONE: '조회 대상 없음',
}

export function traceSummary(summary: string): string {
  return summary
    .replace(/\b[A-Z][A-Z_]+\b/g, (code) => TRACE_LABELS[code] ?? code)
    .replaceAll('문서 조각', '발췌문')
    .replaceAll('조문 조각', '조문 발췌문')
}

export function statusLabel(status?: string | null): string {
  if (!status) return '-'
  return STATUS_LABELS[status as CaseStatus] ?? status
}
