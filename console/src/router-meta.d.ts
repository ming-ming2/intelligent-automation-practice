import 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    /** 상세 화면의 경로 표시에서 앞에 둘 목록 화면의 이름. */
    parent?: string
  }
}

export {}
