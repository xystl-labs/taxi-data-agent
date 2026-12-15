"""Serve this checkout on localhost, without relying on editable installation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import uvicorn

if __name__ == "__main__":
    uvicorn.run("taxi_data_agent.api:create_app", factory=True, host="127.0.0.1", port=8000)
