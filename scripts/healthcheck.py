"""Container health check without printing or embedding API credentials."""

import os
import urllib.request

token = os.environ.get("TAXI_API_TOKEN", "")
headers = {"Authorization": "Bearer " + token} if token else {}
request = urllib.request.Request("http://127.0.0.1:8000/health", headers=headers)
with urllib.request.urlopen(request, timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
