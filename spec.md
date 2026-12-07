# Spec: AI content pipeline for self-storage location pages (demo)

Written 2026-12-04. Portfolio demo build. Sample data only: a made-up brand, Harborline Self Storage, with four invented locations in `data/locations.json`.

## The idea in one line

A person does the judgment work with Claude (research and brief), the automation does the repeatable work (draft and audit), and a person approves at the end. Nothing ever publishes.

## Stages

| Stage | Who | Where | Output |
|---|---|---|---|
| 1. Research | Claude Code skill, with a person | `skill/location-page-brief/` | Top Google results, People Also Ask, headings and main points of the ranking pages |
| 2. Brief | Claude Code skill, person approves | same | Brief as JSON and markdown. On approval, sent to the Briefs tab |
| 3. Draft | n8n | "Harborline demo: Content Pipeline" | Draft written only from the brief's facts, with `[NEEDS FACT: ...]` where a fact is missing |
| 4. Audit | n8n | same | Rules checks plus one AI check, score out of 100, list of issues |
| 5. Review queue | n8n writes, a person decides | Google Sheet, Review Queue tab | Status "AI draft, needs review". A reviewer sets "Approved, ready" or "Changes requested". Approval only marks it ready |

## Data

One Google Sheet, "Harborline demo: content pipeline (SAMPLE DATA)", with four tabs:

- **Locations:** one row per location, loaded from `data/locations.json`. The source of truth for required facts.
- **Briefs:** one row per approved brief: `brief_id`, `submitted_at`, `location_id`, `keyword`, `city`, `status` (`approved`, `drafting`, `drafted`, `failed`), `approved_by`, `brief_json`, `run_id`, `note`.
- **Review Queue:** one row per draft: ids, keyword, title, meta description, word count, audit score, issues, AI claim flags, needs-fact count, status, reviewer, draft text, model, cost, run ID.
- **Run Log:** one row per production run: briefs found, drafted, failed, cost.

## Stage 1 and 2: the skill

Input: keyword and city (and optionally an existing page URL or file for a gap check).

1. Match the city to a location in `data/locations.json`. No match: stop and say so (the skill never writes a page for a location it has no facts for).
2. Search Google with the Apify actor `apify/google-search-scraper`: one query, one results page, US, English. Saves organic results and People Also Ask.
3. Read the top organic pages for free with a local script (plain HTTP, no browser): title, meta description, H1 to H3, word count, short section text. Pages that block are listed as blocked. Apify's page scraper or Firecrawl is used only if too few pages can be read, and the skill says why first.
4. Claude writes the judgment parts: search intent, outline (4 to 7 sections), questions to answer, target length, title and meta suggestions, content ideas, and an optional gap list against an existing page.
5. A script adds the required facts **copied from the location data, never written by the model**, lists missing facts, checks the brief against the schema (lengths, section count, no prices), and writes JSON and markdown to `samples/briefs/`.
6. The person reads the brief and says approve (or edits). Only then does the skill send it to the n8n intake webhook, which checks it again and appends it to the Briefs tab with status `approved`.

## Stage 3 to 5: the n8n workflow

Runs every 15 minutes when active (and on demand for testing). Takes up to 3 `approved` briefs per run.

1. Marks each brief `drafting` before any AI call, so a brief can't be drafted twice.
2. Looks up the location row from the Locations tab.
3. **Draft:** one call to Claude Sonnet 5.5 through OpenRouter (same credential as the lead qualifier build). The prompt gives only the brief and the location facts and says: use only these facts, never mention prices, specials or discounts, write `[NEEDS FACT: field]` where a fact is missing, follow the outline's H2s, start with the label line `AI DRAFT: needs human review before external use`.
4. **Audit, rules (no AI):**
   - every outline section present as an H2
   - street, city, state, ZIP and phone match the Locations tab exactly; no other street address or phone number in the text
   - no prices or promotions (dollar amounts, "% off", "free month", "special", "discount", "promo")
   - title 30 to 60 characters, meta description 120 to 160 characters
   - links: links to the made-up site must be on the allowed page list; any other link must answer with HTTP 200
   - similarity to the other locations' drafts in the queue (word 5-gram overlap); over 30% is flagged
   - the AI draft label is present
   - word count within the brief's range
   - `[NEEDS FACT]` markers counted and listed (not an error, a reviewer task)
5. **Audit, AI:** one call to Claude Haiku 5.5 that lists any claim in the draft that can't be traced to the brief or location facts.
6. **Score:** starts at 100, minus points per issue (weights in the workflow's Overview note). Rule failures that would be harmful if published (wrong address, a price or promo, missing AI label) are marked **blocking**.
7. Appends the draft to the Review Queue with status "AI draft, needs review", marks the brief `drafted`, writes the run log with cost (from OpenRouter's reported cost).
8. **Failure:** the error workflow sends an alert email (Gmail, the verified alert path) and marks the brief `failed`.

## Test hooks

- A brief whose `test_mode` is `bad_draft` skips the drafting call and audits a planted bad draft instead: copied from another location's draft with the city swapped, a wrong street address, an invented "$1 first month" promotion, one outline section removed, the AI label removed and a dead external link. Used to prove the audit catches each one.
- `test_mode` `fail` forces an error in the draft step to prove the alert.

## Out of scope (next steps)

Rank tracking, CMS publishing, images, keyword volume data, editing drafts in a CMS, multi-language.
