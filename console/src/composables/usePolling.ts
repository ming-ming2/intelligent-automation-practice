import { onBeforeUnmount } from 'vue'

/**
 * 화면이 살아 있는 동안 load를 부르고, load가 true를 돌려주면 intervalMs 뒤에 다시 부른다.
 *
 * refresh를 새로 부르면 그 전의 요청은 낡은 것이 된다. load는 응답을 반영하기 전에 isLatest()로
 * 확인해, 늦게 도착한 이전 응답(예: 다른 사례의 응답)이 화면을 덮지 않게 한다.
 * 화면을 떠난 뒤에 끝난 요청은 다음 조회를 예약하지 않는다.
 */
export function usePolling(load: (isLatest: () => boolean) => Promise<boolean>, intervalMs: number) {
  let timer: number | undefined
  let generation = 0
  let disposed = false

  async function refresh() {
    const mine = ++generation
    window.clearTimeout(timer)
    const isLatest = () => !disposed && mine === generation
    const again = await load(isLatest)
    if (again && isLatest()) timer = window.setTimeout(refresh, intervalMs)
  }

  onBeforeUnmount(() => {
    disposed = true
    window.clearTimeout(timer)
  })

  return { refresh }
}
