#!/usr/bin/env python3
"""Turn Claude's judgment notes into a checked brief (JSON + markdown).

Required facts are copied from the location data here, never written by the model.

Usage:
  build_brief.py find --city Plano --state TX
  build_brief.py build --notes notes.json --location HL-PLANO-01 --serp serp.json --pages pages.json --out-dir samples/briefs
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[3]
DATA = BUILD / "data" / "locations.json"
FACT_FIELDS = ["name", "street", "city", "state", "zip", "phone", "office_hours", "gate_hours",
               "unit_sizes", "climate_controlled", "features", "vehicle_storage", "nearby_landmarks", "page_url"]
PRICE_RE = re.compile(r"\$\s?\d|\d+\s?% off|\bfree (first )?month\b|\bspecials?\b|\bdiscounts?\b|\bpromo(tion)?s?\b|\bcoupons?\b", re.I)
PHONE_RE = re.compile(r"\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}")
DO_NOT_SAY = [
    "No prices, specials, discounts or move-in deals (rates change daily; point to online rental instead).",
    "No fact that is not in Required facts. Where one is missing, write [NEEDS FACT: field].",
    "No competitor names.",
    "No claims about security beyond the listed features (no 'safest', no 'guaranteed').",
]


def load():
    return json.loads(DATA.read_text())


def find(city, state):
    hits = [l for l in load()["locations"]
            if l["city"].lower() == city.lower() and (not state or l["state"].lower() == state.lower())]
    return hits


def check_notes(n):
    errs = []
    need = ["keyword", "search_intent", "title_suggestion", "meta_description_suggestion", "outline",
            "questions_to_answer", "target_word_count", "content_ideas"]
    for k in need:
        if not n.get(k):
            errs.append(f"missing {k}")
    if errs:
        return errs
    if not 4 <= len(n["outline"]) <= 7:
        errs.append(f"outline has {len(n['outline'])} sections, needs 4 to 7")
    for i, s in enumerate(n["outline"], 1):
        if not s.get("h2") or not s.get("must_cover"):
            errs.append(f"outline section {i} needs h2 and must_cover")
    t, m = n["title_suggestion"], n["meta_description_suggestion"]
    if not 30 <= len(t) <= 60:
        errs.append(f"title is {len(t)} characters, needs 30 to 60")
    if not 120 <= len(m) <= 160:
        errs.append(f"meta description is {len(m)} characters, needs 120 to 160")
    wc = n["target_word_count"]
    if not (300 <= wc.get("min", 0) < wc.get("max", 0) <= 2000):
        errs.append("target_word_count needs 300 <= min < max <= 2000")
    if not 3 <= len(n["questions_to_answer"]) <= 8:
        errs.append("questions_to_answer needs 3 to 8 questions")
    text = json.dumps({k: v for k, v in n.items() if k not in ("competitor_notes",)})
    if PRICE_RE.search(text):
        errs.append(f"model text mentions a price or promotion: '{PRICE_RE.search(text).group(0)}'")
    if PHONE_RE.search(text):
        errs.append("model text contains a phone number; facts come from the location data only")
    return errs


def build(a):
    notes = json.loads(Path(a.notes).read_text())
    data = load()
    loc = next((l for l in data["locations"] if l["location_id"] == a.location), None)
    if not loc:
        sys.exit(f"Unknown location {a.location}")
    errs = check_notes(notes)
    if not errs and loc["city"].lower() not in notes["title_suggestion"].lower():
        errs.append(f"title suggestion doesn't name {loc['city']}")
    others = [l["city"] for l in data["locations"] if l["city"] != loc["city"]]
    named = [c for c in others if re.search(rf"\b{c}\b", json.dumps(notes))]
    if named:
        errs.append(f"notes name another location's city: {', '.join(named)}")
    if errs:
        print("Brief NOT built. Fix these in the notes:")
        for e in errs:
            print("  -", e)
        sys.exit(1)

    facts = {k: loc.get(k) for k in FACT_FIELDS}
    missing = [k for k, v in facts.items() if v in ("", None, [])]
    serp = json.loads(Path(a.serp).read_text()) if a.serp else []
    pages = json.loads(Path(a.pages).read_text()) if a.pages else []
    first = serp[0] if serp else {}
    paa = [q.get("question") for q in first.get("peopleAlsoAsk", []) if q.get("question")]
    today = dt.date.today().isoformat()
    slug = re.sub(r"[^a-z0-9]+", "-", notes["keyword"].lower()).strip("-")[:40]
    links = {"location_page": loc["page_url"], **{k: v for k, v in data["site_pages"].items() if not k.startswith("_")}}

    brief = {
        "brief_id": f"BR-{loc['location_id']}-{slug}-{today.replace('-', '')}",
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "created_by": "skill: location-page-brief",
        "sample_data": True,
        "location_id": loc["location_id"],
        "keyword": notes["keyword"],
        "city": loc["city"],
        "state": loc["state"],
        "search_intent": notes["search_intent"],
        "title_suggestion": notes["title_suggestion"],
        "meta_description_suggestion": notes["meta_description_suggestion"],
        "outline": notes["outline"],
        "questions_to_answer": notes["questions_to_answer"],
        "target_word_count": notes["target_word_count"],
        "required_facts": facts,
        "missing_facts": missing,
        "allowed_links": links,
        "do_not_say": DO_NOT_SAY,
        "content_ideas": notes["content_ideas"],
        "competitor_notes": notes.get("competitor_notes", []),
        "gaps_vs_existing_page": notes.get("gaps", []),
        "serp_summary": {
            "query": (first.get("searchQuery") or {}).get("term", ""),
            "searched_at": today,
            "top_results": [{"position": r.get("position"), "title": r.get("title"), "url": r.get("url")}
                            for r in first.get("organicResults", [])[:10]],
            "people_also_ask": paa,
        },
        "sources_read": [{"url": p["url"], "status": p["status"], "word_count": p.get("word_count")} for p in pages],
        "test_mode": notes.get("test_mode", ""),
    }
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / f"{brief['brief_id']}.json"
    mp = out / f"{brief['brief_id']}.md"
    jp.write_text(json.dumps(brief, indent=2))
    mp.write_text(to_markdown(brief))
    print(f"Brief built: {jp}\nReadable copy: {mp}")
    if missing:
        print(f"Missing facts (draft will show NEEDS FACT): {', '.join(missing)}")


def to_markdown(b):
    f = b["required_facts"]
    L = [f"# Brief: {b['keyword']} ({b['city']}, {b['state']})", "",
         f"Brief ID `{b['brief_id']}`. Sample data, made-up brand. Status: **waiting for approval**.", "",
         "## Search intent", f"**{b['search_intent'].get('type', '')}.** {b['search_intent'].get('summary', '')}", "",
         "## Title and meta (suggested)",
         f"- Title ({len(b['title_suggestion'])} chars): {b['title_suggestion']}",
         f"- Meta ({len(b['meta_description_suggestion'])} chars): {b['meta_description_suggestion']}", "",
         f"## Target length\n{b['target_word_count']['min']} to {b['target_word_count']['max']} words", "",
         "## Outline"]
    for i, s in enumerate(b["outline"], 1):
        L.append(f"{i}. **{s['h2']}**: {s.get('purpose', '')}")
        for c in s["must_cover"]:
            L.append(f"   - {c}")
    L += ["", "## Questions to answer"] + [f"- {q}" for q in b["questions_to_answer"]]
    L += ["", "## Required facts (from the location data, not the model)"]
    for k, v in f.items():
        val = ", ".join(v) if isinstance(v, list) else ("yes" if v is True else "no" if v is False else v)
        L.append(f"- **{k}**: {val if val not in ('', None) else 'MISSING'}")
    if b["missing_facts"]:
        L.append(f"\nMissing: {', '.join(b['missing_facts'])}. The draft will show `[NEEDS FACT: ...]` for these.")
    L += ["", "## Do not say"] + [f"- {x}" for x in b["do_not_say"]]
    L += ["", "## Allowed links"] + [f"- {k}: {v}" for k, v in b["allowed_links"].items()]
    L += ["", "## Content ideas (from People Also Ask and competitor topics)"] + [f"- {x}" for x in b["content_ideas"]]
    if b["competitor_notes"]:
        L += ["", "## What the top results cover"] + [f"- {x}" for x in b["competitor_notes"]]
    if b["gaps_vs_existing_page"]:
        L += ["", "## Gaps in the existing page"] + [f"- {x}" for x in b["gaps_vs_existing_page"]]
    s = b["serp_summary"]
    L += ["", f"## Search results used (Google, {s['searched_at']}, query \"{s['query']}\")"]
    L += [f"{r['position']}. {r['title']} ({r['url']})" for r in s["top_results"]]
    if s["people_also_ask"]:
        L += ["", "People Also Ask:"] + [f"- {q}" for q in s["people_also_ask"]]
    L += ["", "Pages read:"] + [f"- {p['status']}: {p['url']}" + (f" ({p['word_count']} words)" if p.get("word_count") else "")
                                for p in b["sources_read"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("--city", required=True)
    f.add_argument("--state", default="")
    b = sub.add_parser("build")
    for k in ("--notes", "--location", "--out-dir"):
        b.add_argument(k, required=True)
    b.add_argument("--serp")
    b.add_argument("--pages")
    a = ap.parse_args()
    if a.cmd == "find":
        hits = find(a.city, a.state)
        if not hits:
            print(f"No location in the data for {a.city} {a.state}. Stop: there are no facts to write from.")
            sys.exit(2)
        for h in hits:
            print(json.dumps({"location_id": h["location_id"], "name": h["name"], "city": h["city"], "state": h["state"]}))
    else:
        build(a)


if __name__ == "__main__":
    main()
