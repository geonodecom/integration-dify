"""Calls tools on the Geonode MCP server (https://mcp.geonode.com/mcp) over streamable HTTP."""

import itertools
import json
from typing import Any

import httpx

MCP_URL = "https://mcp.geonode.com/mcp"
# Under the plugin runtime limit (MAX_REQUEST_TIMEOUT in main.py), so the user sees our error, not a runtime kill.
TIMEOUT = httpx.Timeout(110.0, connect=15.0)
_ids = itertools.count(1)


class GeonodeError(Exception):
    """A tool call failed; the message is safe to show to the user (it never contains the key)."""


def call_tool(api_key: str, name: str, arguments: dict[str, Any]) -> Any:
    """Run one MCP tool and return its parsed JSON result. No retries: a retried call could be billed twice."""
    payload = {
        "jsonrpc": "2.0",
        "id": next(_ids),
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "X-Api-Key": api_key,
    }
    try:
        response = httpx.post(MCP_URL, json=payload, headers=headers, timeout=TIMEOUT)
    except httpx.TimeoutException:
        raise GeonodeError(
            "Geonode did not answer in time. For slow pages, start the job with "
            "processing_mode 'async' and read the result with the matching status tool."
        ) from None
    except httpx.HTTPError as exc:
        raise GeonodeError(f"Could not reach Geonode: {type(exc).__name__}") from None

    if response.status_code != 200:
        raise GeonodeError(f"Geonode returned HTTP {response.status_code}")

    message = _parse_body(response)
    if "error" in message:
        raise GeonodeError(str(message["error"].get("message", "Geonode returned an error")))

    result = message.get("result", {})
    text = "".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")
    data = _load(text)
    if result.get("isError"):
        if isinstance(data, dict) and data.get("message"):
            code = f"{data['code']}: " if data.get("code") else ""
            raise GeonodeError(f"{code}{data['message']}")
        raise GeonodeError(text or "Geonode returned an error")
    return data


def _parse_body(response: httpx.Response) -> dict[str, Any]:
    """Return the JSON-RPC message from a JSON or an SSE response."""
    if "text/event-stream" in response.headers.get("content-type", ""):
        for line in response.text.splitlines():
            if line.startswith("data:"):
                data = _load(line[5:].strip())
                if isinstance(data, dict) and ("result" in data or "error" in data):
                    return data
        raise GeonodeError("Geonode returned an empty response")
    data = _load(response.text)
    if not isinstance(data, dict):
        raise GeonodeError("Geonode returned an unexpected response")
    return data


def _load(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return text
