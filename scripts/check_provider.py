"""Read-only provider discovery and one bounded planner smoke test; never print keys."""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx
from dotenv import load_dotenv

from taxi_data_agent.config import load_config
from taxi_data_agent.llm import PlannerUnavailable, llm_plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    cfg = load_config()
    load_dotenv(cfg.root / ".env", override=False)
    base = os.environ.get("OPENAI_BASE_URL", "").rstrip("/")
    key = os.environ.get("OPENAI_API_KEY", "")
    model = os.environ.get("OPENAI_MODEL", "")
    parsed = urlparse(base)
    if not key or parsed.scheme != "https" or not parsed.hostname:
        raise SystemExit("A key and HTTPS provider URL must be configured locally")
    try:
        with httpx.Client(timeout=25, follow_redirects=False) as client:
            response = client.get(base + "/models", headers={"Authorization": "Bearer " + key})
            print(
                json.dumps(
                    {"endpoint_host": parsed.hostname, "models_http_status": response.status_code}
                )
            )
            response.raise_for_status()
            models = response.json().get("data", [])
            print(
                json.dumps(
                    {"configured_model": model, "available_models": [m.get("id") for m in models]},
                    ensure_ascii=False,
                )
            )
            selected = next((m for m in models if m.get("id") == model), None)
            if selected is None:
                raise SystemExit("Configured model was not found in provider catalogue")
            if args.smoke:
                plan = llm_plan(
                    "What was the total revenue in January 2025?",
                    cfg.start_date,
                    cfg.end_date,
                    client=client,
                )
                print(
                    json.dumps(
                        {"planner_status": "ok", "plan": plan.model_dump(mode="json")},
                        ensure_ascii=False,
                    )
                )
    except httpx.HTTPStatusError as exc:
        raise SystemExit(
            f"Provider returned HTTP {exc.response.status_code}; response body omitted"
        ) from None
    except httpx.RequestError as exc:
        raise SystemExit(f"Provider connection failed: {type(exc).__name__}") from None
    except PlannerUnavailable as exc:
        cause = exc.__cause__
        status = cause.response.status_code if isinstance(cause, httpx.HTTPStatusError) else None
        raise SystemExit(
            f"Planner smoke test failed: {type(cause).__name__ if cause else type(exc).__name__}; HTTP status={status}"
        ) from None


if __name__ == "__main__":
    main()
