"""Geonode tool provider: checks the API key when the user saves it."""

from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from geonode_client import GeonodeError, call_tool


class GeonodeProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = (credentials.get("api_key") or "").strip()
        if not api_key:
            raise ToolProviderCredentialValidationError("Enter your Geonode API key.")
        try:
            # statistics is read-only and not billed, so a key check costs the user nothing.
            call_tool(api_key, "statistics", {})
        except GeonodeError as exc:
            raise ToolProviderCredentialValidationError(str(exc)) from None
