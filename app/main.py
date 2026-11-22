"""SafeFind 웹 콘솔의 FastAPI 앱.

/api에서 JSON API를 제공한다. 서버 시작 시 console/dist가 있으면 빌드된 웹 콘솔도 제공한다.
실행 방법과 워커 설정은 README와 ARCHITECTURE 12절을 참조한다.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import cases, documents, embedding_space, graph_structure, public_regions, test_results
from app.api.case_store import case_store
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    case_store()  # 요청을 받기 전에 사례 저장소를 초기화한다.
    yield


class ConsoleFiles(StaticFiles):
    """웹 콘솔의 화면 주소를 직접 열면 index.html을 반환한다.

    존재하지 않는 API와 정적 파일 요청에는 404를 반환한다.
    """

    async def get_response(self, path: str, scope):
        # StaticFiles가 운영체제의 경로 구분자로 바꾼 경로를 URL 형식으로 정규화한다.
        route = path.replace("\\", "/")
        if route.split("/", 1)[0] == "api":
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            last_segment = route.rsplit("/", 1)[-1]
            if error.status_code != 404 or "." in last_segment:
                raise
            return await super().get_response("index.html", scope)


app = FastAPI(title="SafeFind AI", lifespan=lifespan)
for router in (
    cases.router, documents.router, embedding_space.router, graph_structure.router, public_regions.router, test_results.router,
):
    app.include_router(router, prefix="/api")

if settings.console_dist.is_dir():
    app.mount("/", ConsoleFiles(directory=settings.console_dist, html=True), name="console")
