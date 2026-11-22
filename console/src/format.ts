/** 「제9조 (삭제), 제10조(신고 접수)」 → 「제10조(신고 접수)」. 발췌문에 포함된 삭제된 조는 보이지 않는다. */
export function activeArticles(section: string): string {
  return section
    .split(', ')
    .filter((heading) => heading && !heading.includes('(삭제)'))
    .join(', ')
}

/** 「제9조 (삭제), 제10조(신고 접수)」 → 「제10조」. 근거 칩에는 조 번호만 보인다. */
export function articleNumbers(section: string): string {
  return activeArticles(section)
    .split(', ')
    .map((heading) => heading.match(/^제\d+조(의\d+)?/)?.[0] ?? heading)
    .join('·')
}

export function emergencyNotice(text: string): string {
  return text.replace(/\s*이 안내는 분석 결과를 기다리지 않고 먼저 제공합니다\.$/, '')
}

/** 백엔드가 주는 시각(초 단위 ISO, 서버 지역 시각)을 「2026-11-21 22:20:55」로 보인다. */
export function formatTime(iso?: string | null): string {
  if (!iso) return '-'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  const pad = (value: number) => String(value).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  )
}
