"""Build dashboard/index.html from the saved Sheet snapshot (dashboard/data/sheet-snapshot.json).

Read-only: never writes to the Sheet or n8n. Every number on the page is computed here from the snapshot.
Run: python3 build_dashboard.py
"""
import html
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRAFTS = HERE.parent / "samples" / "drafts"
snap = json.loads((HERE / "data" / "sheet-snapshot.json").read_text())
tabs = snap["tabs"]
locations = {l["location_id"]: l for l in tabs["Locations"]}
briefs = tabs["Briefs"]
queue = tabs["Review Queue"]
runs = tabs["Run Log"]

e = lambda s: html.escape(str(s))
money = lambda x: f"${x:,.4f}"
FLOW = ["approved", "drafting", "drafted"]
SEVERITY = ["BLOCKING", "MAJOR", "MINOR", "INFO"]


def when(iso):
    d = datetime.fromisoformat(iso)
    return d.strftime("%b %-d, %-I:%M %p")


def is_test(row):
    return "TEST" in row["brief_id"] or "planted bad draft" in row.get("model", "")


def flag_count(text):
    text = (text or "").strip()
    return 0 if text in ("", "none") else len(re.findall(r'^"', text, flags=re.M))


def issues_of(text):
    text = (text or "").strip()
    out = []
    for line in ([] if text in ("", "none") else text.split("\n")):
        m = re.match(r"(BLOCKING|MAJOR|MINOR|INFO):\s*(.*)", line.strip())
        if m:
            out.append((m.group(1), m.group(2)))
    out.sort(key=lambda i: SEVERITY.index(i[0]))
    return out


def preview_for(draft_id):
    stem = re.sub(r"-r\d+$", "", draft_id)
    for p in sorted(DRAFTS.glob(stem + "*.html")):
        return p.name, "View page"
    for p in sorted(DRAFTS.glob(stem + "*.md")):
        return p.name, "View test write-up"
    return None, None


def approver(text):
    return "Claude, test run" if text.startswith("Claude") else text


def brief_of(row):
    return next(b for b in briefs if b["brief_id"] == row["brief_id"])


# Latest draft per brief is the current one; older rows are history.
latest = {}
for r in queue:
    if r["brief_id"] not in latest or r["created_at"] > latest[r["brief_id"]]["created_at"]:
        latest[r["brief_id"]] = r
current = sorted(latest.values(), key=lambda r: r["created_at"])
real_current = [r for r in current if not is_test(r)]
test_current = [r for r in current if is_test(r)]
history = sorted([r for r in queue if r not in current], key=lambda r: r["created_at"])

status_counts = Counter(b["status"] for b in briefs)
run_total = sum(float(r["total_cost_usd"]) for r in runs)
queue_total = sum(float(r["cost_usd"]) for r in queue)
avg_page = sum(float(r["cost_usd"]) for r in real_current) / len(real_current)
blocking_real = sum(int(r["blocking_issues"]) for r in real_current)


# ---------- pieces ----------
def draft_card(r):
    test = is_test(r)
    b = brief_of(r)
    loc = locations[r["location_id"]]
    score = int(r["audit_score"])
    blocking = int(r["blocking_issues"])
    flags = flag_count(r["ai_claim_flags"])
    tone = "bad" if score < 50 else ("ok" if score < 80 else "good")
    issues = issues_of(r["issues"])
    sev = Counter(s for s, _ in issues)
    if issues:
        chips = "".join(f'<span class="chip c-{s.lower()}">{sev[s]} {s.lower()}</span>' for s in SEVERITY if sev[s])
        shown = issues[:3]
        lis = "".join(f'<li><span class="dot c-{s.lower()}"></span>{e(t)}</li>' for s, t in shown)
        if len(issues) > len(shown):
            lis += f'<li class="more">{len(issues) - len(shown)} more in the Sheet</li>'
        issue_html = f'<div class="chips">{chips}</div><ul class="issues">{lis}</ul>'
    else:
        issue_html = '<p class="clean">No rule issues</p>'
    href, label = preview_for(r["draft_id"])
    button = f'<a class="btn" href="../samples/drafts/{e(href)}">{label} <span aria-hidden="true">&rarr;</span></a>' if href else ""
    tw = b["brief"]["target_word_count"]
    words = int(r["word_count"])
    in_range = tw["min"] <= words <= tw["max"]
    return f"""<article class="draft{' test' if test else ''}">
<header class="d-head">
<div><h3>{e(loc['city'])}, {e(loc['state'])}</h3><p class="kw">{e(r['keyword'])}</p></div>
<div class="ring {tone}" style="--p:{score}"><b>{score}</b><span>score</span></div>
</header>
<div class="metrics">
<div class="m{' alert' if blocking else ''}"><b>{blocking}</b><span>blocking</span></div>
<div class="m"><b>{flags}</b><span>AI flags</span></div>
<div class="m{'' if in_range else ' soft'}"><b>{words:,}</b><span>words</span></div>
<div class="m"><b>{money(float(r['cost_usd']))}</b><span>cost</span></div>
</div>
<p class="target">Target {tw['min']:,} to {tw['max']:,} words{'' if in_range else ' (outside range)'}</p>
{issue_html}
<footer class="d-foot">
<span class="status">{e(r['status'])}</span>
{button}
</footer>
</article>"""


flow_html = '<span class="arrow" aria-hidden="true">&rarr;</span>'.join(
    f'<div class="stage st-{s}"><b>{status_counts.get(s, 0)}</b><span>{s.capitalize()}</span></div>' for s in FLOW
)
failed_n = status_counts.get("failed", 0)
failed_tests = sum(1 for b in briefs if b["status"] == "failed" and is_test(b))
failed_note = " (forced-failure test)" if failed_n and failed_n == failed_tests else ""
other = sorted(set(status_counts) - set(FLOW) - {"failed"})
other_html = "".join(f'<div class="stage"><b>{status_counts[s]}</b><span>{e(s)}</span></div>' for s in other)

kpis = [
    (str(len(real_current)), "drafts waiting for review"),
    (str(blocking_real), "blocking issues in those drafts"),
    (money(avg_page), "average cost per draft"),
    (money(run_total), "total pipeline spend"),
]
kpi_html = "".join(f'<div class="kpi"><b>{e(v)}</b><span>{e(t)}</span></div>' for v, t in kpis)

brief_rows = []
for b in briefs:
    bj = b["brief"]
    tw = bj["target_word_count"]
    test = is_test(b)
    missing = ", ".join(bj["missing_facts"]) if bj["missing_facts"] else "None"
    brief_rows.append(
        f"<tr{' class=test' if test else ''}>"
        f"<td><b>{e(b['city'])}, {e(locations[b['location_id']]['state'])}</b>"
        f"{'<span class=tag>Test brief</span>' if test else ''}</td>"
        f"<td>{e(b['keyword'])}</td><td>{e(bj['search_intent']['type'])}</td>"
        f"<td class=n>{tw['min']:,} to {tw['max']:,}</td><td class=n>{len(bj['outline_h2'])}</td>"
        f"<td>{e(missing)}</td><td title=\"{e(b['approved_by'])}\">{e(approver(b['approved_by']))}</td>"
        f"<td><span class='pill p-{e(b['status'])}'>{e(b['status'])}</span></td></tr>"
    )

hist_rows = "".join(
    f"<tr><td>{e(r['draft_id'])}{' <span class=tag>Test</span>' if is_test(r) else ''}</td><td>{e(when(r['created_at']))}</td>"
    f"<td class=n>{int(r['audit_score'])}</td><td class=n>{int(r['blocking_issues'])}</td>"
    f"<td class=n>{int(r['word_count']):,}</td><td class=n>{money(float(r['cost_usd']))}</td></tr>"
    for r in history
)

run_rows = "".join(
    f"<tr><td><b>#{e(r['run_id'])}</b></td><td>{e(when(r['started_at']))}</td>"
    f"<td class=n>{int(r['briefs_found'])}</td><td class=n>{int(r['drafted'])}</td><td class=n>{int(r['failed'])}</td>"
    f"<td class=n>{money(float(r['total_cost_usd']))}</td><td class=note>{e(r['note'])}</td></tr>"
    for r in runs
)
check = "matches" if abs(run_total - queue_total) < 1e-9 else f"differs from the Review Queue total ({money(queue_total)})"

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Harborline content pipeline: dashboard (demo, sample data)</title>
<style>
:root{{--ink:#1d2430;--text:#333c4a;--muted:#5b6575;--line:#e3e6eb;--bg:#f6f7f9;--accent:#0f5c8c;
--red:#b42318;--red-bg:#fdecea;--amber:#8a4b00;--amber-bg:#fff4e5;--green:#1d7a46;--green-bg:#e6f4ec;--blue-bg:#e8f1f8}}
*{{box-sizing:border-box}}
body{{margin:0;font:16px/1.55 -apple-system,system-ui,'Segoe UI',sans-serif;color:var(--text);background:var(--bg);-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1180px;margin:0 auto;padding:0 24px}}
b{{color:var(--ink)}}
.banner{{background:var(--ink);color:#e9edf2;font-size:14px;padding:10px 0}}.banner strong{{color:#ffd76a}}
.top{{padding:32px 0 8px;display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap}}
.top h1{{font:700 32px/1.15 Georgia,'Iowan Old Style',serif;color:var(--ink);margin:0 0 8px}}
.top p{{margin:0;max-width:640px;color:var(--muted)}}
nav{{display:flex;gap:6px;flex-wrap:wrap}}
nav a{{font-size:14px;color:var(--accent);text-decoration:none;padding:6px 12px;border:1px solid var(--line);border-radius:99px;background:#fff}}
nav a:hover{{border-color:var(--accent)}}
section{{margin-top:40px;scroll-margin-top:16px}}
.s-head{{display:flex;justify-content:space-between;align-items:baseline;gap:16px;margin-bottom:14px;flex-wrap:wrap}}
h2{{font:700 21px/1.3 -apple-system,system-ui,sans-serif;color:var(--ink);margin:0}}
.s-head p{{margin:0;color:var(--muted);font-size:15px}}
.overview{{display:grid;grid-template-columns:1.1fr 1fr;gap:16px;margin-top:24px}}
.box{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 22px}}
.box h4{{margin:0 0 14px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}}
.flow{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
.stage{{flex:1;min-width:92px;background:var(--bg);border-radius:10px;padding:12px 14px}}
.stage b{{display:block;font-size:30px;line-height:1.1}}.stage span{{color:var(--muted);font-size:14px}}
.st-drafted{{background:var(--green-bg)}}.st-drafted b{{color:var(--green)}}
.arrow{{color:#a3abb8;font-size:20px}}
.failed{{margin-top:12px;font-size:14px;color:var(--muted)}}.failed b{{color:var(--red)}}
.kpis{{display:grid;grid-template-columns:1fr 1fr;gap:18px 24px}}
.kpi b{{display:block;font-size:26px;line-height:1.15}}.kpi span{{color:var(--muted);font-size:14px}}
.drafts{{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:18px}}
.draft{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 22px;display:flex;flex-direction:column;gap:14px}}
.draft.test{{background:#fffaf2;border-color:#f0cf9f}}
.d-head{{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}}
.d-head h3{{margin:0;font-size:20px;color:var(--ink)}}.kw{{margin:2px 0 0;color:var(--muted)}}
.ring{{--c:var(--green);width:68px;height:68px;border-radius:50%;flex:none;display:grid;place-content:center;text-align:center;
background:radial-gradient(closest-side,#fff 78%,transparent 80%),conic-gradient(var(--c) calc(var(--p)*1%),#e8ebef 0)}}
.ring.ok{{--c:#b7791f}}.ring.bad{{--c:var(--red)}}
.ring b{{font-size:22px;line-height:1}}.ring span{{font-size:11px;color:var(--muted)}}
.draft.test .ring{{background:radial-gradient(closest-side,#fffaf2 78%,transparent 80%),conic-gradient(var(--c) calc(var(--p)*1%),#efe6d8 0)}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
.m{{padding:10px 8px;text-align:center;border-right:1px solid var(--line);background:#fff}}.m:last-child{{border-right:0}}
.m b{{display:block;font-size:18px}}.m span{{font-size:13px;color:var(--muted)}}
.m.alert{{background:var(--red-bg)}}.m.alert b{{color:var(--red)}}.m.soft b{{color:var(--amber)}}
.target{{margin:-6px 0 0;font-size:14px;color:var(--muted)}}
.chips{{display:flex;gap:6px;flex-wrap:wrap}}
.chip{{font-size:13px;font-weight:600;padding:2px 10px;border-radius:99px}}
.c-blocking{{background:var(--red-bg);color:var(--red)}}.c-major{{background:var(--amber-bg);color:var(--amber)}}
.c-minor{{background:#eef1f5;color:var(--muted)}}.c-info{{background:var(--blue-bg);color:var(--accent)}}
.issues{{list-style:none;margin:-4px 0 0;padding:0;font-size:14px;line-height:1.45}}
.issues li{{display:flex;gap:9px;margin:7px 0}}.issues .more{{color:var(--muted);padding-left:17px}}
.dot{{width:8px;height:8px;border-radius:50%;flex:none;margin-top:6px}}
.dot.c-blocking{{background:var(--red)}}.dot.c-major{{background:#d08a2e}}.dot.c-minor{{background:#a3abb8}}.dot.c-info{{background:var(--accent)}}
.clean{{margin:0;font-size:14px;color:var(--green);font-weight:600}}
.d-foot{{margin-top:auto;padding-top:14px;border-top:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;gap:10px}}
.status{{font-size:13px;font-weight:600;color:var(--amber);background:var(--amber-bg);padding:3px 10px;border-radius:99px}}
.btn{{background:var(--accent);color:#fff;text-decoration:none;font-weight:600;font-size:15px;padding:9px 16px;border-radius:8px;white-space:nowrap}}
.btn:hover,.btn:focus-visible{{background:#0b4a72}}
.test-label{{display:inline-block;font-size:13px;font-weight:700;color:var(--amber);background:var(--amber-bg);border:1px solid #f0cf9f;border-radius:6px;padding:3px 10px;margin-bottom:10px}}
.split{{display:grid;grid-template-columns:minmax(340px,420px) 1fr;gap:18px;align-items:start}}
.explain{{font-size:15px;color:var(--text)}}.explain p{{margin:0 0 10px}}.explain ul{{margin:0;padding-left:20px}}.explain li{{margin:4px 0}}
.table{{background:#fff;border:1px solid var(--line);border-radius:12px;overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-size:15px}}
th,td{{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);background:#fafbfc;white-space:nowrap}}
tbody tr:last-child td{{border-bottom:0}}tbody tr:hover{{background:#fafbfc}}
td.n,th.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
td.note{{color:var(--muted);font-size:14px;min-width:260px}}
tr.test td{{background:#fffaf2}}
.tag{{display:inline-block;margin-left:8px;font-size:12px;font-weight:600;color:var(--amber);background:var(--amber-bg);padding:1px 8px;border-radius:99px}}
.pill{{font-size:13px;font-weight:600;border-radius:99px;padding:2px 10px;white-space:nowrap;background:#eef1f5;color:var(--muted)}}
.p-drafted{{background:var(--green-bg);color:var(--green)}}.p-failed{{background:var(--red-bg);color:var(--red)}}.p-approved{{background:var(--blue-bg);color:var(--accent)}}
tfoot td{{font-weight:700;color:var(--ink);background:#fafbfc;border-top:2px solid var(--line);border-bottom:0}}
.small{{color:var(--muted);font-size:14px;margin:10px 2px 0}}
details{{margin-top:18px}}summary{{cursor:pointer;color:var(--accent);font-weight:600;font-size:15px}}details .table{{margin-top:12px}}
footer.page{{color:var(--muted);font-size:13px;padding:40px 0 56px;max-width:860px}}
code{{font-size:13px;background:#eef1f5;padding:1px 5px;border-radius:4px}}
@media(max-width:900px){{.overview,.split{{grid-template-columns:1fr}}}}
@media(max-width:520px){{.wrap{{padding:0 16px}}.top h1{{font-size:26px}}.drafts{{grid-template-columns:1fr}}
.metrics{{grid-template-columns:1fr 1fr}}.m:nth-child(2){{border-right:0}}.m:nth-child(-n+2){{border-bottom:1px solid var(--line)}}
.arrow{{display:none}}.kpi b{{font-size:22px}}}}
</style></head><body>
<div class="banner"><div class="wrap"><strong>Demo, sample data, made-up brand.</strong> Harborline Self Storage and its locations are invented. Read-only view of a saved snapshot of the pipeline's Google Sheet ({e(snap['captured_at'])}). Nothing here publishes or writes back.</div></div>
<div class="wrap">
<div class="top">
<div><h1>Harborline content pipeline</h1>
<p>A person approves each brief with Claude. n8n drafts and audits the page, then puts it in the review queue. A person makes the final call. Nothing publishes on its own.</p></div>
<nav aria-label="Sections"><a href="#queue">Review queue</a><a href="#test">Audit test</a><a href="#briefs">Briefs</a><a href="#runs">Run log</a></nav>
</div>

<div class="overview">
<div class="box"><h4>Briefs by status</h4>
<div class="flow">{flow_html}{other_html}</div>
<p class="failed"><b>{failed_n}</b> failed{failed_note}</p></div>
<div class="box"><h4>At a glance</h4><div class="kpis">{kpi_html}</div></div>
</div>

<section id="queue">
<div class="s-head"><h2>Review queue</h2><p>Latest draft for each location, waiting for a person</p></div>
<div class="drafts">{''.join(draft_card(r) for r in real_current)}</div>
</section>

<section id="test">
<div class="s-head"><h2>Audit test: planted bad draft</h2><p>Built on purpose to prove the audit catches problems</p></div>
<div class="split">
{''.join(draft_card(r) for r in test_current)}
<div class="box explain"><span class="test-label">Test, not a real page</span>
<p>This draft was copied from another location and seeded with problems: a wrong street address and phone, an invented move-in deal, the AI label removed, sections missing and a dead link.</p>
<p>The audit scored it {', '.join(str(int(r['audit_score'])) for r in test_current)} with {', '.join(str(int(r['blocking_issues'])) for r in test_current)} blocking issues and {', '.join(str(flag_count(r['ai_claim_flags'])) for r in test_current)} AI claim flags, so it would never reach a reviewer as ready.</p>
<p>Blocking means harmful if published: wrong address, phone or city, an invented unit size, a price or promotion, or a missing AI label.</p></div>
</div>
</section>

<section id="briefs">
<div class="s-head"><h2>Briefs</h2><p>What each draft was written from</p></div>
<div class="table"><table><thead><tr><th>Location</th><th>Keyword</th><th>Search intent</th><th class=n>Target words</th><th class=n>Sections</th><th>Missing facts</th><th>Approved by</th><th>Status</th></tr></thead>
<tbody>{''.join(brief_rows)}</tbody></table></div>
<p class="small">The failed brief is the forced-failure test: it sent an unknown model name on purpose to prove the error alert fires and the brief is marked failed.</p>
</section>

<section id="runs">
<div class="s-head"><h2>Run log</h2><p>One row per pipeline run, with the real cost</p></div>
<div class="table"><table><thead><tr><th>Run</th><th>Started (Pacific)</th><th class=n>Found</th><th class=n>Drafted</th><th class=n>Failed</th><th class=n>Cost</th><th>Note</th></tr></thead>
<tbody>{run_rows}</tbody>
<tfoot><tr><td colspan="5">Total spend, {len(runs)} log rows</td><td class="n">{money(run_total)}</td><td></td></tr></tfoot></table></div>
<p class="small">Costs are what OpenRouter reported for each call. The Run Log total {check} the sum of the {len(queue)} Review Queue rows. Google search and the skill's own reasoning are not part of these runs.</p>
<details><summary>Earlier draft versions kept as history ({len(history)})</summary>
<div class="table"><table><thead><tr><th>Draft</th><th>Created (Pacific)</th><th class=n>Score</th><th class=n>Blocking</th><th class=n>Words</th><th class=n>Cost</th></tr></thead>
<tbody>{hist_rows}</tbody></table></div></details>
</section>

<footer class="page">Data: {e(snap['source'])} Rebuild with <code>python3 build_dashboard.py</code>.</footer>
</div></body></html>
"""

assert "\u2014" not in page, "em dash found"
(HERE / "index.html").write_text(page)
print(f"wrote index.html: {len(briefs)} briefs {dict(status_counts)}, {len(real_current)} real drafts, "
      f"{len(test_current)} test, {len(history)} history rows, run total {money(run_total)}, queue total {money(queue_total)}")
