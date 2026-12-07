"""CLI helper to record manual USD income entries into data/ledger.json.

Example:
    python src/add_income.py --source apify --amount 15.5 --note "FDA API"
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TAIPEI_TZ = timezone(timedelta(hours=8))
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_PATH = PROJECT_ROOT / "data" / "ledger.json"

SOURCE_KEY_MAP = {
    "apify": "apify_usd",
    "whop": "whop_usd",
    "other": "other_usd",
}


def load_ledger(path: Path = LEDGER_PATH) -> dict[str, Any]:
    if not path.exists():
        return {
            "whop_usd": 0.0,
            "apify_usd": 0.0,
            "other_usd": 0.0,
            "entries": [],
        }
    with path.open("r", encoding="utf-8-sig") as f:
        data = json.load(f)
    data.setdefault("whop_usd", 0.0)
    data.setdefault("apify_usd", 0.0)
    data.setdefault("other_usd", 0.0)
    data.setdefault("entries", [])
    return data


def save_ledger(data: dict[str, Any], path: Path = LEDGER_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="手動記錄平台美金入帳至 data/ledger.json")
    parser.add_argument(
        "--source",
        required=True,
        choices=sorted(SOURCE_KEY_MAP.keys()),
        help="收益來源平台（apify / whop / other）",
    )
    parser.add_argument(
        "--amount",
        required=True,
        type=float,
        help="入帳美金金額（例如 15.5）",
    )
    parser.add_argument(
        "--note",
        default="",
        help="備註說明（例如 'FDA API'）",
    )
    args = parser.parse_args()

    if args.amount == 0:
        print("[ERROR] 金額不可為 0。", file=sys.stderr)
        return 1

    ledger = load_ledger()
    key = SOURCE_KEY_MAP[args.source]
    amount = round(args.amount, 2)

    ledger[key] = round(float(ledger.get(key, 0.0)) + amount, 2)
    entry = {
        "timestamp": datetime.now(TAIPEI_TZ).isoformat(timespec="seconds"),
        "source": args.source,
        "amount_usd": amount,
        "note": args.note.strip(),
    }
    ledger["entries"].append(entry)
    save_ledger(ledger)

    total_manual = round(
        ledger["whop_usd"] + ledger["apify_usd"] + ledger["other_usd"], 2
    )
    print(f"[OK] 已記帳：{args.source} +US${amount:,.2f}（備註：{entry['note'] or '無'}）")
    print(
        f"     目前帳本明細 -> Apify: US${ledger['apify_usd']:,.2f} | "
        f"Whop: US${ledger['whop_usd']:,.2f} | Other: US${ledger['other_usd']:,.2f} | "
        f"帳本小計: US${total_manual:,.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
