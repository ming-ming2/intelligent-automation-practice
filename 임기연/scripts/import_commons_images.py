"""Find public-domain Commons images for Getty catalog items via Wikidata."""

import argparse
import json
import re
import subprocess
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from arttrace.catalog import Catalog
from arttrace.ledger import Ledger, normalize
from scripts.import_collection_images import MET, MET_API, MET_VERIFIED_OBJECTS, ROOT, fetch, import_image

WIKIDATA = "https://query.wikidata.org/sparql"
COMMONS = "https://commons.wikimedia.org/w/api.php"
COLLECTION_ALIASES = {
    "museum of fine arts boston": "museum of fine arts",
    "museum of fine arts boston ma": "museum of fine arts",
    "musee du louvre": "louvre museum",
    "louvre": "louvre museum",
    "sterling and francine clark art institute": "clark art institute",
    "fogg art museum harvard university": "fogg museum",
    "allen memorial art museum oberlin college": "allen memorial art museum",
}
OFFICIAL_SOURCE = {
    ("Saint Louis Art Museum", "134:1956"): "https://www.slam.org/collection/objects/1930/",
}


def chunks(values, size):
    for start in range(0, len(values), size):
        yield values[start:start + size]


def query_numbers(numbers, cache):
    values = " ".join(json.dumps(number, ensure_ascii=False) for number in numbers)
    query = f"""
    SELECT DISTINCT ?number ?item ?collection ?collectionName ?title ?image WHERE {{
      VALUES ?number {{ {values} }}
      ?inventory ps:P217 ?number .
      ?item p:P217 ?inventory ; wdt:P18 ?image ; wdt:P195 ?collection .
      ?collection rdfs:label ?collectionName .
      FILTER(LANG(?collectionName) = "en")
      FILTER(
        EXISTS {{ ?inventory pq:P195 ?collection }}
        || (NOT EXISTS {{ ?inventory pq:P195 ?qualifier }}
            && NOT EXISTS {{ ?item wdt:P195 ?other . FILTER(?other != ?collection) }})
      )
      OPTIONAL {{ ?item rdfs:label ?title . FILTER(LANG(?title) = "en") }}
    }}
    """
    path = cache / (sha256(query.encode()).hexdigest() + ".json")
    if not path.exists():
        data = fetch(WIKIDATA + "?" + urlencode({"format": "json", "query": query}), 5_000_000)
        json.loads(data)
        path.write_bytes(data)
    data = json.loads(path.read_bytes())
    return [{key: value["value"] for key, value in row.items()} for row in data["results"]["bindings"]]


def collection_name(name):
    name = normalize(name).removeprefix("the ")
    return COLLECTION_ALIASES.get(name, name)


def commons_files(filenames, cache):
    query = urlencode({
        "action": "query", "format": "json", "formatversion": 2,
        "redirects": 1, "titles": "|".join(filenames), "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 1280,
        "iiextmetadatafilter": "License|Copyrighted|Restrictions",
    })
    path = cache / (sha256(query.encode()).hexdigest() + ".json")
    response = json.loads(path.read_bytes() if path.exists() else fetch(COMMONS + "?" + query, 4_000_000))
    if "query" not in response:
        raise ValueError(response.get("error", response))
    if not path.exists():
        path.write_text(json.dumps(response), encoding="utf-8")
        sleep(1)
    return metadata_matches(response["query"])


def metadata_matches(batch):
    result = {}
    for page in batch["pages"]:
        title = page["title"].replace("_", " ")
        result[title] = None
        if not page.get("imageinfo"):
            continue
        image = page["imageinfo"][0]
        metadata = {key: field["value"] for key, field in image["extmetadata"].items()}
        license_name = {"pd": "Public Domain", "cc0": "CC0 1.0", "cc-zero": "CC0 1.0"}.get(
            metadata.get("License")
        )
        if license_name and metadata.get("Copyrighted") == "False" and not metadata.get("Restrictions"):
            result[title] = (image, license_name)
    for key in ("redirects", "normalized"):
        for alias in reversed(batch.get(key, [])):
            target = alias["to"].replace("_", " ")
            if target in result:
                result[alias["from"].replace("_", " ")] = result[target]
    return result


def image_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {"upload.wikimedia.org", "thumb.wikimedia.org"}:
        raise ValueError("Unexpected Wikimedia image host")
    return urlunsplit(parsed._replace(query="", fragment=""))


def match(catalog, rows):
    matches = defaultdict(dict)
    for row in rows:
        key = (collection_name(row["collectionName"]), row["number"])
        filename = "File:" + unquote(row["image"].rsplit("/", 1)[-1]).replace("_", " ")
        if re.search(r"[|#]", filename) or not re.search(r"\.(jpe?g|png|webp|tiff?)$", filename, re.I):
            continue
        matches[key].setdefault(row["item"], []).append((filename, row.get("title")))
    for entry in catalog.entries.values():
        if entry["id"] in catalog.with_images:
            continue
        candidates = matches[(collection_name(entry["institution"]), entry["accession"])]
        if len(candidates) == 1:
            item, images = next(iter(candidates.items()))
            yield entry, item.replace("http://", "https://"), sorted(set(images), key=lambda image: image[0])


def verified_files(entry, item, files, verified):
    for filename, title in files:
        if not verified.get(filename):
            continue
        image, license_name = verified[filename]
        old = entry.get("published", {})
        official = OFFICIAL_SOURCE.get((entry["institution"], entry["accession"]))
        if not official and not old.get("source_name"):
            official = old.get("source")
        info = {
            "title": old.get("title") or title or entry["title"],
            "artist": old.get("artist") or entry["artist"],
            "source": official or item,
            "image_source": image["descriptionurl"],
            "image_rights": license_name,
            "identity_source": item,
        }
        if not official:
            info["source_name"] = "Wikidata 작품 기록"
        yield info, image


def add_match(entry, item, files, verified, assets):
    for info, image in verified_files(entry, item, files, verified):
        try:
            download = {**info, "download": image_url(image.get("thumburl") or image["url"]),
                        "fallback": image_url(image["url"])}
            sleep(2)
            result = import_image((entry["institution"], entry["accession"], "commons-" + entry["id"], download), assets)
        except (URLError, TimeoutError, ValueError, subprocess.CalledProcessError) as exc:
            if isinstance(exc, HTTPError) and exc.code == 429:
                raise
            print(f"{entry['institution']} {entry['accession']}: {exc}", flush=True)
            continue
        return {**info, **result}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--cache", type=Path, default=Path(".arttrace/commons-queries"))
    parser.add_argument("--cached-only", action="store_true", help="Use existing identity lookups")
    parser.add_argument("--links-only", action="store_true", help="Publish verified links from the local cache")
    parser.add_argument("--met-only", action="store_true", help="Import verified Met objects only")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    metadata_cache = args.cache / "metadata"
    metadata_cache.mkdir(exist_ok=True)
    catalog = Catalog(Ledger(args.snapshot))
    manifest = ROOT / "collection_images.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    assets = ROOT / "web" / "artworks" / "collection"

    def write_manifest():
        staging = manifest.with_name(f".{uuid4().hex}.tmp")
        staging.write_text(json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        staging.replace(manifest)

    def save(entry, info):
        entries.setdefault(entry["institution"], {})[entry["accession"]] = info
        catalog.with_images.add(entry["id"])
        write_manifest()

    for entry in catalog.entries.values():
        number = entry["accession"]
        object_id = MET_VERIFIED_OBJECTS.get(number)
        if not args.links_only and entry["institution"] == MET and object_id and entry["id"] not in catalog.with_images:
            try:
                info = import_image((MET, number, f"met-{object_id}", f"{MET_API}/{object_id}"), assets)
            except (URLError, TimeoutError, ValueError, subprocess.CalledProcessError) as exc:
                print(f"Met {number}: {exc}", flush=True)
            else:
                if info:
                    save(entry, info)
                    print(f"Met {number}: added", flush=True)
    if args.met_only:
        return

    numbers = sorted({e["accession"] for e in catalog.entries.values() if e["id"] not in catalog.with_images})
    rows = []
    if args.cached_only or args.links_only:
        for path in args.cache.glob("*.json"):
            data = json.loads(path.read_bytes())
            rows.extend({key: value["value"] for key, value in row.items()} for row in data["results"]["bindings"])
    else:
        for index, batch in enumerate(chunks(numbers, 35), 1):
            try:
                rows.extend(query_numbers(batch, args.cache))
            except (URLError, TimeoutError, ValueError) as exc:
                print(f"Wikidata batch {index}: {exc}", flush=True)
    candidates = list(match(catalog, rows))
    print(f"{len(numbers)} unique numbers considered; {len(candidates)} identity matches", flush=True)
    filenames = sorted({filename for _, _, files in candidates for filename, _ in files})
    verified = {}
    for path in sorted(metadata_cache.glob("*.json"), key=lambda path: path.stat().st_mtime):
        verified.update(metadata_matches(json.loads(path.read_bytes())["query"]))
    for batch in (() if args.links_only else chunks([filename for filename in filenames if filename not in verified], 30)):
        try:
            verified.update(commons_files(batch, metadata_cache))
        except (URLError, TimeoutError, ValueError) as exc:
            print(f"Commons metadata batch: {exc}", flush=True)
            if isinstance(exc, HTTPError) and exc.code == 429:
                print(f"Metadata checks paused. Retry-After: {exc.headers.get('Retry-After')}", flush=True)
                break
    eligible = sum(any(verified.get(filename) for filename, _ in files) for _, _, files in candidates)
    print(f"{eligible} candidates have a confirmed public-domain or CC0 Commons file", flush=True)
    if args.links_only:
        for entry, item, files in candidates:
            match_result = next(verified_files(entry, item, files, verified), None)
            if match_result:
                entries.setdefault(entry["institution"], {})[entry["accession"]] = match_result[0]
        write_manifest()
        print(f"{eligible} verified file links saved", flush=True)
        return
    totals = defaultdict(int)
    for entry, item, files in candidates:
        for attempt in range(3):
            try:
                result = add_match(entry, item, files, verified, assets)
                break
            except HTTPError as exc:
                delay = exc.headers.get("Retry-After", "")
                if attempt == 2 or not delay.isdecimal() or int(delay) > 20:
                    print(f"Image downloads paused. Retry-After: {delay}", flush=True)
                    print(f"{sum(totals.values())} Commons images added: {dict(sorted(totals.items()))}", flush=True)
                    return
                sleep(int(delay) + 1)
        if result:
            save(entry, result)
            totals[entry["institution"]] += 1
    print(f"{sum(totals.values())} Commons images added: {dict(sorted(totals.items()))}", flush=True)


if __name__ == "__main__":
    main()
