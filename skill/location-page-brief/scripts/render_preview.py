#!/usr/bin/env python3
"""Turn a saved draft (samples/drafts/*.md) into a local HTML preview page.

Shows the search snippet (title, URL, meta), the audit summary from the draft's
header comment, and the page body. Lines the AI claim check flagged are highlighted.
Nothing is published; the output is a local file.
"""
import argparse
import html
import json
import re
from pathlib import Path

BUILD = Path(__file__).resolve().parents[3]


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', text)


def body_html(lines):
    out, para, items = [], [], []

    def flush():
        if para:
            out.append("<p>" + "<br>".join(inline(l) for l in para) + "</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in lines:
        s = line.strip()
        m = re.match(r"^(#{1,3}) (.+)$", s)
        if not s:
            flush()
        elif m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif s.startswith("- "):
            if para:
                flush()
            items.append(s[2:])
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return "\n".join(out)


def parse(path):
    raw = path.read_text()
    m = re.match(r"<!--(.*?)-->\s*", raw, re.S)
    header = m.group(1) if m else ""
    rest = raw[m.end():] if m else raw
    lines = rest.splitlines()
    title = meta = ""
    body = []
    for line in lines:
        if line.startswith("TITLE: "):
            title = line[7:].strip()
        elif line.startswith("META: "):
            meta = line[6:].strip()
        elif line.startswith("AI DRAFT:"):
            continue
        else:
            body.append(line)
    score = re.search(r"Audit score (\d+), (\d+) blocking", header)
    issues = re.search(r"Rule issues: (.+?)\.\n", header)
    cost = re.search(r"Cost: (\$\d+(?:\.\d+)?)", header)
    run = re.search(r"run #(\d+) \(([\d-]+)\)", header)
    flags = re.findall(r'^- "(.+?)": (.+)$', header, re.M)
    return {
        "title": title, "meta": meta, "body": body,
        "score": score.group(1) if score else "?", "blocking": score.group(2) if score else "?",
        "issues": issues.group(1) if issues else "not recorded",
        "cost": f"${float(cost.group(1)[1:]):.3f}" if cost else "not recorded",
        "run": run.group(1) if run else "?", "run_date": run.group(2) if run else "",
        "flags": flags,
    }


def highlight(page, flags):
    for n, (quote, _) in enumerate(flags, 1):
        segment = max(quote.split("..."), key=len).strip()
        if segment.startswith("Harborline") and ":" in segment:
            segment = segment.split(":", 1)[1].strip()
        candidates = [segment, segment.split(": ", 1)[-1], segment.split("? ", 1)[-1]]
        found = next((inline(c) for c in candidates if inline(c) in page), None)
        for candidate in candidates:
            if found:
                break
            words = candidate.split()
            for size in range(len(words) - 1, 5, -1):
                esc = inline(" ".join(words[:size]))
                if esc in page:
                    found = esc
                    break
        if found:
            page = page.replace(found, f'<mark title="AI claim check flag {n}">{found}<sup>{n}</sup></mark>', 1)
    return page


def page_url(draft_name):
    m = re.match(r"DR-(HL-[A-Z]+-\d+)", draft_name)
    data = json.loads((BUILD / "data" / "locations.json").read_text())
    locs = data["locations"] if isinstance(data, dict) else data
    for loc in locs:
        if m and loc["location_id"] == m.group(1):
            return loc["page_url"]
    return ""


CSS = """
:root{--ink:#1d2430;--muted:#5b6575;--line:#e3e6eb;--accent:#0f5c8c;--mark:#fff1b8;--warn:#8a4b00}
*{box-sizing:border-box}body{margin:0;font:17px/1.65 Georgia,'Iowan Old Style',serif;color:var(--ink);background:#f6f7f9}
.wrap{max-width:780px;margin:0 auto;padding:0 20px}
.banner{background:#1d2430;color:#fff;font:14px/1.5 -apple-system,system-ui,sans-serif;padding:10px 0}
.banner strong{color:#ffd76a}
.panel{font:15px/1.5 -apple-system,system-ui,sans-serif;background:#fff;border:1px solid var(--line);border-radius:8px;padding:18px 20px;margin:24px 0}
.panel h2{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:0 0 10px}
.serp .t{color:#1a0dab;font-size:20px;line-height:1.3}.serp .u{color:#006621;font-size:14px;margin:2px 0}.serp .d{color:#4d5156}
.stats{display:flex;gap:28px;flex-wrap:wrap;margin-bottom:8px}.stats b{display:block;font-size:22px}
.flags{margin:10px 0 0;padding-left:0;list-style:none}.flags li{margin:6px 0}.flags span{color:var(--muted)}
article{background:#fff;border:1px solid var(--line);border-radius:8px;padding:8px 44px 36px;margin-bottom:48px}
article h1{font-size:34px;line-height:1.2;margin:28px 0 16px}article h2{font-size:25px;margin:36px 0 8px;color:var(--accent)}
article h3{font:600 18px/1.4 -apple-system,system-ui,sans-serif;margin:24px 0 4px}
article a{color:var(--accent)}article ul{padding-left:22px}
mark{background:var(--mark);padding:0 2px}mark sup{font:700 11px sans-serif;color:var(--warn);margin-left:2px}
.label{display:inline-block;font:600 12px -apple-system,system-ui,sans-serif;color:var(--warn);background:#fff4e5;border:1px solid #f3d3a6;border-radius:4px;padding:3px 8px;margin-top:24px}
@media(max-width:600px){article{padding:4px 20px 28px}article h1{font-size:28px}}
"""


def render(path, out):
    d = parse(path)
    url = page_url(path.stem)
    body = highlight(body_html(d["body"]), d["flags"])
    flags = "".join(
        f"<li><b>{n}.</b> {html.escape(q)}<br><span>{html.escape(why)}</span></li>"
        for n, (q, why) in enumerate(d["flags"], 1)
    ) or "<li>None</li>"
    words = len(re.findall(r"\b\w[\w'-]*\b", re.sub(r"\(https?://[^)]+\)", "", "\n".join(d["body"]))))
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Preview: {html.escape(d['title'])}</title><style>{CSS}</style></head><body>
<div class="banner"><div class="wrap"><strong>Demo preview, not a live page.</strong> AI draft from the n8n content pipeline (run #{d['run']}, {d['run_date']}), waiting for human review. Made-up brand and location (sample data).</div></div>
<div class="wrap">
<section class="panel serp"><h2>How it could show in Google</h2>
<div class="t">{html.escape(d['title'])}</div><div class="u">{html.escape(url)}</div><div class="d">{html.escape(d['meta'])}</div></section>
<section class="panel"><h2>Audit</h2>
<div class="stats"><div><b>{d['score']}</b>score of 100</div><div><b>{d['blocking']}</b>blocking issues</div><div><b>{words:,}</b>words</div><div><b>{d['cost']}</b>cost</div></div>
<div>Rule issues: {html.escape(d['issues'])}</div>
<div style="margin-top:10px">Flagged by the AI claim check (highlighted in the page below):</div><ol class="flags">{flags}</ol></section>
<article><span class="label">AI draft: needs human review before external use</span>
{body}
</article></div></body></html>
"""
    out.write_text(doc)
    return out, words


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    src = Path(a.draft)
    dst = Path(a.out) if a.out else src.with_suffix(".html")
    path, words = render(src, dst)
    print(f"Preview written: {path} ({words} words in the body)")
