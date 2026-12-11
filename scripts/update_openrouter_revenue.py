import json
import re
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

USAGE = DATA / "openrouter.json"
PRICES = DATA / "openrouter_prices.json"
OUTPUT = DATA / "openrouter_revenue.json"

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

usage = load(USAGE)
prices = load(PRICES)

date = usage["latest_date"]
latest = usage["latest"]
total = latest["total_tokens"]
models = latest["top_models"]

price_models = prices["latest"]["models"]

def normalize(name):
    return re.sub(r"-20\d{6}(?=:|$)", "", name)

def find_price(name):
    if name in price_models:
        return price_models[name]

    matches = [
        v for k, v in price_models.items()
        if normalize(k) == normalize(name)
    ]

    return matches[0] if len(matches) == 1 else None

ratios = {
    "90_10": 0.9,
    "80_20": 0.8,
    "50_50": 0.5
}

estimates = {k: 0.0 for k in ratios}
matched_tokens = 0
free_tokens = 0
details = []
unmatched = []

for model in models:
    name = model["model"]
    tokens = model["tokens"]
    price = find_price(name)

    if name.endswith(":free"):
        inp = out = 0.0
    elif price is not None:
        try:
            inp = float(price["input_price"])
            out = float(price["output_price"])
            if not (0 <= inp < float("inf") and
                    0 <= out < float("inf")):
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            unmatched.append(name)
            continue
    else:
        unmatched.append(name)
        continue

    matched_tokens += tokens

    if inp == 0 and out == 0:
        free_tokens += tokens

    result = {}

    for key, ratio in ratios.items():
        revenue = tokens / 1_000_000 * (
            inp * ratio + out * (1 - ratio)
        )
        estimates[key] += revenue
        result[key] = round(revenue, 2)

    details.append({
        "model": name,
        "tokens": tokens,
        "input_price": inp,
        "output_price": out,
        "estimated_revenue": result
    })

coverage = matched_tokens / total * 100 if total else 0

average_price = (
    estimates["80_20"] / matched_tokens * 1_000_000
    if matched_tokens else None
)

record = {
    "date": date,
    "price_date": prices.get("latest_date"),
    "total_tokens": total,
    "matched_tokens": matched_tokens,
    "free_tokens": free_tokens,
    "unmatched_tokens": total - matched_tokens,
    "coverage_pct": round(coverage, 4),
    "estimated_revenue_usd": {
        k: round(v, 2) for k, v in estimates.items()
    },
    "weighted_price_per_1m": (
        round(average_price, 6)
        if average_price is not None else None
    ),
    "matched_models": len(details),
    "unmatched_models": unmatched,
    "models": details
}

history = {}

if OUTPUT.exists():
    history = load(OUTPUT).get("history", {})

history[date] = record

changes = {}

for days in [1, 7, 30, 90]:
    target = (
        datetime.fromisoformat(date)
        - timedelta(days=days)
    ).date().isoformat()

    previous = history.get(target)
    change = None

    if previous:
        old = previous["estimated_revenue_usd"]["80_20"]
        new = estimates["80_20"]

        if old > 0:
            change = round((new / old - 1) * 100, 2)

    changes[f"change_{days}d_pct"] = change

record.update(changes)

result = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "source": "OpenRouter",
    "source_url": "https://openrouter.ai/rankings",
    "unit": "USD/day",
    "timezone": "UTC",
    "method": "Matched tokens x listed model prices",
    "assumption": "80% input / 20% output",
    "latest_date": max(history),
    "latest": history[max(history)],
    "history": history
}

OUTPUT.write_text(
    json.dumps(result, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("OpenRouter revenue update completed")
print("Date:", date)
print("Coverage:", round(coverage, 2), "%")
print("Estimated revenue:", estimates["80_20"], "USD")
