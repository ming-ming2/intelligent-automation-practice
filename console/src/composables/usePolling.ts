import { onBeforeUnmount } from 'vue'

/**
 * load가 true를 반환하면 intervalMs 뒤에 다시 조회한다.
 *
 * refresh를 새로 호출하면 이전 응답은 무효가 된다. 응답을 반영하기 전에 isLatest()로 확인한다.
 * 화면을 벗어나면 후속 조회를 중단한다.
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
