"""Base class for the Geonode Dify tools: maps Dify parameters to MCP tool arguments."""

import json
from collections.abc import Generator
from typing import Any, ClassVar

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from geonode_client import SYNC_EXTRACT_TIMEOUT_MS, GeonodeError, call_tool


class GeonodeMcpTool(Tool):
    # Set by each generated subclass: the MCP tool name, the wrapper object (e.g. extract_request) or None,
    # and the parameter kinds that need conversion ("array", "object", "integer").
    mcp_name: ClassVar[str] = ""
    wrapper: ClassVar[str | None] = None
    kinds: ClassVar[dict[str, str]] = {}

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        api_key = self.runtime.credentials.get("api_key", "")
        # A GeonodeError propagates: Dify fails the node (so workflow error handling applies) and agents get the message.
        result = call_tool(api_key, self.mcp_name, self._arguments(tool_parameters))
        if isinstance(result, dict):
            yield self.create_json_message(result)
        yield self.create_text_message(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False))

    def _arguments(self, params: dict[str, Any]) -> dict[str, Any]:
        args: dict[str, Any] = {}
        for name, value in params.items():
            if value is None or value == "" or value == [] or value == {}:
                continue
            args[name] = self._convert(name, value)
        if self.mcp_name == "extract" and args.get("processing_mode", "sync") == "sync" and "timeout" not in args:
            args["timeout"] = SYNC_EXTRACT_TIMEOUT_MS
        return {self.wrapper: args} if self.wrapper else args

    def _convert(self, name: str, value: Any) -> Any:
        kind = self.kinds.get(name)
        if kind == "integer" and isinstance(value, float) and value.is_integer():
            return int(value)
        if kind == "array" and isinstance(value, list) and len(value) == 1 and isinstance(value[0], str) and "," in value[0]:
            # Dify turns the text "markdown, html" into ["markdown, html"]; split it back.
            return [item.strip() for item in value[0].split(",") if item.strip()]
        if kind in ("array", "object") and isinstance(value, str):
            text = value.strip()
            try:
                return json.loads(text)
            except ValueError:
                if kind == "array":
                    # Accept "markdown, html" as well as a JSON list.
                    return [item.strip() for item in text.split(",") if item.strip()]
                raise GeonodeError(f"'{name}' must be a JSON object") from None
        return value
