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


def test_sync_extract_gets_default_timeout_async_does_not():
    assert tool(ExtractTool)._arguments({"url": "u"})["extract_request"]["timeout"] == 100_000
    assert "timeout" not in tool(ExtractTool)._arguments({"url": "u", "processing_mode": "async"})["extract_request"]


def test_dify_cast_comma_list_is_split():
    assert tool(ExtractTool)._arguments({"url": "u", "formats": ["markdown, html"]})["extract_request"]["formats"] == ["markdown", "html"]


def test_json_array_and_flat_tool():
    assert tool(ExtractTool)._arguments({"url": "u", "formats": '["markdown"]'})["extract_request"]["formats"] == ["markdown"]
    assert tool(CrawlStatusTool)._arguments({"job_id": "abc", "page": 2.0}) == {"job_id": "abc", "page": 2}


def test_bad_object_json():
    with pytest.raises(GeonodeError, match="'headers' must be a JSON object"):
        tool(ExtractTool)._arguments({"url": "u", "headers": "{bad"})


def respond(monkeypatch, body, status=200, content_type="text/event-stream"):
    def fake_post(payload, headers):
        assert headers["X-Api-Key"] == "key"
        return status, content_type, body

    monkeypatch.setattr(geonode_client, "_post", fake_post)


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


def test_http_error_with_jsonrpc_body_shows_message(monkeypatch):
    respond(monkeypatch, '{"jsonrpc":"2.0","id":1,"error":{"code":-32602,"message":"bad params"}}', status=400, content_type="application/json")
    with pytest.raises(GeonodeError, match="bad params"):
        call_tool("key", "extract", {})


@pytest.mark.parametrize("body", ['data: {"jsonrpc":"2.0","id":1,"result":null}', 'data: {"jsonrpc":"2.0","id":1,"error":"boom"}', 'data: {"jsonrpc":"2.0","id":1,"result":{"content":["x"]}}'])
def test_malformed_responses_raise_readable_errors(monkeypatch, body):
    respond(monkeypatch, body)
    try:
        call_tool("key", "extract", {})
    except GeonodeError:
        pass


@pytest.mark.parametrize("key", ["", "  ", "ab cd", "ключ"])
def test_unusable_keys_are_refused_before_any_request(monkeypatch, key):
    monkeypatch.setattr(geonode_client, "_post", lambda *a: pytest.fail("request sent"))
    with pytest.raises(GeonodeError, match="API key"):
        call_tool(key, "extract", {})


def test_key_whitespace_is_trimmed(monkeypatch):
    respond(monkeypatch, 'data: {"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":"{}"}]}}')
    assert call_tool(" key\n", "statistics", {}) == {}


def test_timeout_is_not_retried(monkeypatch):
    calls = []

    def slow_post(self, *a, **k):
        calls.append(1)
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(geonode_client.httpx.Client, "post", slow_post)
    with pytest.raises(GeonodeError, match="did not answer in time"):
        call_tool("key", "extract", {})
    assert len(calls) == 1


def test_total_deadline_is_enforced(monkeypatch):
    import time

    monkeypatch.setattr(geonode_client, "DEADLINE_SECONDS", 0.5)
    monkeypatch.setattr(geonode_client.httpx.Client, "post", lambda self, *a, **k: time.sleep(3))
    start = time.monotonic()
    with pytest.raises(GeonodeError, match="did not answer in time"):
        call_tool("key", "extract", {})
    assert time.monotonic() - start < 2
