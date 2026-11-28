"""Index artwork identities explicitly recorded in the Getty snapshot."""

import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from .ledger import archive_url, normalize


CHICAGO = "The Art Institute of Chicago"
PAGE_SIZE = 24


class Catalog:
    def __init__(self, ledger):
        chicago = json.loads(Path(__file__).with_name("chicago_catalog.json").read_text(encoding="utf-8"))
        collection = json.loads(Path(__file__).with_name("collection_images.json").read_text(encoding="utf-8"))
        entries = defaultdict(list)
        for record in ledger.catalog_records():
            raw = record["raw"]
            identity = (raw["Present Loc Inst"].strip(), raw["Present Loc Acc"].strip())
            entries[identity].append({
                **{field: record[field] for field in (
                    "key", "record_id", "title", "artist", "authority", "stock", "book", "page", "row",
                )},
                "archive_url": archive_url(record),
            })
        self.entries = {}
        self.terms = {}
        self.with_images = set()
        for (institution, accession), records in entries.items():
            identifier = sha256(f"{institution}\0{accession}".encode()).hexdigest()[:24]
            display = next((record for record in records if record["title"]), records[0])
            self.entries[identifier] = {
                "id": identifier, "institution": institution, "accession": accession,
                "title": display["title"], "artist": display["artist"], "records": records,
            }
            published = collection.get(institution, {}).get(accession)
            if not published and institution == CHICAGO and accession in chicago:
                artwork = chicago[accession]
                published = {
                    "title": artwork["title"], "artist": artwork["artist_title"],
                    "source": f"https://www.artic.edu/artworks/{artwork['id']}",
                }
                if "image_source" in artwork:
                    base = f"/artworks/chicago-{accession}"
                    published.update(image=base + "-thumb.jpg", full_image=base + ".jpg",
                                     image_source=artwork["image_source"])
            if published:
                self.entries[identifier]["published"] = published
                if published.get("image"):
                    self.with_images.add(identifier)
            self.terms[identifier] = [
                set(normalize(" ".join((institution, accession, record["title"], record["artist"],
                                        record["authority"], record["stock"], record["record_id"]))).split())
                for record in records
            ]
            if published:
                text = " ".join((published["title"], published["artist"] or "", institution, accession))
                self.terms[identifier].append(set(normalize(text).split()))
        self.ordered = sorted(self.entries.values(), key=lambda item: (
            not self.display_title(item), normalize(self.display_title(item)), item["institution"], item["accession"],
        ))
        self.institutions = sorted({entry["institution"] for entry in self.ordered})

    @staticmethod
    def display_title(item):
        return item.get("published", {}).get("title") or item["title"]

    def matching(self, query, institution, image_only, source_links=False):
        terms = set(normalize(query).split())
        return [
            item for item in self.ordered
            if (not institution or item["institution"] == institution)
            and (not image_only or item["id"] in self.with_images)
            and (not source_links or (
                item["id"] not in self.with_images and item.get("published", {}).get("image_source")
            ))
            and (not terms or any(terms <= fields for fields in self.terms[item["id"]]))
        ]

    def browse(self, identifier, query, institution, image_only, source_links=False):
        matches = self.matching(query, institution, image_only, source_links)
        index = next((i for i, item in enumerate(matches) if item["id"] == identifier), None)
        if index is None:
            return None

        def neighbor(offset):
            if not 0 <= offset < len(matches):
                return None
            item = matches[offset]
            return {"id": item["id"], "title": self.display_title(item), "page": offset // PAGE_SIZE + 1}

        return {
            "position": index + 1, "total": len(matches), "page": index // PAGE_SIZE + 1,
            "previous": neighbor(index - 1), "next": neighbor(index + 1),
        }

    def search(self, query, institution, page, image_only=False, page_size=PAGE_SIZE, source_links=False):
        matches = self.matching(query, institution, image_only, source_links)
        page = min(page, max(1, (len(matches) + page_size - 1) // page_size))
        start = (page - 1) * page_size
        return {
            "items": [
                {**{key: value for key, value in entry.items() if key != "records"},
                 "record_count": len(entry["records"])}
                for entry in matches[start:start + page_size]
            ],
            "total": len(matches), "page": page, "page_size": page_size,
            "institutions": self.institutions,
        }
