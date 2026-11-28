"""Ingest and query immutable Getty Knoedler snapshots."""

import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from uuid import uuid4

SOURCE = "https://jpgt-or-prd-provenance-index-csv.s3.us-west-2.amazonaws.com/knoedler/knoedler.csv"
MAPPING_VERSION = 1

FIELDS = {
    "record_id": "PI Record No.",
    "book": "Stock Book No.",
    "stock": "Knoedler Number",
    "page": "Page Number",
    "row": "Row Number",
    "artist": "Artist Name 1",
    "authority": "Art. Authority 1",
    "title": "Title",
    "material": "Materials",
    "dimensions": "Dimensions",
    "transaction": "Transaction",
}


def normalize(value):
    ascii_letters = "".join(
        char for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    )
    return " ".join(re.findall(r"[^\W_]+", ascii_letters, flags=re.UNICODE))


def record_key(record):
    return ":".join(record[key] for key in ("record_id", "book", "page", "row"))


def archive_url(record):
    handle = record["raw"].get("Rosetta Handle", "").strip()
    match = re.fullmatch(r"https?://hdl\.handle\.net/10020/2012m54_fl([0-9]+)", handle, re.IGNORECASE)
    if not match:
        return None
    return f"https://hdl.handle.net/10020/2012m54_fl{match[1]}"


def ingest(csv_path: Path, directory: Path) -> str:
    with csv_path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    snapshot_id = f"{digest}-v{MAPPING_VERSION}"
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f"{snapshot_id}.sqlite"
    if output.exists():
        return snapshot_id

    staging = directory / f".{uuid4().hex}.sqlite"
    connection = sqlite3.connect(staging)
    try:
        with connection, csv_path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            missing = set(FIELDS.values()) - set(reader.fieldnames or ())
            if missing:
                raise ValueError(f"Missing Getty CSV headers: {', '.join(sorted(missing))}")
            connection.executescript("""
                CREATE TABLE source_record (
                    id TEXT PRIMARY KEY, stock_key TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX source_record_stock ON source_record (stock_key);
                CREATE VIRTUAL TABLE record_search USING fts5(
                    id UNINDEXED, title, artist, authority
                );
                CREATE TABLE metadata (payload TEXT NOT NULL);
            """)
            count = 0
            for raw in reader:
                if None in raw or any(value is None for value in raw.values()):
                    raise ValueError(f"Invalid Getty CSV row near line {reader.line_num}")
                record = {key: raw[column].strip() for key, column in FIELDS.items()}
                if not record["record_id"]:
                    raise ValueError(f"Missing record ID near line {reader.line_num}")
                connection.execute(
                    "INSERT INTO source_record VALUES (?, ?, ?)",
                    (record_key(record), normalize(record["stock"]), json.dumps(raw, ensure_ascii=False)),
                )
                connection.execute(
                    "INSERT INTO record_search VALUES (?, ?, ?, ?)",
                    (record_key(record), *(normalize(record[field]) for field in ("title", "artist", "authority"))),
                )
                count += 1
            if not count:
                raise ValueError("Getty CSV contains no records")
            connection.execute("INSERT INTO metadata VALUES (?)", (json.dumps({
                "snapshot_id": snapshot_id, "sha256": digest, "mapping_version": MAPPING_VERSION,
                "source": SOURCE, "license": "CC0 1.0", "records": count,
            }),))
        connection.close()
        staging.replace(output)
    finally:
        connection.close()
        staging.unlink(missing_ok=True)
    return snapshot_id


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        self.metadata = self._query("SELECT payload FROM metadata")[0]

    def _query(self, sql, args=()):
        connection = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            return [json.loads(row[0]) for row in connection.execute(sql, args)]
        finally:
            connection.close()

    def initialize_record(self, raw):
        fields = {key: raw[column].strip() for key, column in FIELDS.items()}
        return {**fields, "key": record_key(fields), "raw": raw}

    def record(self, record_id):
        rows = self._query("SELECT payload FROM source_record WHERE id = ?", (record_id,))
        return self.initialize_record(rows[0]) if rows else None

    def catalog_records(self):
        rows = self._query("""
            SELECT payload FROM source_record
            WHERE trim(json_extract(payload, '$."Present Loc Inst"')) <> ''
              AND trim(json_extract(payload, '$."Present Loc Acc"')) <> ''
            ORDER BY id
        """)
        return [self.initialize_record(row) for row in rows]

    def search_location(self, book, page, row="", limit=25):
        rows = self._query("""
            SELECT payload FROM source_record
            WHERE trim(json_extract(payload, '$."Stock Book No."')) = ?
              AND trim(json_extract(payload, '$."Page Number"')) = ?
              AND (? = '' OR trim(json_extract(payload, '$."Row Number"')) = ?)
            ORDER BY id LIMIT ?
        """, (book, page, row, row, limit))
        return [self.initialize_record(record) for record in rows]

    def search(self, title="", artist="", stock="", limit=20):
        if stock:
            rows = self._query(
                "SELECT payload FROM source_record WHERE stock_key = ? ORDER BY id LIMIT ?",
                (normalize(stock), limit),
            )
        else:
            terms = []
            for column, value in (("title", title), ("{artist authority}", artist)):
                tokens = normalize(value).split()
                if tokens:
                    terms.append(f'{column} : (' + " AND ".join(f'"{token}"' for token in tokens) + ")")
            if not terms:
                return []
            rows = self._query("""
                SELECT s.payload
                FROM record_search JOIN source_record AS s ON s.id = record_search.id
                WHERE record_search MATCH ?
                ORDER BY bm25(record_search, 0, 5, 1, 2), s.id LIMIT ?
            """, (" AND ".join(terms), limit))
        return [self.initialize_record(row) for row in rows]
