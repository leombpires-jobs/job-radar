#!/usr/bin/env python3
"""Builds desktop/app.html, the page that gets published as the Job radar app:
app-src.html with collector.js, relay.ps1, scraper/sources.json, scraper/extract.js and docs/overview.js
(the map & charts, same file as the phone page) put inside. An artifact page is one file; the app still
fetches the newest site list from GitHub each search.
    python3 desktop/build.py"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def strip_lead_comments(js):
    lines = js.split("\n")
    i = 0
    while i < len(lines) and (not lines[i].strip() or lines[i].strip().startswith("//")):
        i += 1
    return "\n".join(lines[i:])


def build():
    page = (HERE / "app-src.html").read_text(encoding="utf-8")
    collector = (HERE / "collector.js").read_text(encoding="utf-8")
    assert not re.search(r"^\s*import\s", collector, re.M), "collector.js can't import anything: it goes inline"
    collector = re.sub(r"^export (?=(?:async )?function |class |const |let )", "", collector, flags=re.M)
    assert not re.search(r"^export\b", collector, re.M), "an export the build doesn't know how to inline"
    overview = (ROOT / "docs" / "overview.js").read_text(encoding="utf-8")
    for name, js in (("collector.js", collector), ("overview.js", overview)):
        for bad in ("</script", "<!--"):
            # either one would end the inline script early
            assert bad not in js.lower(), f"{bad} inside {name}"
    embedded = json.dumps({
        "sources": json.loads((ROOT / "scraper" / "sources.json").read_text(encoding="utf-8")),
        "extract": strip_lead_comments((ROOT / "scraper" / "extract.js").read_text(encoding="utf-8")),
        "relay": (HERE / "relay.ps1").read_text(encoding="utf-8"),
    }, ensure_ascii=False).replace("<", "\\u003c")
    assert page.count("<!--@EMBED@-->") == 1 and page.count("/*@COLLECTOR@*/") == 1 and page.count("/*@OVERVIEW@*/") == 1
    out = (page.replace("<!--@EMBED@-->", embedded)
           .replace("/*@OVERVIEW@*/", overview)
           .replace("/*@COLLECTOR@*/", collector))
    (HERE / "app.html").write_text(out, encoding="utf-8")
    return HERE / "app.html"


if __name__ == "__main__":
    f = build()
    print(f, f.stat().st_size, "bytes")
