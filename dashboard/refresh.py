#!/usr/bin/env python3
"""Refresh the dashboard from the live Google Sheet in one step.

1. Reads the Locations, Briefs, Review Queue and Run Log tabs with the `gws` command
   (your own Google sign-in; no keys are stored in this repo). Read-only.
2. Saves them to dashboard/data/sheet-snapshot.json.
3. For each new real draft, saves its text to samples/drafts/ and builds its preview page.
4. Rebuilds dashboard/index.html.

Run: python3 dashboard/refresh.py
"""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SHEET_ID = "YOUR-GOOGLE-SHEET-ID"
TABS = ["Locations", "Briefs", "Review Queue", "Run Log"]
HERE = Path(__file__).resolve().parent
BUILD = HERE.parent
DRAFTS = BUILD / "samples" / "drafts"
RENDER = BUILD / "skill" / "location-page-brief" / "scripts" / "render_preview.py"


def read_tab(tab):
    params = json.dumps({"spreadsheetId": SHEET_ID, "range": f"'{tab}'!A:Z"})
    out = subprocess.run(["gws", "sheets", "spreadsheets", "values", "get", "--params", params],
                         capture_output=True, text=True)
    data = json.loads(out.stdout or "{}")
    if out.returncode or "error" in data:
        sys.exit(f"Could not read the '{tab}' tab: {data.get('error', out.stderr.strip())}")
    head, *rows = data.get("values", [[]])
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in rows if any(r)]


def trim_brief(text):
    b = json.loads(text)
    return {
        "search_intent": b["search_intent"],
        "target_word_count": b["target_word_count"],
        "title_suggestion": b.get("title_suggestion", ""),
        "missing_facts": b.get("missing_facts", []),
        "outline_h2": [s["h2"] for s in b.get("outline", [])],
    }


def is_test(row):
    return "TEST" in row["brief_id"] or "planted bad draft" in row.get("model", "")


def save_draft(row):
    stem = re.sub(r"-r\d+$", "", row["draft_id"])
    if is_test(row) or not row.get("draft_markdown") or list(DRAFTS.glob(stem + "*")):
        return None
    flags = [f'"{" ".join(q.split())}": {why.strip()}' for q, why in re.findall(r'"(.+?)": ([^\n]+)', row["ai_claim_flags"], re.S)]
    issues = row["issues"].strip().replace("\n", "; ") if row["issues"].strip() not in ("", "none") else "none"
    header = (
        f"<!-- SAMPLE DATA. Copied from the Review Queue tab, n8n run #{row['run_id']} ({row['created_at'][:10]}). "
        "Made-up brand and location.\n"
        f"Audit score {row['audit_score']}, {row['blocking_issues']} blocking. Rule issues: {issues}.\n"
        f"AI claim check flagged {len(flags)}:\n" + "".join(f"- {l}\n" for l in flags) +
        f"Cost: ${row['cost_usd']}. -->\n\n"
    )
    md = DRAFTS / f"{stem}.md"
    md.write_text(header + row["draft_markdown"].strip() + "\n")
    subprocess.run([sys.executable, str(RENDER), "--draft", str(md)], check=True, capture_output=True)
    return md.with_suffix(".html").name


tabs = {t: read_tab(t) for t in TABS}
for b in tabs["Briefs"]:
    b["brief"] = trim_brief(b.pop("brief_json"))
latest = {}
for r in tabs["Review Queue"]:
    if r["created_at"] >= latest.get(r["brief_id"], {}).get("created_at", ""):
        latest[r["brief_id"]] = r
new_previews = [p for p in (save_draft(r) for r in latest.values()) if p]
for r in tabs["Review Queue"]:
    r.pop("draft_markdown", None)

now = datetime.now().astimezone()
snapshot = {
    "sheet": "Harborline demo: content pipeline (SAMPLE DATA)",
    "sheet_id": SHEET_ID,
    "sample_data": True,
    "captured_at": now.strftime("%Y-%m-%d %-I:%M %p"),
    "source": f"Read from the live Google Sheet by dashboard/refresh.py on {now.strftime('%Y-%m-%d at %-I:%M %p')}. "
              "Brief text trimmed to the fields the dashboard uses; draft text kept in samples/drafts/.",
    "tabs": tabs,
}
(HERE / "data" / "sheet-snapshot.json").write_text(json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n")
subprocess.run([sys.executable, str(HERE / "build_dashboard.py")], check=True, cwd=HERE)
print(f"Rows read: {', '.join(f'{t} {len(v)}' for t, v in tabs.items())}.")
print(f"New preview pages: {', '.join(new_previews) or 'none'}.")
