import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from decimal import Decimal

URL = "https://openrouter.ai/api/v1/models"
OUT = Path("data/openrouter_prices.json")

headers = {"Accept": "application/json"}
api_key = os.environ.get("OPENROUTER_API_KEY")

if api_key:
    headers["Authorization"] = f"Bearer {api_key}"

req = urllib.request.Request(URL, headers=headers)

with urllib.request.urlopen(req, timeout=60) as response:
    data = json.load(response)

now = datetime.now(timezone.utc)
today = now.date().isoformat()


def price_per_million(value):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or n < 0:
            return None
        return float(n * 1000000)
    except Exception:
        return None


models = {}

for item in data["data"]:
    model_id = item.get("id")
    pricing = item.get("pricing") or {}

    if not model_id:
        continue

    input_price = price_per_million(
        pricing.get("prompt")
    )

    output_price = price_per_million(
        pricing.get("completion")
    )

    if input_price is None or output_price is None:
        continue

    models[model_id] = {
        "name": item.get("name", model_id),
        "provider": model_id.split("/")[0],
        "input_price": input_price,
        "output_price": output_price,
        "free": input_price == 0 and output_price == 0,
        "context_length": item.get("context_length")
    }

if not models:
    raise RuntimeError("No valid model prices received")

paid = [
    m for m in models.values()
    if not m["free"]
]

input_prices = [
    m["input_price"] for m in paid
]

output_prices = [
    m["output_price"] for m in paid
]

summary = {
    "total_models": len(models),
    "paid_models": len(paid),
    "free_models": len(models) - len(paid),
    "input_median": median(input_prices)
        if input_prices else None,
    "output_median": median(output_prices)
        if output_prices else None
}

history = {}

if OUT.exists():
    old = json.loads(
        OUT.read_text(encoding="utf-8")
    )
    history = old.get("history", {})

history[today] = {
    "summary": summary,
    "models": models
}

history = dict(sorted(history.items()))

changes = {}

for days in [1, 7, 30, 90]:
    from datetime import timedelta

    target = (
        now.date() - timedelta(days=days)
    ).isoformat()

    dates = [
        d for d in history
        if d <= target
    ]

    result = {
        "comparison_date": None,
        "matched_models": 0,
        "input_change_pct": None,
        "output_change_pct": None
    }

    if dates:
        previous_date = max(dates)
        previous = history[previous_date]["models"]

        matched = [
            k for k in models
            if k in previous
            and not models[k]["free"]
            and not previous[k]["free"]
        ]

        result["comparison_date"] = previous_date
        result["matched_models"] = len(matched)

        for field, output_field in [
            ("input_price", "input_change_pct"),
            ("output_price", "output_change_pct")
        ]:
            values = []

            for k in matched:
                before = previous[k][field]
                after = models[k][field]

                if before > 0:
                    values.append(
                        (after / before - 1) * 100
                    )

            if values:
                result[output_field] = round(
                    median(values), 4
                )

    changes[str(days)] = result

result = {
    "updated_at": now.isoformat(),
    "source": "OpenRouter",
    "source_url": URL,
    "unit": "USD per 1M tokens",
    "timezone": "UTC",
    "latest_date": today,
    "latest": {
        "summary": summary,
        "models": models,
        "changes": changes
    },
    "history": history
}

OUT.parent.mkdir(parents=True, exist_ok=True)

temp = OUT.with_suffix(".tmp")

temp.write_text(
    json.dumps(
        result,
        ensure_ascii=False,
        indent=2,
        allow_nan=False
    ),
    encoding="utf-8"
)

temp.replace(OUT)

print("OpenRouter price update completed")
print(json.dumps(summary, indent=2))
print(f"History days: {len(history)}")
print(f"Saved to: {OUT}")
