# Platform facts (with dates and sources)

## Apify: Google Search Results Scraper (`apify/google-search-scraper`)
Checked 2026-12-04 with Apify's actor details (pricing section), account tier Bronze.
- Pay per event. "Scraped search result page": $0.0025 per results page at Bronze (Free tier $0.0045).
- "Actor start": $0.00005 per GB of memory, minimum one event.
- One keyword/city search in this build = one results page = about $0.0026.
- Add-ons (AI Overview, AI Mode, paid ads, full website content, leads) cost extra and are turned off in this build.
- Results include `organicResults` (title, url, position) and `peopleAlsoAsk` (question, answer, url).

## OpenRouter model prices
Checked 2026-12-04 from `https://openrouter.ai/api/v1/models` (public, no key).
- `anthropic/claude-sonnet-5.5` (drafting): $2 per million input tokens, $10 per million output tokens.
- `anthropic/claude-haiku-5.5` (AI claim check): $0.10 per million input tokens, $0.50 per million output tokens.
- With `usage: {include: true}` in the request, OpenRouter returns `usage.cost` (USD) on each reply. The workflow logs that number, not an estimate.

## Google Sheets API
- The workflow calls the Sheets API (`values:batchGet`, `values:batchUpdate`, `values/{range}:append`) with n8n's Google Drive OAuth credential. Sheets API methods accept the `https://www.googleapis.com/auth/drive` scope. Proven in this build: the setup run on 2026-12-04 (n8n run #106578) created the spreadsheet and set its dropdowns with that credential.
- The n8n Google Sheets credential "Google Sheets account" failed on 2026-12-04 with "needs to be reconnected" (run #106577), which is why the native Google Sheets node isn't used.

## n8n
- n8n's MCP server can start a workflow that has a Webhook trigger (method `direct`), passing data as the request body without an HTTP call. It refused an Execute Workflow Trigger ("not supported for MCP execution", 2026-12-04). That is why the intake workflow has a Webhook trigger locked with a key nobody holds.
- n8n runs an error workflow only for production runs (schedule, or a production-mode test run), not manual runs.
