import json
import re
from decimal import Decimal
from collections import Counter
from datetime import datetime
import httpx
from .config import SNAPSHOTS, ETHERSCAN_KEY


class DataUnavailable(ValueError):
    pass


class Blockchain:
    def __init__(self, snapshots=SNAPSHOTS):
        self.snapshots = snapshots

    def fetch(self, address, start, end, mode):
        if mode == "snapshot":
            for path in self.snapshots.glob("*.json"):
                data = json.loads(path.read_text())
                if isinstance(data, dict) and data.get("address", "").lower() == address.lower() and "transactions" in data:
                    rows = [t for t in data["transactions"] if start <= t["block"] <= end]
                    return {**data, "transactions": rows, "mode": "real_api_snapshot", "requested_start": start, "requested_end": end}
            raise DataUnavailable("이 주소의 실제 스냅샷이 없습니다. 준비된 주소를 선택하거나 Etherscan 키를 설정해 실시간 조회하세요.")
        if not ETHERSCAN_KEY:
            raise DataUnavailable("실시간 조회에는 ETHERSCAN_API_KEY가 필요합니다. 실패를 거래 없음으로 처리하지 않습니다.")
        rows, complete = [], False
        with httpx.Client(timeout=30) as client:
            for page in range(1, 4):
                response = client.get("https://api.etherscan.io/v2/api", params={"chainid": "1", "module": "account", "action": "txlist", "address": address, "startblock": start, "endblock": end, "page": page, "offset": 100, "sort": "asc", "apikey": ETHERSCAN_KEY})
                response.raise_for_status()
                payload = response.json()
                if payload.get("status") == "0" and payload.get("message") == "No transactions found" and payload.get("result") == []:
                    complete = True
                    break
                if payload.get("status") != "1" or not isinstance(payload.get("result"), list):
                    raise DataUnavailable("Etherscan이 정상 거래 목록을 반환하지 않았습니다. API 한도·키·서비스 상태를 확인하세요.")
                batch = payload["result"]
                for tx in batch:
                    rows.append({"hash": tx["hash"], "block": int(tx["blockNumber"]), "timestamp": datetime.fromtimestamp(int(tx["timeStamp"])).isoformat(),
                                 "from": tx["from"].lower(), "to": tx["to"].lower(), "value_wei": tx["value"], "asset": "ETH", "success": tx.get("isError") == "0"})
                if len(batch) < 100:
                    complete = True
                    break
        return {"address": address, "transactions": list({t["hash"]: t for t in rows}.values()), "complete": complete, "mode": "live_etherscan", "source_url": f"https://etherscan.io/address/{address}", "scope": "ETH normal transactions, maximum 3 pages / 300 records; internal and ERC-20 excluded", "api_calls": page}

    def sanctions(self):
        path = self.snapshots / "sanctions.json"
        return json.loads(path.read_text()) if path.exists() else {"entries": [], "collected_at": None, "scope": "NOT AVAILABLE"}


def analyze(data, address):
    all_rows = data.get("transactions", [])
    rows = [t for t in all_rows if t.get("success") and int(t["value_wei"]) > 0]
    outgoing = [t for t in rows if t["from"] == address]
    incoming = [t for t in rows if t["to"] == address]
    counter = Counter(t["to"] if t["from"] == address else t["from"] for t in rows)
    counter.pop(address, None)
    repeated = [(a, n) for a, n in counter.most_common() if n >= 3]
    return {"transaction_count": len(all_rows), "successful_value_transfers": len(rows), "failed_count": sum(not t.get("success") for t in all_rows),
            "outgoing_count": len(outgoing), "incoming_count": len(incoming), "counterparty_count": len(counter),
            "sent_eth": str(sum((Decimal(t["value_wei"]) / Decimal(10**18) for t in outgoing), Decimal(0))),
            "received_eth": str(sum((Decimal(t["value_wei"]) / Decimal(10**18) for t in incoming), Decimal(0))),
            "counterparties": [{"address": a, "count": n} for a, n in counter.most_common(10)],
            "repeated_counterparties": [{"address": a, "count": n} for a, n in repeated],
            "complete": data.get("complete", False), "policy_note": "3+ transfers to/from one counterparty is a demo observation threshold, not a FATF rule or proof of crime."}
