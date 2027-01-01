"""Server-side client for private Supabase Data API functions."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException


def supabase_configured() -> bool:
    return bool(os.getenv("SUPABASE_URL", "").strip()
                and os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())


def supabase_rpc(function: str, payload: dict):
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url.startswith("https://") or not key:
        raise HTTPException(503, "Configure the Supabase URL and server key.")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    request = Request(f"{url}/rest/v1/rpc/{function}",
                      data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code in (404, 409, 422):
            try:
                problem = json.load(error)
            except ValueError:
                problem = {}
            if problem.get("code") == f"PT{error.code}":
                raise HTTPException(error.code, problem["message"]) from error
        raise HTTPException(502, "Supabase could not process the operation.") from error
    except (URLError, TimeoutError, ValueError) as error:
        raise HTTPException(502, "Supabase connection failed.") from error
