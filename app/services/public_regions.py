from collections import Counter
from hashlib import sha256
import json
import re
from typing import Literal

import httpx

from app.services.police_api import Safe182Client, Target, _now

RegionTarget = Literal["010", "060", "070"]
REGIONS = {
    "서울특별시": ("서울", "서울시"),
    "부산광역시": ("부산", "부산시"),
    "대구광역시": ("대구", "대구시"),
    "인천광역시": ("인천", "인천시"),
    "광주광역시": ("광주", "광주시"),
    "대전광역시": ("대전", "대전시"),
    "울산광역시": ("울산", "울산시"),
    "세종특별자치시": ("세종", "세종시"),
    "경기도": ("경기",),
    "강원특별자치도": ("강원", "강원도"),
    "충청북도": ("충북",),
    "충청남도": ("충남",),
    "전북특별자치도": ("전북", "전라북도"),
    "전라남도": ("전남",),
    "경상북도": ("경북",),
    "경상남도": ("경남",),
    "제주특별자치도": ("제주", "제주도", "제주시"),
}
REGION_ALIASES = {alias: name for name, aliases in REGIONS.items() for alias in (name, *aliases)}
TARGET_CODES = {"010": {"010"}, "060": {"060", "061", "062"}, "070": {"070"}}
PAGE_SIZE = 100
MAX_PAGES = 10


def count_regions(items, target: RegionTarget) -> Counter:
    counts: Counter = Counter()
    for item in items:
        if str(item.get("writngTrgetDscd") or "").zfill(3) not in TARGET_CODES[target]:
            continue
        address = str(item.get("occrAdres") or "").strip()
        first = re.split(r"[\s,]+", address, maxsplit=1)[0]
        counts[REGION_ALIASES.get(first, "미상")] += 1
    return counts


def live_counts(client: Safe182Client, source: Target, target: RegionTarget):
    conditions = {"writngTrgetDscds": target}
    if source == "ALERT":
        conditions["occrde"] = _now().strftime("%Y%m%d")

    counts: Counter = Counter()
    expected = None
    received = 0
    complete = False
    seen: set[bytes] = set()
    for page in range(1, MAX_PAGES + 1):
        try:
            body = client.fetch_page(source, conditions, row_size=PAGE_SIZE, page=page)
        except (httpx.HTTPError, ValueError):
            if page == 1:
                raise
            break
        items = body.get("list") or []
        try:
            reported = int(body["totalCount"])
        except (KeyError, TypeError, ValueError):
            reported = None
        if page == 1:
            expected = reported
        elif expected is not None and reported != expected:
            break

        page_keys = Counter(
            sha256(json.dumps(item, sort_keys=True).encode()).digest() for item in items
        )
        if seen.intersection(page_keys):
            # Overlapping pages cannot certify the totals. Keep only earlier verified pages.
            break
        seen.update(page_keys)
        received += len(items)
        counts.update(count_regions(items, target))
        if expected is not None and received >= expected:
            complete = received == expected and sum(counts.values()) == received
            break
        if not items or (expected is None and len(items) < PAGE_SIZE):
            break
    return counts, received, expected, complete
