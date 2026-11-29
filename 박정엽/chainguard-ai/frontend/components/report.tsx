"use client";
import {
  Download,
  Printer,
  FileCheck2,
  ExternalLink,
  MessageSquareText,
} from "lucide-react";
import type { Case } from "./types";
import { EvidenceReading, PRIORITIES } from "./evidence-reading";
export function ReportView({ item }: { item: Case }) {
  const report = item.report;
  if (!report)
    return (
      <div className="empty">
        <FileCheck2 size={36} />
        <h3>조사 결과가 보고서로 연결됩니다</h3>
        <p>거래 조사와 근거 확인이 끝나면 초안이 생성됩니다.</p>
      </div>
    );
  return (
    <article className="report-document">
      <div className="report-tools">
        <span
          className={`badge ${report.stage === "FINAL" ? "green" : "amber"}`}
        >
          {report.stage === "FINAL"
            ? "최종 보고서"
            : report.stage === "DEFERRED"
              ? "판단 보류"
              : "검토 전 초안"}{" "}
          · v{report.version}
        </span>
        <div className="row">
          <a
            className="button ghost small"
            href={`/api/cases/${item.id}/report`}
            download
          >
            <Download size={15} />
            JSON
          </a>
          <button className="button ghost small" onClick={() => window.print()}>
            <Printer size={15} />
            인쇄 / PDF
          </button>
        </div>
      </div>
      <div className="report-letterhead">
        <span>CHAINGUARD AI / INVESTIGATION REPORT</span>
        <h2>가상자산 사전 조사 보고서</h2>
        <p>
          CASE {item.id.toUpperCase()} ·{" "}
          {new Date(item.created_at).toLocaleDateString("ko-KR")}
        </p>
      </div>
      <section>
        <h3>조사 개요</h3>
        <dl className="report-meta">
          <dt>조사명</dt>
          <dd>{item.request.title}</dd>
          <dt>대상 주소</dt>
          <dd className="mono break">{item.request.address}</dd>
          <dt>조회 범위</dt>
          <dd>
            블록 {item.request.start_block.toLocaleString()} –{" "}
            {item.request.end_block.toLocaleString()}
          </dd>
          <dt>조사 사유</dt>
          <dd>{item.request.reason}</dd>
          <dt>검토 우선순위</dt>
          <dd>
            <span
              className={`badge ${report.priority === "HIGH" ? "red" : "neutral"}`}
            >
              {PRIORITIES[report.priority] || report.priority}
            </span>{" "}
            <span className="muted">프로젝트 자체 검토 기준</span>
          </dd>
        </dl>
      </section>
      <section>
        <h3>조사 요약 · 시스템 해석</h3>
        <p className="report-summary">{report.summary}</p>
        <p className="tiny muted">생성 방식: {report.engine}</p>
      </section>
      <section>
        <h3>확인된 거래 사실</h3>
        <div className="report-facts">
          <div>
            <span>조회 거래</span>
            <strong>{report.facts.transaction_count}건</strong>
          </div>
          <div>
            <span>성공한 자산 전송</span>
            <strong>{report.facts.successful_value_transfers}건</strong>
          </div>
          <div>
            <span>관측 상대방</span>
            <strong>{report.facts.counterparty_count}개</strong>
          </div>
          <div>
            <span>목록 일치</span>
            <strong>{report.sanctions_matches.length}개</strong>
          </div>
        </div>
        <p className="tiny muted">
          실패한 거래와 전송 금액 0인 호출은 자산 전송 합계에서 제외했습니다.
        </p>
        {report.sanctions_matches.map((m) => (
          <div className="notice amber-notice" key={m.address}>
            <strong>
              공식 OFAC 목록{" "}
              {m.match_type === "direct" ? "직접 일치" : "관측 관계 주소 일치"}
            </strong>
            <span className="mono break">{m.address}</span>
            <a href={m.source_url} target="_blank" rel="noreferrer">
              목록 출처 · entry {m.entry_id} <ExternalLink size={12} />
            </a>
          </div>
        ))}
      </section>
      <section>
        <h3>검색된 공식 문서 근거</h3>
        {report.evidence.length ? (
          report.evidence.map((e, i) => (
            <div className="report-citation" key={e.id}>
              <div className="row between">
                <strong>
                  [{i + 1}] {e.organization} · PDF {e.page}페이지
                </strong>
                <a
                  href={`${e.source_url}#page=${e.page}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <ExternalLink size={14} />
                  <span className="sr-only">{e.title_ko || e.title} 원문</span>
                </a>
              </div>
              <p>{e.title_ko || e.title}</p>
              <EvidenceReading evidence={e} events={item.events} />
            </div>
          ))
        ) : (
          <p>관련 근거 미확보. 근거가 없는 규제 판단을 작성하지 않았습니다.</p>
        )}
      </section>
      {!!report.expansions.length && (
        <section>
          <h3>문서 근거에 따른 추가 조사</h3>
          {report.expansions.map((x) => (
            <div className="expansion" key={x.address}>
              <strong className="mono break">{x.address}</strong>
              <p>{x.reason}</p>
              <p>
                결과:{" "}
                {x.status === "collected"
                  ? `거래 ${x.transactions.length}건 조회`
                  : x.error}
              </p>
              <span className="tiny muted">
                행동 근거: {x.evidence_ids.join(", ")}
              </span>
            </div>
          ))}
        </section>
      )}
      <section>
        <h3>미확인 정보 및 한계</h3>
        <ul className="clean-list">
          {report.missing_information.map((x) => (
            <li key={x}>{x}</li>
          ))}
          {report.limitations.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      </section>
      <section>
        <h3>담당자 검토 기록</h3>
        {report.review_history.length ? (
          report.review_history.map((r, i) => (
            <div className="review-record" key={i}>
              <MessageSquareText size={17} />
              <div>
                <strong>
                  {r.reviewer} ·{" "}
                  {r.decision === "approve"
                    ? "검토 완료"
                    : r.decision === "investigate"
                      ? "추가 조사 요청"
                      : "판단 보류"}
                </strong>
                <p>{r.comment}</p>
                <span className="tiny muted">
                  {new Date(r.at).toLocaleString("ko-KR")} ·{" "}
                  {r.evidence_status === "document_checked"
                    ? "검토자 증빙 확인 표시"
                    : "제공 설명 · 증빙 미검증"}
                </span>
              </div>
            </div>
          ))
        ) : (
          <p className="muted">담당자 검토 대기 중입니다.</p>
        )}
      </section>
      <footer>
        학술 데모 · 담당자 검토 지원용 · 금융당국 제출용 공식 문서가 아닙니다.
      </footer>
    </article>
  );
}
