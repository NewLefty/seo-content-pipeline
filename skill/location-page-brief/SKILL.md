---
name: location-page-brief
description: Research a keyword and city and write an SEO brief for a self-storage location page (demo build, Harborline Self Storage sample data). Pulls top Google results and People Also Ask with Apify, reads the ranking pages for free, writes a brief whose facts come only from the location data, optionally compares an existing page against the top results, and after a person approves, hands the brief to the n8n production line. Use when someone says "brief for <keyword> in <city>", "research <keyword> <city>", "gap check <page> against <keyword>", or runs /location-page-brief.
---

# Location page brief (stages 1 and 2)

Portfolio demo. The brand, locations and pages are made up (`data/locations.json` in the build folder). Never research or copy a real storage company's content as if it were ours.

Build folder: the root of this repository. Scripts are in `skill/location-page-brief/scripts/` there. Save working files under `samples/` with a short slug (for example `plano-climate`).

The person does the judgment work with you. The scripts do the checking. Nothing is sent to n8n until the person says approve.

## Steps

### 1. Match the location
```bash
python3 skill/location-page-brief/scripts/build_brief.py find --city "<City>" --state <ST>
```
No match: stop and say there's no location data for that city, so there are no facts to write from.

### 2. Search Google (Apify, costs money)
Actor `apify/google-search-scraper`. Before the first run in a session, check its price with `fetch-actor-details` (pricing) and tell the person what one search costs. One search is one results page.

Input: `{"queries": "<keyword> <city> <ST>", "maxPagesPerQuery": 1, "countryCode": "us", "languageCode": "en", "saveHtmlToKeyValueStore": false}`.

Wait for the run, then get the dataset items (fields `searchQuery,organicResults,peopleAlsoAsk,relatedQueries`) and save them as a JSON list to `samples/serp/<slug>.json`.

### 3. Read the ranking pages (free)
```bash
python3 skill/location-page-brief/scripts/read_pages.py --serp samples/serp/<slug>.json --out samples/pages/<slug>.json --max 6
```
Plain HTTP, no browser. Blocked pages are listed as blocked. Add `--skip <text>` to leave out results whose URL contains that text (for example a listing you don't want read). If fewer than 3 pages read, say so and ask before using a paid reader (Apify's page scraper or Firecrawl), with the reason and cost.

For a gap check, also read the existing page (URL or local file):
```bash
python3 skill/location-page-brief/scripts/read_pages.py --url <page or file> --out samples/pages/<slug>-existing.json
```

### 4. Write the judgment notes
Read the SERP file and the pages file. Write `samples/briefs/<slug>-notes.json` with:

- `keyword`
- `search_intent`: `{"type": "...", "summary": "one or two sentences"}`
- `title_suggestion` (30 to 60 characters), `meta_description_suggestion` (120 to 160 characters)
- `outline`: 4 to 7 sections, each `{"h2": "...", "purpose": "...", "must_cover": ["..."]}`. Cover what most top results cover, then what they miss. Include a section for the facility's address, hours and directions.
- `questions_to_answer`: 3 to 8, mostly from People Also Ask
- `target_word_count`: `{"min": ..., "max": ...}` based on the ranking pages' word counts (say how you picked it in `competitor_notes`)
- `content_ideas`: ideas from People Also Ask and competitor topics that fit this location
- `competitor_notes`: short points on what the top results cover and how long they are
- `gaps` (gap check only): topics the top results cover that the existing page doesn't, and anything on the existing page that's wrong against the location data

Rules for the notes: no facts about the facility (no address, phone, hours, sizes, features), no prices or promotions, no competitor names in the outline. Facts are added by the script from the location data.

### 5. Build and check the brief
```bash
python3 skill/location-page-brief/scripts/build_brief.py build --notes samples/briefs/<slug>-notes.json --location <LOCATION_ID> --serp samples/serp/<slug>.json --pages samples/pages/<slug>.json --out-dir samples/briefs
```
If it refuses, fix the notes and run it again. It writes `<brief_id>.json` and `<brief_id>.md`.

### 6. Ask for approval
Show the person the markdown brief (or the key parts: intent, outline, questions, length, missing facts). Ask: approve, change, or stop. Make any changes in the notes and rebuild.

### 7. Hand off to n8n (only after "approve")
Run the n8n workflow **"Harborline demo: Brief Intake (SAMPLE DATA)"** (ID `YOUR-BRIEF-INTAKE-WORKFLOW-ID`) with the n8n MCP tool `n8n_test_workflow`: `method: "direct"`, `triggerNodeName: "Approved brief in"`, `data: {"approved_by": "<person's name>", "brief_json": "<the brief JSON file's contents as one string>"}`.

Then read the run with `n8n_executions` (mode `filtered`, nodes `Accepted` and `Rejected`). Accepted: tell the person the brief is in the Briefs tab as `approved`. The production line, **"Harborline demo: Content Pipeline (SAMPLE DATA)"** (ID `YOUR-CONTENT-PIPELINE-WORKFLOW-ID`), is normally switched off: the draft is written when someone clicks Execute workflow on it in n8n (about 2 to 3 cents a page), or within 15 minutes only if it has been switched on. Check with `n8n_get_workflow` (mode `minimal`, field `active`) before saying which. Rejected: show the reasons; nothing was written.

### 8. Refresh the dashboard (after the pipeline has drafted the page)
```bash
python3 dashboard/refresh.py
```
Reads the live Google Sheet with the `gws` command (read-only), saves a new snapshot, builds a preview page for each new draft in `samples/drafts/`, and rebuilds `dashboard/index.html`. Open it with the `seo-dashboard` launch config: http://127.0.0.1:8791/dashboard/

## What this skill never does
- Writes the page itself (that's the n8n workflow, with review after).
- Invents facility facts, prices or promotions.
- Publishes anything.
