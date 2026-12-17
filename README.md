# AI content pipeline for location pages (portfolio demo)

**Portfolio demo, not production.** Given a keyword and a city, it researches the top Google results, writes an SEO brief with a person, then drafts and audits a location page and puts it in a review queue. It runs on a made-up self-storage brand, Harborline Self Storage, with four invented locations.

![Content pipeline dashboard showing briefs by status, average cost per draft and two drafts with audit scores](docs/images/dashboard.png)

*Read-only dashboard of the test runs. The storage brand and its locations are made up.*

**The idea:** a person does the judgment work with Claude (research and brief), n8n does the repeatable work (draft and audit), and a person approves at the end. **Nothing ever publishes.**

**Status: built and tested 2026-12-04.** The skill ran end to end on 3 keyword/city pairs (one of them a gap check against an existing page). The n8n pipeline drafted and audited all three, a planted bad draft was caught (score 0, 4 blocking issues), and a forced failure on a live run sent the alert email and marked the brief failed. The pipeline is switched off and runs only when started by hand.

**What is real and what is sample data.** Harborline Self Storage and its locations are made up (`data/locations.json`). The Google searches, the competitor pages that were read, the Claude calls, the costs and the test runs are real. Competitor pages were only read, never copied into drafts. One competitor's brand name in the Plano search samples was replaced with a placeholder. No real company's site uses this.

**Not in this repo:** the live Google Sheet, n8n credentials and keys. The workflow exports use placeholders (`YOUR-GOOGLE-SHEET-ID`, `YOUR-...-CREDENTIAL-ID`, `you@example.com`); see "Run it yourself".

Spec: [spec.md](spec.md). Dated prices and platform facts: [api-notes.md](api-notes.md).

## Pieces

| Piece | Where |
|---|---|
| Location data (source of truth, sample) | [data/locations.json](data/locations.json) |
| Claude Code skill (stages 1 and 2) | [skill/location-page-brief/](skill/location-page-brief/), copied or linked into `~/.claude/skills/location-page-brief` |
| Google Sheet | "Harborline demo: content pipeline (SAMPLE DATA)", private. Tabs: About, Locations, Briefs, Review Queue, Run Log. Recreate it with `workflows/sheet-setup-one-time.json` |
| Brief intake (hand-off from the skill) | n8n "Harborline demo: Brief Intake (SAMPLE DATA)". Export: [workflows/brief-intake.json](workflows/brief-intake.json) |
| Content pipeline (stages 3 to 5) | n8n "Harborline demo: Content Pipeline (SAMPLE DATA)", **off** (run it with Execute workflow, or switch it on for the 15-minute schedule). Export: [workflows/content-pipeline.json](workflows/content-pipeline.json) |
| Dashboard (read-only, local) | [dashboard/index.html](dashboard/index.html), built by `dashboard/build_dashboard.py` from a saved Sheet snapshot (`dashboard/data/sheet-snapshot.json`). Refresh it after a pipeline run with `python3 dashboard/refresh.py`: reads the live Sheet through the `gws` command (read-only, your own Google sign-in, no keys in the repo), builds preview pages for new drafts, and rebuilds the page. Open it from a local web server, for example `python3 -m http.server 8791`, then http://127.0.0.1:8791/dashboard/ |
| Error alert | n8n "Harborline demo: Error Alert (SAMPLE DATA)", on. Export: [workflows/error-alert.json](workflows/error-alert.json) |
| n8n folder | "📦 Harborline SEO Pipeline (Portfolio Build)" holds the three workflows above |
| Reset helper (testing) | Deleted from n8n on 2026-12-06. Export kept: [workflows/reset-brief-helper.json](workflows/reset-brief-helper.json) (import it to re-run a test brief) |
| Sheet setup (one-time, already run) | Deleted from n8n on 2026-12-06 after building the sheet. Export kept: [workflows/sheet-setup-one-time.json](workflows/sheet-setup-one-time.json) |
| Intake lock key (in n8n) | a Header Auth credential whose value no one holds, so the webhook can only be started through n8n's MCP server |
| Models | Claude Sonnet 5.5 (drafts) and Claude Haiku 5.5 (claim check) through OpenRouter, credential "OpenRouter Bearer" |
| Google search | Apify actor `apify/google-search-scraper`, 1 results page per search |

Samples: [samples/serp/](samples/serp/) (search results), [samples/pages/](samples/pages/) (what was read from the ranking pages, plus the made-up existing Aurora page), [samples/briefs/](samples/briefs/) (notes, JSON and readable briefs), [samples/drafts/](samples/drafts/) (three drafts and the planted bad draft test).

## How it works

### Stage 1 and 2: the skill (a person plus Claude)

Say "brief for climate controlled storage in Plano" (or run `/location-page-brief`).

1. **Match the location** in the location data. No match, no brief: there are no facts to write from.
2. **Search Google** with Apify (one results page, about $0.003): top results and People Also Ask.
3. **Read the ranking pages for free** with a local script (plain web requests, no browser): title, meta description, H1 to H3, word count, short section text. Pages that block bots are listed as blocked. A paid reader is used only if too few pages can be read, and only after saying why and what it costs.
4. **Claude writes the judgment parts** with the person: search intent, outline (4 to 7 sections), questions to answer, target length (based on the ranking pages' word counts), title and meta suggestions, content ideas from People Also Ask and competitor topics, and for a gap check, what the existing page is missing or gets wrong.
5. **A script builds the brief.** Required facts (address, phone, hours, unit sizes, features) are **copied from the location data, never written by the model.** Missing facts are listed. The script refuses notes that mention a price or promotion, contain a phone number, name another location's city, or break the length and section limits.
6. **The person approves.** Only then does the skill hand the brief to n8n through n8n's MCP server. The intake workflow checks the brief's facts against the Locations tab again (a brief with a wrong street address was rejected in testing) and adds it to the Briefs tab with status `approved`.

### Stage 3 to 5: the n8n pipeline (the repeatable part)

1. **Pick up** up to 3 `approved` briefs. Each is set to `drafting` with the run ID before any AI call, so it can't be drafted twice.
2. **Draft** with Claude Sonnet 5.5 from the brief and the Locations tab only. Rules in the prompt: no facts beyond the sheet, no prices or promotions, `[NEEDS FACT: field]` where a fact is missing, the outline's headings in order, the label line `AI DRAFT: needs human review before external use` at the top.
3. **Audit, ten plain rules:** every outline section present; street, city, state, ZIP and phone match the sheet; no other street address, phone number or location city; only unit sizes this location has; no prices or promotions (title and meta included); title 30 to 60 and meta 120 to 160 characters; links to the site must be on the allowed list and any other link must answer (fetched live); under 30% wording overlap with other locations' drafts; AI label present; length in range; missing-fact markers counted.
4. **Audit, one AI pass:** Claude Haiku 5.5 lists claims in the draft it can't trace to the facts (structured output, so the reply is always machine-readable).
5. **Score:** 100, minus 25 per blocking issue, 10 per major, 3 per minor, 5 per unsupported claim (up to 20). Blocking means harmful if published: wrong address, phone or city, an invented unit size, a price or promotion, a missing AI label.
6. **Review Queue:** the draft, score, blocking count, issues, AI flags, needs-fact count, title, meta, word count, model and cost go to the Review Queue tab with status **"AI draft, needs review"**. The brief becomes `drafted`. One Run Log row per run with the run's real cost (from OpenRouter's reply).
7. **A person reviews** and sets the status to "Approved, ready" or "Changes requested" (a dropdown in the sheet). Approval only marks the draft ready. There is no publishing step anywhere.
8. **On failure,** the error workflow sends an alert email (Gmail, the verified alert path) and marks the brief `failed`.

## Test log (2026-12-04)

**Skill (stages 1 and 2)**

| Test | Result |
|---|---|
| "climate controlled storage" in Plano, TX | Apify run `AMtWbwEHdD56xFdc9`: 8 results, 4 People Also Ask. Read 4 of 7 pages for free (Yelp and StorageCafe answered 403, Facebook 400; one result was skipped on purpose). Finding: the top 8 are all directories that lead with prices and move-in deals; none explains what climate control is for, which became an outline section. Brief built, 6 sections, 700 to 1,000 words |
| "boat and RV storage" in Mesa, AZ | Apify run `aCDj5YD6JVjHS9Aln`: 8 results, 4 People Also Ask. Read 7 of 8 for free. Brief built, 6 sections, 600 to 900 words. The brief checker refused the first notes because they mentioned Plano; fixed and rebuilt |
| Gap check: "self storage" in Aurora, CO against a made-up existing page | Apify run `nqXzJsQQV0QDrScjr`: 8 results. Read 2 of 8 for free (Yelp, SpareFoot and Facebook block bots); no paid reader used. Gap list: a 10x30 unit the location doesn't have, missing gate hours, a 44-character meta description, 3 headings and 254 words, no size help, no FAQ, no rent-online link. Brief built with `gate_hours` listed as missing |
| Location with no data ("Austin") | Refused: "No location in the data for Austin. Stop: there are no facts to write from." |
| Brief with a price in the notes | Refused: "model text mentions a price or promotion: '$1'" |
| Brief whose title names the wrong city | Refused: "title suggestion doesn't name Aurora" and "notes name another location's city: Plano" |
| Intake: brief with a tampered street address (run #106579) | Rejected, nothing written: "required fact street does not match the Locations tab" |
| Intake: the three real briefs (#106580, #106584, #106587) | Accepted into the Briefs tab. For this test run the briefs were approved by Claude, marked "Claude (test run)" in the sheet. In the live demo a person approves |

**Pipeline (stages 3 to 5)**

| Run | Test |
|---|---|---|
| #106581 | First Plano draft | OpenRouter refused: Claude Sonnet 5.5 requires reasoning and the request turned it off (a setting copied from another build). $0. Fixed: reasoning effort low |
| #106583 | Plano again | Draft written ($0.0193), then the audit step failed: n8n's code sandbox has no `URL` parser. Fixed with a pattern match. The draft was lost |
| #106586 | Plano and Mesa | Both drafted and audited, 0 blocking, score 77 each. Each came in short of its length range. The AI check listed some claims it said were supported. Fixed: prompt gives a target length; the check lists only unsupported claims |
| #106590 | Plano, Mesa and Aurora in one run | 3 drafts in 16 seconds, $0.0591. Scores: Plano 87, Aurora 80, Mesa 77; 0 blocking. Aurora shows `[NEEDS FACT: gate_hours]` twice, as intended. Plano's AI check gave an answer, then "corrected" itself in plain text, so the reply couldn't be read; the draft was flagged "AI check failed, review by hand" (the safety net worked). Fixed: structured output on the AI check, and the reader takes the last answer |
| #106593 | Planted bad draft, plus Plano with the new AI check | Bad draft caught (score 0). The same wrong phone was listed 3 times and the AI check ran out of room (800 tokens) on so many problems. Plano draft: 77, 0 blocking, 4 AI flags, structured output worked. Fixed: duplicate issues merged, AI check room raised to 2,500 tokens |
| #106598 (production run) and #106599 (error workflow) | **Forced failure** (brief row 5 set to `test_mode: fail`, which sends an unknown model name) | OpenRouter refused the model twice (one retry), the run stopped at "Draft with Claude", and the error workflow sent an alert email (checked in the sending mailbox: workflow, failed step, error, run link) and set the brief to `failed` with the note "Failed at Draft with Claude: Bad request". $0 |
| #106595 | **Planted bad draft, final** | **Score 0, 4 blocking, 19 rule issues, 20 AI flags.** Caught every planted problem: wrong street, another location's phone, invented promotion ("$1 first month", "50% off", "Best Prices", "First Month Free", "Cheap"), missing AI label, missing sections, title 79 and meta 23 characters, a dead link (404, fetched live), two unapproved links, 68% copied from the Aurora draft. The AI check also caught what no rule covers: copied office hours, landmarks, "packing supplies sold" and "uncovered parking" that this location doesn't have, a wrong ZIP and a wrong facility name. Details: [samples/drafts/DR-HL-PLANO-01-106595-planted-bad-draft.md](samples/drafts/DR-HL-PLANO-01-106595-planted-bad-draft.md) |

Drafts in the Review Queue overlap each other by 2 to 4% (5-word sequences, city names removed): Plano and Mesa 3.6%, Plano and Aurora 3.2%, Mesa and Aurora 1.8%. The planted copy scored 68%.

The Review Queue keeps every draft from every run (8 rows), so earlier versions are still there as history. Checked by reading the sheet back (run #106596, which found no approved briefs and stopped without spending anything): 4 briefs, all `drafted` with a note pointing at their draft; 8 Review Queue rows, all "AI draft, needs review". That check found one bug: the bad draft and the Plano draft from run #106593 had the same draft ID. Draft IDs now include the brief's row (`DR-HL-PLANO-01-106593-r5`); checked with a local run of the step, not yet with a live run.

## Real cost

Every figure is from Apify's run record or OpenRouter's reply, added up with a script.

| Item | Cost |
|---|---|
| One Google search (Apify, 1 results page + run start) | $0.00255 |
| One drafted and audited page (Sonnet draft + Haiku check), 6 finished pages | $0.0195 on average ($0.0178 to $0.0205) |
| Of that, the AI claim check | $0.0004 to $0.0005 per page |
| Planted bad draft (claim check only) | $0.0009 |
| **Everything spent building and testing this demo** | **$0.1455** ($0.0077 Apify + $0.1379 OpenRouter, including $0.0193 lost to the audit bug) |

So one location page from search to review queue costs about **2 cents**, plus the person's review time. The skill's own reasoning runs in Claude Code and isn't counted here.

## Known limits

- **Demo, not production.** Made-up brand and locations; the site links (`example.com/...`) don't exist, so they're checked against an allowed list instead of being fetched. External links are fetched live.
- **The pipeline is off.** Start it with Execute workflow in n8n. Switched on, it checks every 15 minutes and spends only when a brief is `approved` (about 2 cents a page, up to 3 per run). The failure email fires only on scheduled (production) runs, not on Execute workflow runs.
- **The failure email was checked in the sending mailbox,** not in the receiving inbox.
- **The brief approvals in testing were made by Claude** (marked as such in the Briefs tab), because no person was present for that test run. The approval step itself is the person saying "approve" in the skill.
- **Drafts often come in a little short** of the brief's word range (548 to 689 words in testing). The audit flags it as minor; a reviewer can ask for more or accept it.
- **The AI claim check is a second opinion, not a judge.** It flags reasonable general statements ("storage units aren't for living in") and now and then contradicts itself. Its flags cost 5 points each (up to 20), so they never outweigh the rules.
- **Similarity is checked only against drafts already in the queue,** not against other drafts in the same run or against competitors' pages.
- **Address rules are pattern-based.** They catch street addresses and phone numbers in common formats; an address written out differently could slip past the rules (the AI check is the backstop).
- **Free page reading is limited.** Yelp, Facebook and SpareFoot block plain requests; Aurora had only 2 of 8 pages readable. No browser rendering.
- **Google Sheets access goes through the Drive credential** because n8n's "Google Sheets account" credential needs reconnecting (run #106577). Reconnecting it would let the workflows use n8n's own Google Sheets node.
- **Search is US, English, desktop, not location-targeted** (no exact-city search setting), one results page.
- Python on macOS can need the system certificate file to fetch pages; the reader script handles that.

## Run it yourself

Needs Python 3, Claude Code, an n8n instance, an Apify account and an OpenRouter key.

1. Copy `skill/location-page-brief/` into `~/.claude/skills/` and open this repository in Claude Code.
2. In n8n, create credentials: Google Drive OAuth2 (the workflows call the Sheets API with it), OpenRouter as Header Auth (`Authorization: Bearer <key>`), Gmail OAuth2 for the alert, and a Header Auth credential with a long random value for the intake lock.
3. Import `workflows/sheet-setup-one-time.json`, attach the Drive credential, and run it once to create the Google Sheet. Put the new sheet's ID in place of `YOUR-GOOGLE-SHEET-ID` in the other workflow exports and in `dashboard/refresh.py`.
4. Import `brief-intake.json`, `content-pipeline.json` and `error-alert.json`. Replace the `YOUR-...-CREDENTIAL-ID` placeholders by picking your credentials in each node, set the alert address in place of `you@example.com`, and set the content pipeline's error workflow to the imported error alert.
5. In Claude Code, say "brief for climate controlled storage in Plano". The skill researches, writes the brief and asks you to approve it, then hands it to the intake workflow through n8n's MCP server.
6. Run the content pipeline with Execute workflow and read the draft in the Review Queue tab.

The scripts under `skill/location-page-brief/scripts/` and `dashboard/` run with plain Python 3 and no extra packages.

## Next steps (not built)

Rank tracking, CMS publishing (behind the approval status), images, keyword volume data, reading pages that block bots (browser rendering), location-targeted search, and similarity against competitors' pages.

## Changes

- 2026-12-04: Canvas grouped into 7 stage notes plus an overview (n8n-grouping skill); pipeline switched off.
- 2026-12-04: Pipeline switched on for a test; forced failure proved the email alert and the `failed` status (runs #106598, #106599).
- 2026-12-04: Built and tested (skill, sheet, intake, pipeline, error alert, reset helper).
