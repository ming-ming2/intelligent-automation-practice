"""Download official documents, current sanctions, and bounded public-chain snapshots.

No fabricated transactions or agency documents. Raw files stay local/ignored.
Run from repo root: .venv/bin/python scripts/collect_data.py
"""
import hashlib
import csv
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "data/snapshots"
DOCS = [
    ("fatf-red-flags", "Virtual Assets Red Flag Indicators", "FATF", "International guidance", "2020-09-14", "https://www.fatf-gafi.org/content/dam/fatf-gafi/reports/Virtual-Assets-Red-Flag-Indicators.pdf"),
    ("ofac-guidance", "Sanctions Compliance Guidance for the Virtual Currency Industry", "OFAC", "US reference", "2021-10-15", "https://ofac.treasury.gov/media/913571/download"),
    ("fincen-advisory", "FIN-2019-A003: Illicit Activity Involving Convertible Virtual Currency", "FinCEN", "US reference", "2019-05-09", "https://www.fincen.gov/system/files/advisory/2019-05-10/FinCEN%20Advisory%20CVC%20FINAL%20508.pdf"),
]


def download(url, path):
    if path.exists():
        return path.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": "ChainGuard-Academic-Demo/0.1"})
    with urllib.request.urlopen(req, timeout=90) as response:
        data = response.read()
    path.write_bytes(data)
    return data


def write(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2))


def collected(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()


def write_manifest():
    rows = []
    for path in sorted(OUT.glob("*.json")):
        data = json.loads(path.read_text())
        if path.name == "documents.json":
            continue
        if isinstance(data, list):
            for doc in data:
                rows.append({"name": doc["id"], "file": str(path.relative_to(ROOT)), "source_url": doc["source_url"],
                             "type": "real_official_document" if doc["status"] == "ok" else "collection_failed",
                             "collected_at": doc.get("collected_at", ""), "sha256": doc.get("sha256", ""), "role": "RAG guidance",
                             "preprocessing": "page extraction, 340-word chunks / 60-word overlap" if doc["status"] == "ok" else doc.get("error", ""),
                             "limit": "International/US reference; no Korean legal obligation inferred"})
        elif "source_url" in data:
            is_sanctions = path.stem == "sanctions"
            rows.append({"name": path.stem, "file": str(path.relative_to(ROOT)), "source_url": data["source_url"],
                         "type": "real_sanctions" if is_sanctions else "real_blockchain_snapshot", "collected_at": data.get("collected_at", ""),
                         "sha256": data.get("raw_sha256", data.get("sha256", "")), "role": "exact address screening" if is_sanctions else "transaction observations / counterparties",
                         "preprocessing": "ETH addresses only; identity labels excluded" if is_sanctions else "normal transactions; lowercase addresses; integer values preserved", "limit": data.get("scope", "")})
    with (ROOT / "data/data_manifest.csv").open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, fieldnames=["name", "file", "source_url", "type", "collected_at", "sha256", "role", "preprocessing", "limit"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def collect_documents():
    from pypdf import PdfReader
    chunks, manifest = [], []
    for doc_id, title, org, jurisdiction, published, url in DOCS:
        path = RAW / f"{doc_id}.pdf"
        try:
            blob = download(url, path)
            pages = PdfReader(path).pages
            digest = hashlib.sha256(blob).hexdigest()
            for number, page in enumerate(pages, 1):
                text = re.sub(r"\s+", " ", page.extract_text() or "").strip()
                words = text.split()
                for offset in range(0, len(words), 280):
                    part = " ".join(words[offset:offset + 340])
                    if len(part) < 100:
                        continue
                    chunks.append({"id": f"{doc_id}-p{number}-{offset}", "text": part,
                                   "document_id": doc_id, "title": title, "organization": org,
                                   "jurisdiction": jurisdiction, "publication_date": published,
                                   "page": number, "source_url": url, "content_hash": digest})
            manifest.append({"id": doc_id, "title": title, "organization": org, "source_url": url,
                             "publication_date": published, "pages": len(pages), "sha256": digest,
                             "collected_at": collected(path), "kind": "real_official_document", "status": "ok"})
            print(f"Document {doc_id}: {len(pages)} pages", flush=True)
        except Exception as exc:
            manifest.append({"id": doc_id, "source_url": url, "status": "failed", "error": str(exc)})
            print(f"FAILED {doc_id}: {exc}", flush=True)
    if chunks:
        write("documents.json", chunks)
    write("document_manifest.json", manifest)


def collect_sanctions():
    url = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.XML"
    blob = download(url, RAW / "sdn.xml")
    root = ET.fromstring(blob)
    ns = {"s": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    prefix = "s:" if ns else ""
    entries = []
    for entry in root.findall(f"{prefix}sdnEntry", ns):
        for identity in entry.findall(f".//{prefix}id", ns):
            kind = identity.findtext(f"{prefix}idType", "", ns)
            address = identity.findtext(f"{prefix}idNumber", "", ns)
            if "Digital Currency Address" in kind and "ETH" in kind and re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
                entries.append({"address": address.lower(), "currency": "ETH",
                                "entry_id": entry.findtext(f"{prefix}uid", "", ns),
                                "programs": [p.text for p in entry.findall(f".//{prefix}program", ns)],
                                "source_url": url})
    if not entries:
        raise RuntimeError("No ETH addresses parsed; verify SDN schema")
    result = {"source_url": url, "collected_at": collected(RAW / "sdn.xml"), "sha256": hashlib.sha256(blob).hexdigest(),
              "entries": entries, "scope": "current SDN ETH addresses; no historical designation reconstruction"}
    write("sanctions.json", result)
    print(f"Sanctions: {len(entries)} ETH addresses", flush=True)
    return entries


def collect_address(address, stem):
    url = f"https://eth.blockscout.com/api/v2/addresses/{address}/transactions"
    path = RAW / f"{stem}.json"
    blob = download(url, path)
    payload = json.loads(blob)
    rows = []
    for tx in payload.get("items", []):
        rows.append({"hash": tx["hash"], "block": tx["block_number"], "timestamp": tx["timestamp"],
                     "from": (tx.get("from") or {}).get("hash", "").lower(),
                     "to": (tx.get("to") or {}).get("hash", "").lower(),
                     "value_wei": str(tx.get("value", "0")), "asset": "ETH",
                     "success": tx.get("status") == "ok" or tx.get("result") == "success"})
    result = {"address": address.lower(), "source_url": url, "collected_at": collected(path),
              "raw_sha256": hashlib.sha256(blob).hexdigest(), "transactions": rows,
              "complete": not bool(payload.get("next_page_params")),
              "scope": "Blockscout first page, normal transactions only; no internal/token transfers",
              "start_block": min((r["block"] for r in rows), default=0),
              "end_block": max((r["block"] for r in rows), default=0)}
    write(f"{stem}.json", result)
    print(f"Transactions {stem}: {len(rows)}", flush=True)
    return result


if __name__ == "__main__":
    NOW = datetime.now(timezone.utc).isoformat()
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    collect_documents()
    try:
        sanctions = collect_sanctions()
    except Exception as exc:
        print(f"Sanctions collection failed: {exc}", flush=True)
        sanctions = []
    # Public reference address: no identity labels and no allegation of suspicious activity.
    public = collect_address("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045", "public-reference")
    counts = Counter()
    for tx in public["transactions"]:
        if not tx["success"] or int(tx["value_wei"]) <= 0:
            continue
        other = tx["to"] if tx["from"] == public["address"] else tx["from"]
        if other and other != public["address"]:
            counts[other] += 1
    for i, (address, _) in enumerate(counts.most_common(2)):
        time.sleep(1)
        try:
            collect_address(address, f"value-counterparty-{i + 1}")
        except Exception as exc:
            print(f"Counterparty failed: {exc}", flush=True)
    if sanctions:
        try:
            collect_address(sanctions[0]["address"], "sanctions-reference")
        except Exception as exc:
            print(f"Sanction address transactions failed: {exc}", flush=True)
    write_manifest()
