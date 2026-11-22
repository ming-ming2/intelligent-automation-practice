from threading import Lock
from time import monotonic
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException

from app.config import settings
from app.services.police_api import Safe182Client, Target, _now, police_client
from app.services.public_regions import REGIONS, RegionTarget, count_regions, live_counts

router = APIRouter(tags=["public-regions"])
CACHE_SECONDS = 30 * 60
cached: dict[tuple[str, ...], tuple[float, dict[str, Any]]] = {}
cache_lock = Lock()


@router.get("/public-api/regions")
def regions(source: Target, target: RegionTarget):
    mock = settings.police_api_mode == "mock"
    key = (source, target, settings.police_api_mode, settings.police_api_mock_result)
    with cache_lock:
        previous = cached.get(key)
        if previous and monotonic() < previous[0]:
            return {**previous[1], "cached": True}
        try:
            if mock:
                result = police_client().lookup(source, {})
                if result["status"] == "FAILED":
                    raise ValueError("모의 조회 실패")
                counts = count_regions(result["items"], target)
                received = expected = sum(counts.values())
                complete = True
            else:
                client = Safe182Client(settings.safe182_esntl_id, settings.safe182_auth_key)
                counts, received, expected, complete = live_counts(client, source, target)
        except (httpx.HTTPError, ValueError) as error:
            raise HTTPException(status_code=502, detail="안전Dream 공개 목록 조회에 실패했습니다.") from error

        response = {
            "source": source, "target": target, "queried_at": _now().isoformat(timespec="seconds"),
            "total": sum(counts.values()), "regions": [{"name": name, "count": counts[name]} for name in REGIONS],
            "unknown": counts["미상"], "mock": mock, "complete": complete,
            "received": received, "reported_total": expected, "cached": False,
        }
        cached[key] = (monotonic() + CACHE_SECONDS, response)
        return response
