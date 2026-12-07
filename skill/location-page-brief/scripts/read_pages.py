#!/usr/bin/env python3
"""Read ranking pages for free (plain HTTP, no browser) and keep only what a brief needs.

Usage:
  read_pages.py --serp serp.json --out pages.json [--max 6]
  read_pages.py --url https://site/page --url ./local.html --out pages.json

serp.json is the Apify google-search-scraper dataset (a list with one item per results page).
"""
import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
# python.org builds on macOS ship without CA certificates; use the system bundle when it exists.
CTX = ssl.create_default_context(cafile="/etc/ssl/cert.pem" if os.path.exists("/etc/ssl/cert.pem") else None)
SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta_description = ""
        self.headings = []
        self.sections = []
        self._skip = 0
        self._in_title = False
        self._heading = None
        self._buf = []
        self._words = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.meta_description = (a.get("content") or "").strip()
        elif tag in ("h1", "h2", "h3") and not self._skip:
            self._heading = tag
            self._buf = []

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag == self._heading:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if text:
                self.headings.append({"level": tag, "text": text})
                self.sections.append({"heading": text, "text": ""})
            self._heading = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skip:
            return
        if self._heading:
            self._buf.append(data)
            return
        words = data.split()
        if words:
            self._words.extend(words)
            if self.sections and len(self.sections[-1]["text"]) < 400:
                self.sections[-1]["text"] = (self.sections[-1]["text"] + " " + " ".join(words)).strip()[:400]

    @property
    def word_count(self):
        return len(self._words)


def fetch(url):
    if not url.startswith("http"):
        return 200, Path(url).read_text(encoding="utf-8", errors="replace")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US"})
    with urllib.request.urlopen(req, timeout=15, context=CTX) as r:
        return r.status, r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def read(url):
    started = time.time()
    try:
        status, html = fetch(url)
    except Exception as e:
        return {"url": url, "status": "blocked", "error": str(e)[:200]}
    p = PageParser()
    p.feed(html)
    if p.word_count < 150:
        return {"url": url, "status": "blocked", "error": f"only {p.word_count} words of text (likely needs a browser or blocked bots)"}
    return {
        "url": url,
        "domain": urlparse(url).netloc or "local file",
        "status": "ok",
        "http_status": status,
        "seconds": round(time.time() - started, 1),
        "title": re.sub(r"\s+", " ", p.title).strip(),
        "meta_description": p.meta_description,
        "word_count": p.word_count,
        "headings": p.headings[:40],
        "sections": [s for s in p.sections if s["text"]][:20],
    }


def serp_urls(path, limit, skip):
    items = json.loads(Path(path).read_text())
    urls = []
    for item in items:
        for r in item.get("organicResults", []):
            u = r.get("url")
            if u and u not in urls and not any(k.lower() in u.lower() for k in skip):
                urls.append(u)
    return urls[:limit]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serp")
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--max", type=int, default=6)
    ap.add_argument("--skip", action="append", default=[], help="skip result URLs containing this text")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    urls = (serp_urls(a.serp, a.max, a.skip) if a.serp else []) + a.url
    if not urls:
        sys.exit("No URLs to read.")
    pages = [read(u) for u in urls]
    Path(a.out).write_text(json.dumps(pages, indent=2))
    ok = [p for p in pages if p["status"] == "ok"]
    print(f"Read {len(ok)} of {len(pages)} pages. Saved to {a.out}")
    for p in pages:
        line = f"  {p['status']:7} {p['url']}"
        if p["status"] == "ok":
            line += f"  ({p['word_count']} words, {len(p['headings'])} headings)"
        else:
            line += f"  ({p['error']})"
        print(line)


if __name__ == "__main__":
    main()
