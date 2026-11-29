import { GitBranch } from "lucide-react";
import type { Evidence, Event } from "./types";

export const PRIORITIES: Record<string, string> = {
  LOW: "일반 검토",
  MEDIUM: "추가 확인",
  HIGH: "우선 검토",
  INSUFFICIENT: "자료 부족",
};
export const DOCUMENT_TITLES: Record<string, string> = {
  "ofac-guidance": "가상자산 업계의 제재 준수 지침",
  "fincen-advisory": "가상자산 불법 이용 유형과 의심거래 확인 지표",
  "fatf-red-flags": "가상자산 자금세탁·테러자금조달 위험 지표",
};

export function EvidenceReading({
  evidence: e,
  events,
}: {
  evidence: Evidence;
  events: Event[];
}) {
  const uses = events.filter(
    (event) => event.kind === "routing" && event.evidence_ids?.includes(e.id),
  );
  const uniqueUses = [
    ...new Map(
      uses.map((event) => [
        `${event.action}:${event.target_address || ""}:${event.message}`,
        event,
      ]),
    ).values(),
  ];
  return (
    <div className="korean-evidence">
      <div className="meaning-block">
        <span className="meaning-label">핵심 내용</span>
        <p>
          {e.summary_ko ||
            "이 구간의 한국어 요약은 아직 준비되지 않았습니다. 아래 영어 원문에서 내용을 확인할 수 있습니다."}
        </p>
      </div>
      {uniqueUses.length > 0 && (
        <div className="meaning-usage">
          <span className="meaning-label">
            <GitBranch size={13} />
            이번 조사에서의 활용
          </span>
          {uniqueUses.map((event) => (
            <div key={event.seq}>
              <strong>
                {event.action === "expand"
                  ? "상대방 거래 추가 조회"
                  : event.action === "rewrite"
                    ? "근거 보완을 위한 재검색"
                    : "조사 결과 정리·검토 인계"}
              </strong>
              <p>{event.message}</p>
            </div>
          ))}
        </div>
      )}
      <span className="translation-label">
        {e.summary_label || "한국어 요약 미제공"}
      </span>
      <details className="source-disclosure">
        <summary>영어 원문 · 출처 대조</summary>
        <p className="source-original-title" lang="en">
          {e.title}
        </p>
        <blockquote lang="en">{e.text}</blockquote>
        <span className="source-metadata">
          PDF {e.page}페이지 · {e.id}
          <br />
          {e.jurisdiction_ko || e.jurisdiction}
          <br />
          검색 유사도 {e.similarity} · 판단 신뢰도와 다릅니다.
        </span>
      </details>
    </div>
  );
}
