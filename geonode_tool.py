"""Base class for the Geonode Dify tools: maps Dify parameters to MCP tool arguments."""

import json
from collections.abc import Generator
from typing import Any, ClassVar

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from geonode_client import GeonodeError, call_tool


class GeonodeMcpTool(Tool):
    # Set by each generated subclass: the MCP tool name, the wrapper object (e.g. extract_request) or None,
    # and the parameter kinds that need conversion ("array", "object", "integer").
    mcp_name: ClassVar[str] = ""
    wrapper: ClassVar[str | None] = None
    kinds: ClassVar[dict[str, str]] = {}

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        api_key = self.runtime.credentials.get("api_key", "")
        if not api_key:
            yield self.create_text_message("Add your Geonode API key in the plugin settings.")
            return
        try:
            arguments = self._arguments(tool_parameters)
            result = call_tool(api_key, self.mcp_name, arguments)
        except GeonodeError as exc:
            yield self.create_text_message(f"Error: {exc}")
            return
        if isinstance(result, dict):
            yield self.create_json_message(result)
        yield self.create_text_message(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False))

    def _arguments(self, params: dict[str, Any]) -> dict[str, Any]:
        args: dict[str, Any] = {}
        for name, value in params.items():
            if value is None or value == "" or value == [] or value == {}:
                continue
            args[name] = self._convert(name, value)
        return {self.wrapper: args} if self.wrapper else args

    def _convert(self, name: str, value: Any) -> Any:
        kind = self.kinds.get(name)
        if kind == "integer" and isinstance(value, float) and value.is_integer():
            return int(value)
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
