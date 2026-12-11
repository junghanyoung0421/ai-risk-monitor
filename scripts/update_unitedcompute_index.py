import json
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

BASE = "https://unitedcompute.ai/api/v1/index"
MODELS = ["h100", "h200", "b200", "b300", "a100", "rtx-5090"]

output = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "source": "United Compute",
    "source_url": "https://unitedcompute.ai",
    "license": "CC BY 4.0",
    "unit": "USD per GPU-hour",
    "indexes": {},
    "errors": {}
}

path = Path("data/unitedcompute_index.json")
path.parent.mkdir(parents=True, exist_ok=True)

if path.exists():
    previous = json.loads(path.read_text(encoding="utf-8"))
    output["indexes"] = previous.get("indexes", {})

success = 0

for gpu in MODELS:
    try:
        url = f"{BASE}?index={gpu}&history=daily"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AI-Risk-Monitor/1.0"}
        )

        with urllib.request.urlopen(req, timeout=60) as response:
            data = json.load(response)

        if data.get("stale") or not data.get("indexes"):
            raise ValueError("Stale or missing index data")

        if not any(
            item.get("index") == gpu
            for item in data["indexes"]
        ):
            raise ValueError("Requested index not found")

        output["indexes"][gpu] = data
        success += 1
        print(f"SUCCESS: {gpu}")

    except Exception as e:
        output["errors"][gpu] = str(e)
        print(f"ERROR: {gpu}: {e}")

if success == 0:
    raise RuntimeError("No index data collected")

path.write_text(
    json.dumps(output, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print(f"Saved: {path}")
