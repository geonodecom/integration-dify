"""Offline tests: Dify parameters map to MCP arguments, and MCP responses map to results or errors."""

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import geonode_client  # noqa: E402
from geonode_client import GeonodeError, call_tool  # noqa: E402
from tools.crawl_status import CrawlStatusTool  # noqa: E402
from tools.extract import ExtractTool  # noqa: E402


def tool(cls):
    return cls.__new__(cls)


def test_wrapper_and_conversions():
    args = tool(ExtractTool)._arguments(
        {"url": "https://example.com", "formats": "markdown, html", "timeout": 30000.0, "proxy": '{"country": "US"}', "headers": None, "wait_config": ""}
    )
    assert args == {
        "extract_request": {"url": "https://example.com", "formats": ["markdown", "html"], "timeout": 30000, "proxy": {"country": "US"}}
    }


def test_json_array_and_flat_tool():
    assert tool(ExtractTool)._arguments({"url": "u", "formats": '["markdown"]'})["extract_request"]["formats"] == ["markdown"]
    assert tool(CrawlStatusTool)._arguments({"job_id": "abc", "page": 2.0}) == {"job_id": "abc", "page": 2}


def test_bad_object_json():
    with pytest.raises(GeonodeError, match="'headers' must be a JSON object"):
        tool(ExtractTool)._arguments({"url": "u", "headers": "{bad"})


def respond(monkeypatch, body, status=200, content_type="text/event-stream"):
    def fake_post(*args, **kwargs):
        assert kwargs["headers"]["X-Api-Key"] == "key"
        return httpx.Response(status, text=body, headers={"content-type": content_type})

    monkeypatch.setattr(geonode_client.httpx, "post", fake_post)


def test_sse_result(monkeypatch):
    respond(monkeypatch, 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":"{\\"ok\\": 1}"}],"isError":false}}\n')
    assert call_tool("key", "statistics", {}) == {"ok": 1}


def test_tool_error(monkeypatch):
    text = '{\\"code\\": \\"UNAUTHORIZED\\", \\"message\\": \\"Invalid API key\\"}'
    respond(monkeypatch, f'data: {{"jsonrpc":"2.0","id":1,"result":{{"content":[{{"type":"text","text":"{text}"}}],"isError":true}}}}\n')
    with pytest.raises(GeonodeError, match="UNAUTHORIZED: Invalid API key"):
        call_tool("key", "statistics", {})


def test_http_error_hides_body(monkeypatch):
    respond(monkeypatch, "secret detail", status=502, content_type="text/plain")
    with pytest.raises(GeonodeError) as exc:
        call_tool("key", "statistics", {})
    assert str(exc.value) == "Geonode returned HTTP 502"


def test_timeout_is_not_retried(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(geonode_client.httpx, "post", fake_post)
    with pytest.raises(GeonodeError, match="did not answer in time"):
        call_tool("key", "extract", {})
    assert len(calls) == 1
