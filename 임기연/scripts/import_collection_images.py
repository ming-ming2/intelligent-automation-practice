"""Build the catalog's NGA and Met image index from public museum data."""

import argparse
import csv
import json
import re
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

NGA = "National Gallery of Art"
MET = "Metropolitan Museum of Art"
MET_API = "https://collectionapi.metmuseum.org/public/collection/v1/objects"
ROOT = Path(__file__).resolve().parents[1] / "arttrace"
FEATURED = {
    (NGA, "1937.1.98"): "george-iv.jpg",
    (MET, "87.15.130"): "prayer-in-the-mosque.jpg",
}
MET_ACCESSION_ALIASES = {"14.40.811.": "14.40.811"}
MET_VERIFIED_OBJECTS = {
    "14.40.811.": "435969",
    "40.40": "10080",
    "47.12": "435907",
}


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def accessions(path):
    result = {NGA: set(), MET: set()}
    for row in rows(path):
        institution = row["Present Loc Inst"].strip()
        accession = row["Present Loc Acc"].strip()
        if institution in result and accession:
            result[institution].add(accession)
    return result


def nga_candidates(args, catalog):
    objects = defaultdict(list)
    for row in rows(args.nga_objects):
        if row["accessionnum"] in catalog and row["accessioned"] == "1":
            objects[row["accessionnum"]].append(row)
    by_id = {items[0]["objectid"]: items[0] for items in objects.values() if len(items) == 1}
    images = defaultdict(list)
    for row in rows(args.nga_images):
        object_id = row["depictstmsobjectid"]
        if (object_id in by_id and row["viewtype"] == "primary" and row["openaccess"] == "1"
                and re.fullmatch(r"https://api\.nga\.gov/iiif/[0-9a-f-]{36}", row["iiifurl"])):
            images[object_id].append(row)
    for object_id, row in by_id.items():
        accession = row["accessionnum"]
        if object_id not in images:
            continue
        image = min(images[object_id], key=lambda item: (int(item["sequence"] or 0), item["uuid"]))
        base = image["iiifurl"]
        yield NGA, accession, f"nga-{object_id}", {
            "title": row["title"].strip("_"),
            "artist": row["attribution"],
            "source": f"https://www.nga.gov/collection/art-object-page.{object_id}.html",
            "image_source": base + "/full/!1400,1400/0/default.jpg",
            "download": base + "/full/!1400,1400/0/default.jpg",
        }


def met_candidates(path, catalog):
    source_numbers = {MET_ACCESSION_ALIASES.get(number, number): number for number in catalog}
    objects = defaultdict(set)
    for row in rows(path):
        accession = row["Object Number"]
        object_id = row["Object ID"]
        if accession in source_numbers and object_id.isdecimal():
            objects[source_numbers[accession]].add(object_id)
    for accession, ids in objects.items():
        object_id = MET_VERIFIED_OBJECTS.get(accession)
        if object_id is None and len(ids) == 1:
            object_id = next(iter(ids))
        if object_id in ids:
            yield MET, accession, f"met-{object_id}", f"{MET_API}/{object_id}"


def fetch(url, limit):
    request = Request(url, headers={"User-Agent": "ARTTRACE/0.1 (museum collection catalog)"})
    with urlopen(request, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Response exceeds {limit} bytes")
    return data


def met_object(url, accession):
    row = json.loads(fetch(url, 2_000_000))
    if row["accessionNumber"] != MET_ACCESSION_ALIASES.get(accession, accession) or row["isPublicDomain"] is not True:
        return None
    image = row["primaryImage"]
    parsed = urlparse(image)
    if parsed.scheme != "https" or parsed.netloc != "images.metmuseum.org":
        return None
    small = row.get("primaryImageSmall", "")
    return {
        "title": row["title"],
        "artist": row["artistDisplayName"],
        "source": f"https://www.metmuseum.org/art/collection/search/{row['objectID']}",
        "image_source": image,
        "download": image,
        "fallback": small if urlparse(small).netloc == parsed.netloc and small.startswith("https://") else "",
    }


def write_images(info, assets, name):
    with TemporaryDirectory(dir=assets.parent) as directory:
        staging = Path(directory)
        original = staging / "original.jpg"
        try:
            original.write_bytes(fetch(info["download"], 25_000_000))
        except (URLError, TimeoutError, ValueError) as exc:
            if not info.get("fallback") or isinstance(exc, HTTPError) and exc.code == 429:
                raise
            original.write_bytes(fetch(info["fallback"], 25_000_000))
        for filename, size in ((f"{name}.jpg", 1400), (f"{name}-thumb.jpg", 360)):
            subprocess.run([
                "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(original),
                "-vf", f"scale='min({size},iw)':'min({size},ih)':force_original_aspect_ratio=decrease",
                "-frames:v", "1", "-q:v", "3", str(staging / filename),
            ], check=True, capture_output=True)
        for image in staging.glob(f"{name}*.jpg"):
            target = assets / image.name
            temporary = assets / f".{uuid4().hex}.tmp"
            try:
                temporary.write_bytes(image.read_bytes())
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)


def import_image(candidate, assets):
    institution, accession, name, info = candidate
    if institution == MET and isinstance(info, str):
        info = met_object(info, accession)
        if info is None:
            return None
    featured = FEATURED.get((institution, accession))
    if featured:
        image = full_image = f"/artworks/{featured}"
    else:
        write_images(info, assets, name)
        image = f"/artworks/collection/{name}-thumb.jpg"
        full_image = f"/artworks/collection/{name}.jpg"
    return {
        **{key: info[key] for key in ("title", "artist", "source", "image_source")},
        "image": image,
        "full_image": full_image,
        "image_rights": info.get("image_rights", "CC0 1.0"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("getty", "nga_objects", "nga_images", "met_objects"):
        parser.add_argument(name, metavar=name.replace("_", "-"), type=Path)
    args = parser.parse_args()
    assets = ROOT / "web" / "artworks" / "collection"
    assets.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "collection_images.json"
    entries = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    catalog = accessions(args.getty)
    candidates = [*nga_candidates(args, catalog[NGA]), *met_candidates(args.met_objects, catalog[MET])]
    outcomes = Counter()
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [(candidate[:2], pool.submit(import_image, candidate, assets)) for candidate in candidates]
        for (institution, accession), job in jobs:
            try:
                item = job.result()
            except HTTPError as exc:
                outcomes[institution, f"HTTP {exc.code}"] += 1
                print(f"{institution} {accession}: HTTP {exc.code}", flush=True)
                continue
            except (URLError, TimeoutError, ValueError, subprocess.CalledProcessError) as exc:
                outcomes[institution, "failed"] += 1
                print(f"{institution} {accession}: {exc}", flush=True)
                continue
            if item:
                entries.setdefault(institution, {})[accession] = item
                outcomes[institution, "connected"] += 1
            else:
                outcomes[institution, "no eligible image"] += 1
    staging = manifest.with_suffix(".tmp")
    staging.write_text(json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    staging.replace(manifest)
    for institution, numbers in catalog.items():
        print(f"{institution}: {len(numbers)} catalog items")
        print({status: count for (name, status), count in outcomes.items() if name == institution})


if __name__ == "__main__":
    main()
