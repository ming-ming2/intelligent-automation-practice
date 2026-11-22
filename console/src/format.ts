/** 발췌문에 기록된 조문 제목 중 삭제된 조를 표시에서 제외한다. */
export function activeArticles(section: string): string {
  return section
    .split(', ')
    .filter((heading) => heading && !heading.includes('(삭제)'))
    .join(', ')
}

/** 근거 칩에 표시할 조문 번호를 추출한다. */
export function articleNumbers(section: string): string {
  return activeArticles(section)
    .split(', ')
    .map((heading) => heading.match(/^제\d+조(의\d+)?/)?.[0] ?? heading)
    .join('·')
}

export function emergencyNotice(text: string): string {
  return text.replace(/\s*이 안내는 분석 결과를 기다리지 않고 먼저 제공합니다\.$/, '')
}

/** ISO 시각을 브라우저의 지역 시각으로 표시한다. */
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
