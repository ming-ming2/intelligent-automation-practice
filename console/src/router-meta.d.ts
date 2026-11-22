import 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    /** 상세 화면의 경로에 표시할 상위 목록의 라우트 이름. */
    parent?: string
  }
}

export {}
