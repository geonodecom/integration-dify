"""Calls tools on the Geonode MCP server (https://mcp.geonode.com/mcp) over streamable HTTP."""

import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any

import httpx

MCP_URL = "https://mcp.geonode.com/mcp"
# Whole-request deadline, under the 120 s request limit (MAX_REQUEST_TIMEOUT in main.py) of serverless runtimes such as Dify Cloud.
DEADLINE_SECONDS = 115.0
# Sent as `timeout` on sync extract when the caller sets none: the server stops there and does not bill the
# request, so it always ends before our deadline and a timed-out page is never charged after we gave up.
SYNC_EXTRACT_TIMEOUT_MS = 100_000
_ids = itertools.count(1)


class GeonodeError(Exception):
    """A tool call failed; the message is safe to show to the user (it never contains the key)."""


def check_key(api_key: Any) -> str:
    """Return the key without surrounding whitespace, or raise a readable error for an unusable one."""
    key = str(api_key or "").strip()
    if not key:
        raise GeonodeError("Add your Geonode API key in the Geonode plugin settings.")
    if not key.isascii() or any(ch.isspace() for ch in key):
        raise GeonodeError("The Geonode API key contains spaces or non-ASCII characters. Copy it again from the Geonode dashboard.")
    return key


def call_tool(api_key: str, name: str, arguments: dict[str, Any]) -> Any:
    """Run one MCP tool and return its parsed JSON result. No retries: a retried call could be billed twice."""
    key = check_key(api_key)
    payload = {
        "jsonrpc": "2.0",
        "id": next(_ids),
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "X-Api-Key": key,
    }
    status, content_type, body = _post(payload, headers)
    message = _parse_body(content_type, body)
    if status != 200 and not message:
        raise GeonodeError(f"Geonode returned HTTP {status}")

    error = message.get("error")
    if error is not None:
        text = error.get("message") if isinstance(error, dict) else error
        raise GeonodeError(str(text or f"Geonode returned HTTP {status}"))

    result = message.get("result")
    if not isinstance(result, dict):
        raise GeonodeError("Geonode returned an unexpected response")
    parts = result.get("content") if isinstance(result.get("content"), list) else []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text")
    data = _load(text)
    if result.get("isError"):
        if isinstance(data, dict) and data.get("message"):
            code = f"{data['code']}: " if data.get("code") else ""
            raise GeonodeError(f"{code}{data['message']}")
        raise GeonodeError(text or "Geonode returned an error")
    return data


def _post(payload: dict[str, Any], headers: dict[str, str]) -> tuple[int, str, str]:
    """POST once; return status, content type and body, or fail once DEADLINE_SECONDS have passed in total."""
    client = httpx.Client(timeout=httpx.Timeout(DEADLINE_SECONDS, connect=15.0))

    def send() -> tuple[int, str, str]:
        response = client.post(MCP_URL, json=payload, headers=headers)
        return response.status_code, response.headers.get("content-type", ""), response.text

    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(send).result(timeout=DEADLINE_SECONDS)
    except (FutureTimeout, httpx.TimeoutException):
        raise GeonodeError(
            "Geonode did not answer in time. For slow pages, start the job with "
            "processing_mode 'async' and read the result with the matching status tool."
        ) from None
    except httpx.HTTPError as exc:
        raise GeonodeError(f"Could not reach Geonode: {type(exc).__name__}") from None
    finally:
        # Closing the client aborts a request still running after the deadline.
        client.close()
        pool.shutdown(wait=False)


def _parse_body(content_type: str, body: str) -> dict[str, Any]:
    """Return the JSON-RPC message from a JSON or an SSE body, or {} when there is none."""
    if "text/event-stream" in content_type:
        for line in body.splitlines():
            if line.startswith("data:"):
                data = _load(line[5:].strip())
                if isinstance(data, dict) and ("result" in data or "error" in data):
                    return data
        return {}
    data = _load(body)
    return data if isinstance(data, dict) and ("result" in data or "error" in data) else {}


def _load(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return text
