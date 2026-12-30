# Geonode for Dify

Web scraping and crawling for Dify agents and workflows. Extract pages as Markdown or HTML, discover a site's URLs, crawl sites, run batch extractions and search the web. The plugin calls the hosted Geonode MCP server at `https://mcp.geonode.com/mcp` with your Geonode API key.

[Try Geonode for free](https://geonode.com) · [Setup guide](https://docs.geonode.com/docs/scraper-api/guides/mcp/16_dify)

## Setup

1. In Dify, open **Plugins**, search the Marketplace for **Geonode** and click **Install**.
2. [Create a Geonode account](https://geonode.com) and copy your API key: in the dashboard open **Scraper API**, click **Get Code**, then **Copy API Key** ([how to find it](https://docs.geonode.com/docs/scraper-api/getting-started/00_before_you_start)).
3. Open **Tools**, select **Geonode**, click **Authorize** and paste the key. Dify checks it with a free statistics request before saving.

## Tools

- **extract**: fetch one page as Markdown or HTML, optionally rendered in a browser, sync or async.
- **job**, **jobs**: read an async extraction result; list extraction jobs.
- **statistics**: extraction counts, success rate and usage for a date range.
- **batch**, **batch_status**, **cancel_batch**: extract a list of URLs as one job, read results, cancel.
- **crawl**, **crawl_status**, **cancel_crawl**: crawl a site from a seed URL by depth and page limit, read results, cancel.
- **map**, **map_jobs**, **map_job**: discover a site's URLs from its sitemap and links.
- **search**, **search_jobs**, **search_job**: run a web search and read past searches.

Parameters match the Geonode API. Object parameters such as `proxy`, `headers` and `wait_config` take JSON, for example `{"country": "US"}`. Crawl, batch and extract with `processing_mode` `async` return a job ID: read the result with the matching status tool. `map` and `search` return their results directly.

## Use

- **Agent**: add the Geonode tools to an Agent app or Agent node and ask, for example: "Read the page at example.com and summarize it" or "Find the pricing pages on example.com".
- **Workflow**: add a Geonode tool node, set its inputs from variables, and use its `json` output in the next node.

## Errors

When Geonode refuses a call, the tool fails with Geonode's message, for example `UNAUTHORIZED: Invalid API key` or `VALIDATION_ERROR: extract_request.url: Value error, URL must contain a valid hostname.` In a workflow the node fails, so the node's error handling applies; an agent receives the message and can correct its call. The plugin itself never retries a call. A synchronous `extract` without a `timeout` is sent with a 100-second limit; a request that hits it is not billed. Calls count against your Geonode plan and its limits, including how many requests can run at once.

## Security

- The plugin sends requests only to `https://mcp.geonode.com/mcp` over HTTPS and gives up after 115 seconds. Your Dify host needs outbound HTTPS to that address.
- Geonode's servers fetch the pages, not your Dify host, so the plugin gives no access to your host's network.
- Geonode fetches the URLs the agent or workflow passes in, including any public web page. Limit which URLs reach the tool in your app if that matters for your use case.
- The API key is stored by Dify as a secret credential and sent only in the `X-Api-Key` header. It is never put in a URL, a tool output or an error message.

## Privacy

See the [privacy statement](https://github.com/geonodecom/integration-dify/blob/main/PRIVACY.md) and the [Geonode privacy policy](https://geonode.com/privacy-policy).

## Links

- Website: [geonode.com](https://geonode.com)
- Documentation: [docs.geonode.com](https://docs.geonode.com/docs/scraper-api/guides/mcp/16_dify)
- Source code: [github.com/geonodecom/integration-dify](https://github.com/geonodecom/integration-dify)
- Support: [geonode.com/contact](https://geonode.com/contact)
