import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode

BASE = "https://unitedcompute.ai/api/v1"

GPUS = [
    "h100", "h200", "b200",
    "b300", "a100", "rtx-5090"
]

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "unitedcompute.json"


def fetch(endpoint, **params):
    url = f"{BASE}/{endpoint}"
    if params:
        url += "?" + urlencode(params)

    request = Request(
        url,
        headers={"User-Agent": "AI-Risk-Monitor/1.0"}
    )

    with urlopen(request, timeout=60) as response:
        return json.load(response)


def summarize(gpu):
    data = fetch(
        "offers",
        gpu=gpu,
        in_stock="any",
        pricing="on_demand",
        gpu_count="any",
        exclude_resellers="true",
        limit=1000
    )

    if data.get("stale"):
        raise RuntimeError(f"Stale data: {gpu}")

    offers = data["offers"]

    fresh = [
        o for o in offers
        if o.get("fresh") is True
    ]

    known = [
        o for o in fresh
        if isinstance(o.get("in_stock"), bool)
    ]

    available = [
        o for o in known
        if o["in_stock"] is True
    ]

    prices = [
        o["price_per_hour"]
        for o in available
        if isinstance(
            o.get("price_per_hour"), (int, float)
        ) and o["price_per_hour"] > 0
    ]

    limited = len(offers) >= 1000

    return {
        "gpu": gpu,
        "source_updated_at": data.get("updated_at"),
        "total_offers": len(offers),
        "fresh_offers": len(fresh),
        "known_stock_offers": len(known),
        "available_offers": len(available),
        "unavailable_offers": len(known) - len(available),
        "unknown_or_stale_offers": len(offers) - len(known),
        "sample_limited": limited,
        "availability_pct": (
            round(len(available) / len(known) * 100, 2)
            if known and not limited else None
        ),
        "price_sample_count": len(prices),
        "price_min": min(prices) if prices and not limited else None,
        "price_median": (
            round(statistics.median(prices), 4)
            if prices and not limited else None
        ),
        "price_max": max(prices) if prices and not limited else None
    }


def main():
    now = datetime.now(timezone.utc)

    gpu_data = [summarize(gpu) for gpu in GPUS]

    provider_data = fetch("providers")
    providers = []

    for p in provider_data["providers"]:
        total = p.get("offers_total")
        available = p.get("offers_in_stock")

        providers.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "marketplace": p.get("marketplace"),
            "reseller": p.get("reseller"),
            "offers_total": total,
            "offers_in_stock": available,
            "availability_pct": (
                round(available / total * 100, 2)
                if isinstance(total, int)
                and total > 0
                and isinstance(available, int)
                else None
            )
        })

    latest = {
        "date": now.date().isoformat(),
        "gpus": gpu_data,
        "provider_count": len(providers),
        "providers": providers
    }

    history = []

    if OUTPUT.exists():
        with OUTPUT.open(encoding="utf-8") as f:
            history = json.load(f).get("history", [])

    history = [
        row for row in history
        if row.get("date") != latest["date"]
    ]

    history.append(latest)
    history.sort(key=lambda row: row["date"])

    result = {
        "updated_at": now.isoformat(),
        "source": "United Compute",
        "source_url": "https://unitedcompute.ai",
        "license": "CC BY 4.0",
        "attribution": "Data: United Compute",
        "timezone": "UTC",
        "currency": "USD",
        "price_unit": "USD per GPU-hour",
        "limitations": [
            "Offers are not physical GPU counts",
            "Availability is not GPU utilization",
            "GPU summaries exclude resellers",
            "GPU summaries use on-demand offers",
            "Unknown and stale stock excluded from GPU availability",
            "Provider totals use source-defined coverage",
            "Daily snapshots are not daily averages"
        ],
        "latest": latest,
        "history": history[-365:]
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    temporary = OUTPUT.with_suffix(".tmp")

    with temporary.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    temporary.replace(OUTPUT)

    print(f"Saved: {OUTPUT}")

    for gpu in gpu_data:
        print(
            gpu["gpu"],
            gpu["price_median"],
            gpu["availability_pct"]
        )


if __name__ == "__main__":
    main()
