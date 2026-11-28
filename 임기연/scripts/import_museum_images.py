"""Add exact-accession images from the Cleveland, Minneapolis and Getty collections."""

import argparse
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from uuid import uuid4
from zipfile import ZipFile

from arttrace.catalog import Catalog
from arttrace.ledger import Ledger
from scripts.import_collection_images import ROOT, fetch, import_image

CLEVELAND = "Cleveland Museum of Art"
MIA = "Minneapolis Institute of Art"
GETTY = "J. Paul Getty Museum"
GETTY_OBJECTS = {"70.PA.16": "103RAG", "72.PA.18": "103RCM", "77.PA.87": "103RDB",
                 "84.PA.47": "103RFZ", "94.PB.1": "103RK0"}


def cleveland(accession):
    url = f"https://openaccess-api.clevelandart.org/api/artworks/{quote(accession, safe='')}"
    try:
        row = json.loads(fetch(url, 2_000_000))["data"]
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if row["accession_number"] != accession or row["share_license_status"] != "CC0":
        return None
    versions = row.get("images") or {}
    image = (versions.get("print") or versions.get("web") or {}).get("url", "")
    if urlsplit(image).netloc != "openaccess-cdn.clevelandart.org":
        return None
    return f"cleveland-{row['id']}", {
        "title": row["title"],
        "artist": "; ".join(person["description"] for person in row.get("creators", []) if person.get("description")),
        "source": f"https://www.clevelandart.org/art/{quote(accession, safe='')}",
        "image_source": image,
        "download": image,
        "fallback": (versions.get("web") or {}).get("url", ""),
    }


def mia_objects(path, numbers):
    candidates = defaultdict(dict)
    with ZipFile(path) as bundle:
        for filename in bundle.namelist():
            name = re.fullmatch(r"[^/]+/objects/\d+/(\d+)\.json", filename)
            if not name:
                continue
            try:
                row = json.loads(bundle.read(filename))
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("accession_number") in numbers:
                candidates[row["accession_number"]][name[1]] = row
    for accession, matches in candidates.items():
        if len(matches) != 1:
            continue
        identifier, row = next(iter(matches.items()))
        if row.get("image") != "valid" or row.get("rights_type") != "Public Domain" or row.get("restricted"):
            continue
        yield accession, identifier


def mia_artwork(accession, identifier):
    url = f"https://search.artsmia.org/id/{identifier}"
    row = json.loads(fetch(url, 2_000_000))
    if (row.get("accession_number") != accession or row.get("rights_type") != "Public Domain"
            or row.get("image") != "valid" or row.get("Rights_Image_Display") != "Full"):
        return None
    location = row.get("Cache_Location", "").replace("\\", "/")
    rendition = re.fullmatch(r"([a-zA-Z0-9_]+)\.jpg", row.get("Primary_RenditionNumber", ""))
    if not rendition or not re.fullmatch(r"\d+(?:/\d+)+", location):
        return None
    image = f"https://img.artsmia.org/web_objects_cache/{location}/{rendition[1]}"
    return f"mia-{identifier}", {
        "title": row["title"],
        "artist": row["artist"],
        "source": f"https://collections.artsmia.org/art/{identifier}/",
        "image_source": image + "_800.jpg",
        "download": image + "_full.jpg",
        "fallback": image + "_800.jpg",
        "image_rights": "Public Domain",
    }


def getty_artwork(accession, identifier):
    source = f"https://www.getty.edu/art/collection/object/{identifier}"
    page = fetch(source, 2_000_000).decode("utf-8")
    for data in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, flags=re.S):
        row = json.loads(data)
        license_url = row.get("license", "").removeprefix("https://").removeprefix("http://")
        if accession not in row.get("identifier", []) or license_url != "creativecommons.org/publicdomain/zero/1.0/":
            continue
        match = re.fullmatch(r"(https://media\.getty\.edu/iiif/image/[0-9a-f-]{36})/full/[^/]+/0/default\.jpg",
                             row.get("thumbnailUrl", ""))
        if match:
            image = match[1] + "/full/!1400,1400/0/default.jpg"
            return f"getty-{identifier}", {
                "title": row["name"],
                "artist": ", ".join(creator["name"] for creator in row.get("creator", []) if creator.get("name")),
                "source": source, "image_source": image, "download": image,
            }
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--mia-zip", type=Path)
    args = parser.parse_args()
    catalog = Catalog(Ledger(args.snapshot))
    manifest = ROOT / "collection_images.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    assets = ROOT / "web" / "artworks" / "collection"
    mia_numbers = {item["accession"] for item in catalog.entries.values()
                   if item["institution"] == MIA and item["id"] not in catalog.with_images}
    mia = dict(mia_objects(args.mia_zip, mia_numbers)) if args.mia_zip else {}
    counts = Counter()
    for item in catalog.entries.values():
        institution, accession = item["institution"], item["accession"]
        if item["id"] in catalog.with_images:
            continue
        try:
            if institution == CLEVELAND:
                candidate = cleveland(accession)
            elif institution == MIA and accession in mia:
                candidate = mia_artwork(accession, mia[accession])
            elif institution == GETTY and accession in GETTY_OBJECTS:
                candidate = getty_artwork(accession, GETTY_OBJECTS[accession])
            else:
                continue
            if candidate is None:
                continue
            name, info = candidate
            result = import_image((institution, accession, name, info), assets)
        except (URLError, TimeoutError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"{institution} {accession}: {exc}", flush=True)
            continue
        entries.setdefault(institution, {})[accession] = result
        counts[institution] += 1
    temporary = manifest.with_name(f".{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(manifest)
    print(dict(counts), flush=True)


if __name__ == "__main__":
    main()
