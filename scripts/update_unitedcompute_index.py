import json
import urllib.request
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = "https://unitedcompute.ai/api/v1/index"
MODELS = ["h100", "h200", "b200", "b300", "a100", "rtx-5090"]

path = Path("data/unitedcompute_index.json")
path.parent.mkdir(parents=True, exist_ok=True)

now = datetime.now(timezone.utc)
previous = {}

if path.exists():
    previous = json.loads(
        path.read_text(encoding="utf-8")
    )

output = {
    "updated_at": now.isoformat(),
    "source": "United Compute",
    "source_url": "https://unitedcompute.ai",
    "license": "CC BY 4.0",
    "unit": "USD per GPU-hour",
    "indexes": previous.get("indexes", {}),
    "history": previous.get("history", {}),
    "summary": previous.get("summary", {}),
    "errors": {},
    "warnings": {}
}


def find_daily(obj):
    if isinstance(obj, dict):
        daily = obj.get("daily")
        if isinstance(daily, list):
            return daily

        for value in obj.values():
            result = find_daily(value)
            if result:
                return result

    elif isinstance(obj, list):
        for value in obj:
            result = find_daily(value)
            if result:
                return result

    return []


def merge_history(old, new):
    merged = {}

    for row in old + new:
        if not isinstance(row, dict):
            continue

        date = row.get("date")

        if date and row.get("close") is not None:
            merged[date[:10]] = row

    return [
        merged[date]
        for date in sorted(merged)
    ]


def calculate_change(history, days):
    if not history:
        return None

    latest = history[-1]

    target = (
        datetime.fromisoformat(latest["date"][:10])
        - timedelta(days=days)
    ).date().isoformat()

    for row in history:
        if row["date"][:10] == target:
            old_price = row.get("close")
            new_price = latest.get("close")

            if old_price and new_price is not None:
                return round(
                    (new_price / old_price - 1) * 100,
                    4
                )

    return None


success = 0

for gpu in MODELS:
    try:
        url = f"{BASE}?index={gpu}&history=daily"

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "AI-Risk-Monitor/2.0"
            }
        )

        with urllib.request.urlopen(
            req, timeout=60
        ) as response:
            data = json.load(response)

        if data.get("stale"):
            raise ValueError("Stale index data")

        items = data.get("indexes", [])

        current = next(
            (
                item for item in items
                if item.get("index") == gpu
            ),
            None
        )

        if current is None:
            raise ValueError("Index not found")

        if current.get("value") is None:
            raise ValueError("Missing index price")

        old_history = output["history"].get(gpu, [])

        old_raw = output["indexes"].get(gpu, {})
        old_daily = find_daily(old_raw)
        new_daily = find_daily(data)

        history = merge_history(
            old_history,
            old_daily + new_daily
        )

        if not new_daily:
            output["warnings"][gpu] = (
                "Daily history missing in API response"
            )

        output["indexes"][gpu] = data
        output["history"][gpu] = history

        change_24h = current.get("change_24h")
        change_7d = current.get("change_7d")

        output["summary"][gpu] = {
            "ticker": current.get("ticker"),
            "gpu_name": current.get("gpu_name"),
            "source_updated_at": data.get("updated_at"),
            "price": current.get("value"),
            "datacenter_price": current.get("datacenter"),
            "marketplace_price": current.get("marketplace"),
            "clouds": current.get("clouds"),
            "change_24h_pct": (
                round(change_24h * 100, 4)
                if change_24h is not None
                else None
            ),
            "change_7d_pct": (
                round(change_7d * 100, 4)
                if change_7d is not None
                else None
            ),
            "daily_close_change_1d_pct":
                calculate_change(history, 1),
            "daily_close_change_7d_pct":
                calculate_change(history, 7),
            "daily_close_change_30d_pct":
                calculate_change(history, 30),
            "history_count": len(history),
            "history_start": (
                history[0]["date"]
                if history else None
            ),
            "history_end": (
                history[-1]["date"]
                if history else None
            )
        }

        success += 1

        print(
            f"SUCCESS: {gpu} | "
            f"price={current.get('value')} | "
            f"history={len(history)} days"
        )

    except Exception as e:
        output["errors"][gpu] = str(e)
        print(f"ERROR: {gpu}: {e}")

if success == 0:
    raise RuntimeError("No index data collected")

output["successful_models"] = success
output["total_models"] = len(MODELS)

temp_path = path.with_suffix(".tmp")

temp_path.write_text(
    json.dumps(
        output,
        indent=2,
        ensure_ascii=False
    ),
    encoding="utf-8"
)

temp_path.replace(path)

print(f"Saved: {path}")
print(f"Collected: {success}/{len(MODELS)}")
