import os
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.parse import urlencode

API_KEY = os.environ["OPENROUTER_API_KEY"]

BASE = "https://openrouter.ai/api/v1/datasets/"
OUT = Path("data/openrouter_agents.json")

def fetch(endpoint, params):
    url = BASE + endpoint + "?" + urlencode(params)
    req = Request(url, headers={
        "Authorization": "Bearer " + API_KEY,
        "Accept": "application/json"
    })
    with urlopen(req, timeout=60) as response:
        return json.load(response)

day = (
    datetime.now(timezone.utc) - timedelta(days=1)
).date().isoformat()

params = {
    "start_date": day,
    "end_date": day
}

def get_apps(subcategory=None):
    apps = {}
    meta = {}

    for offset in (0, 100):
        query = {
            **params,
            "limit": 100,
            "offset": offset
        }

        if subcategory:
            query["subcategory"] = subcategory

        result = fetch("app-rankings", query)
        meta = result["meta"]

        if (meta["start_date"] != day or
                meta["end_date"] != day):
            raise ValueError("Unexpected date range")

        batch = result["data"]

        for row in batch:
            app_id = str(row["app_id"])

            apps[app_id] = {
                "app_id": app_id,
                "name": row["app_name"],
                "tokens": int(row["total_tokens"]),
                "requests": int(row["total_requests"])
            }

        if len(batch) < 100:
            break

    rows = sorted(
        apps.values(),
        key=lambda x: x["tokens"],
        reverse=True
    )

    return rows, meta, len(batch) == 100

apps, app_meta, app_limited = get_apps()

agents, agent_meta, agent_limited = get_apps(
    "cli-agent"
)

ranking = fetch("rankings-daily", params)

if (ranking["meta"]["start_date"] != day or
        ranking["meta"]["end_date"] != day):
    raise ValueError("Unexpected ranking date")

total_tokens = sum(
    int(r["total_tokens"])
    for r in ranking["data"]
    if r["date"] == day
)

app_tokens = sum(r["tokens"] for r in apps)
app_requests = sum(r["requests"] for r in apps)

agent_tokens = sum(r["tokens"] for r in agents)
agent_requests = sum(r["requests"] for r in agents)

if total_tokens <= 0 or not apps:
    raise ValueError("No valid usage data")

def ratio(a, b):
    return round(a / b, 4) if b > 0 else None

for row in agents:
    row["share_pct"] = ratio(
        row["tokens"] * 100,
        agent_tokens
    )

    row["tokens_per_request"] = ratio(
        row["tokens"],
        row["requests"]
    )

latest = {
    "date": day,
    "total_tokens": total_tokens,
    "public_app_tokens": app_tokens,
    "public_app_requests": app_requests,
    "public_app_count": len(apps),
    "app_sample_limited": app_limited,
    "agent_category": "cli-agent",
    "agent_tokens": agent_tokens,
    "agent_requests": agent_requests,
    "agent_count": len(agents),
    "agent_sample_limited": agent_limited,
    "agent_share_pct": ratio(
        agent_tokens * 100,
        total_tokens
    ),
    "tokens_per_request": ratio(
        app_tokens,
        app_requests
    ),
    "agent_tokens_per_request": ratio(
        agent_tokens,
        agent_requests
    ),
    "top_agents": agents[:10],
    "app_as_of": app_meta.get("as_of"),
    "agent_as_of": agent_meta.get("as_of"),
    "ranking_as_of": ranking["meta"].get("as_of")
}

history = {}

if OUT.exists():
    old = json.loads(
        OUT.read_text(encoding="utf-8")
    )
    history = old.get("history", {})

history[day] = latest

history = dict(
    sorted(history.items())[-730:]
)

data = {
    "updated_at": datetime.now(
        timezone.utc
    ).isoformat(),
    "source": "OpenRouter",
    "source_url": "https://openrouter.ai/apps",
    "attribution": (
        "Source: OpenRouter (openrouter.ai/apps), as of "
        + str(agent_meta.get("as_of"))
    ),
    "timezone": "UTC",
    "latest_date": day,
    "method": "Public app rankings, CLI agent subset",
    "limitations": [
        "Private and hidden apps are excluded",
        "Maximum 200 apps per query",
        "CLI agents are not all AI agents",
        "Token share is an indicative ratio",
        "Requests are not unique users or tasks"
    ],
    "latest": latest,
    "history": history
}

OUT.parent.mkdir(parents=True, exist_ok=True)

temp = OUT.with_suffix(".tmp")

temp.write_text(
    json.dumps(
        data,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

temp.replace(OUT)

print("OpenRouter agent update completed")
print("Date:", day)
print("Public app tokens:", app_tokens)
print("CLI agent tokens:", agent_tokens)
print("CLI agent requests:", agent_requests)
print("Agent share:", latest["agent_share_pct"])
print("Saved:", OUT)
