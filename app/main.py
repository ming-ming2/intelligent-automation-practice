"""SafeFind Console 백엔드.

실행: uvicorn app.main:app --host 127.0.0.1 --port 8000   (worker 하나, 인증 없음. ARCHITECTURE 12.1)
/api 아래는 JSON API이고, 나머지 경로는 console/dist(PC에서 빌드한 화면)를 제공한다.
dist는 서버 시작 시에만 확인하므로, dist를 배치한 뒤에는 서버를 다시 시작한다.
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
    case_store()  # 요청이 동시에 들어오기 전에 저장소를 하나만 만든다.
    yield


class ConsoleFiles(StaticFiles):
    """화면 주소(예: /cases/CASE-…)로 바로 들어와도 index.html을 돌려준다. 화면 이동은 브라우저가 맡는다.

    /api 아래와 확장자가 있는 정적 파일의 404는 그대로 404로 둔다. 화면 대신 HTML을 받으면
    호출한 쪽이 원인을 알기 어렵다.
    """

    async def get_response(self, path: str, scope):
        # StaticFiles normalizes URL paths with the platform's filesystem separator.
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
