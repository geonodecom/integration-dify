# Privacy

This plugin connects Dify to the Geonode Scraper API through the hosted Geonode MCP server.

- **What is sent.** For each tool call, the plugin sends the tool name and its parameters (for example page URLs, search queries, output formats, proxy and header settings, job IDs) to `https://mcp.geonode.com/mcp`, with your Geonode API key in the `X-Api-Key` header. Geonode then fetches the requested pages from their websites and returns the content.
- **What the plugin stores.** Nothing. It keeps no logs, files or caches. Dify stores your API key as a secret credential of the plugin.
- **Third parties.** No data goes anywhere other than Geonode. The plugin has no analytics or telemetry.
- **Geonode's processing.** Requests run under your Geonode account and are handled under the [Geonode privacy policy](https://geonode.com/privacy-policy).

Questions: [geonode.com/contact](https://geonode.com/contact).
