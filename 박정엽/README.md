# 박정엽 · ChainGuard AI

가상자산 의심거래의 사전 조사와 보고서 작성을 지원하는 Agentic RAG·LangGraph 기반 학술 데모입니다.

**조사 접수 → 실제 거래·공식 지침 검색 → 조건부 추가 조사 → 보고서 초안 → 담당자 검토·재개 → 최종 보고서** 흐름을 구현했습니다.

- [프로젝트 코드 및 실행 방법](./chainguard-ai/README.md)
- [구조와 기업 업무 가치](./chainguard-ai/docs/architecture.md)
- [데이터 설명](./chainguard-ai/docs/data-description.md)
- [테스트 결과](./chainguard-ai/docs/test-results.md)
- [5~7분 시연 순서](./chainguard-ai/docs/demo-script.md)

현재 검증한 기본 실행은 실제 공개 데이터·공식 문서와 로컬 규칙·어휘 검색을 사용합니다. OpenAI 기반 LLM 경로는 연결 코드가 구현되어 있으며, 실제 API 키를 사용한 추가 검증이 필요합니다.
