#!/usr/bin/env python3
# job-radar: open every source in a headless browser, collect the job links,
# compare with the last run and write the json files the phone page reads.
#
#   python scraper/radar.py                          full run
#   python scraper/radar.py --only randstad -v       one source, print what it finds
#   python scraper/radar.py --only randstad --dry-run --no-details
#   python scraper/radar.py --list
#
# Rules I want this to keep:
#   - a source that fails, gets blocked or suddenly returns far fewer jobs never
#     marks its jobs as gone (that would hide jobs because of a scraping hiccup)
#   - hints (pay, language, track) only label and sort, they never drop a job
#   - robots.txt is respected; blocked/captcha pages are reported, not bypassed

import argparse
import gzip
import hashlib
import json
import os
import random
import re
import statistics
import sys
import time
import traceback
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hints  # noqa: E402
import labels  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_DATA = ROOT / "docs" / "data"
DEFAULT_SOURCES = HERE / "sources.json"

AGENT = "job-radar"
# normal desktop Chrome UA - the headless default gets refused on some sites
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

DEFAULTS = {
    "wait_ms": 1200,          # extra settle time after links show up
    "timeout_ms": 30000,
    "max_pages": 40,
    "max_scrolls": 60,
    "polite_ms": [800, 1600],  # pause between page loads on the same site
    "drop_ratio": 0.5,        # below half the usual count = suspicious, don't mark gone
    "keep_gone_days": 21,
    "detail_max": 150,
    "detail_budget_s": 900,
    "detail_tries": 3,
}

TRACKING = re.compile(r"^(utm_|gclid$|fbclid$|mc_|_hs|trk|cmp$|campaign$|referrer$|ref$|source$|src$|from$|sort$)", re.I)
BLOCKED_TITLE = re.compile(r"just a moment|attention required|access denied|verify you are human|additional verification|"
                           r"are you a robot|captcha|request blocked|^forbidden|security check|even geduld", re.I)
# "none" = read fine and the site's own text (empty_text) says there are no openings right now: not a problem,
# and like "ok" it can mark that source's old jobs gone. "empty" (no links, no such text) stays a warning.
NO_OPENINGS = "no openings right now"
GOOD = ("ok", "none")
GENERIC_TITLE = re.compile(r"^(bekijk( de)?( vacature)?|lees meer|meer (info|informatie|lezen)|details|bekijken|solliciteer( direct| nu)?|"
                           r"apply( now| here| today)?|view( job)?|view (&|and) apply|(view|see) (the )?(job|vacancy|position|role|details)|"
                           r"(job|more) details|more info|read more|learn more|ga naar vacature|vacature bekijken|>|→|"
                           r"nieuw|new|uitgelicht|featured|top( ?vacature)?|vandaag|today|gisteren|yesterday|"
                           r"(recent|eerder) bekeken|recently viewed|bekeken|opgeslagen|saved|"
                           r"\d+ (dagen|dag|uur|weken|days?|hours?|weeks?) (geleden|ago)|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})$", re.I)

HIRING = re.compile(r"\b(?:is|are|now) hiring(?: (?:an?|for(?: an?)?))?\b\s*:?\s*(?P<rest>.*)$", re.I)

COOKIE_SELECTORS = [
    "#onetrust-reject-all-handler",
    "#CybotCookiebotDialogBodyButtonDecline",
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll",
    "#didomi-notice-disagree-button",
    "button[data-testid=uc-deny-all-button]",
    ".cc-deny",
    "button.cookie-decline",
]
COOKIE_TEXT = (r"^(alles weigeren|alle cookies weigeren|weigeren|weiger( alle)?( cookies)?|cookies weigeren|"
               r"reject all|reject all cookies|reject|decline( all)?|deny( all)?|refuse( all)?|"
               r"alleen (noodzakelijke|functionele|essenti[eë]le|strikt noodzakelijke)( cookies)?|"
               r"(alleen )?noodzakelijke cookies( accepteren)?|"
               r"(use |allow )?(only )?(necessary|essential|required) (cookies )?(only)?|"
               r"doorgaan zonder (te )?accepteren|continue without accepting|niet akkoord|nee,? bedankt)$")


def load_js(name):
    # extract.js starts with comment lines; page.evaluate wants the bare function
    lines = (HERE / name).read_text().splitlines()
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("//")):
        lines.pop(0)
    return "\n".join(lines)


EXTRACT_JS = load_js("extract.js")

COUNT_JS = """([inc, exc]) => {
  const i = inc.map(s => new RegExp(s, 'i')), e = exc.map(s => new RegExp(s, 'i'));
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    const h = a.href.split('#')[0];
    if (seen.has(h)) continue;
    if (i.length && !i.some(r => r.test(h))) continue;
    if (e.some(r => r.test(h))) continue;
    seen.add(h);
  }
  return seen.size;
}"""

CLICK_TEXT_JS = """(re) => {
  const rx = new RegExp(re, 'i');
  const els = [...document.querySelectorAll('button, a, [role=button], input[type=button], input[type=submit]')];
  for (const el of els) {
    const t = (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ');
    if (!t || t.length > 80 || !rx.test(t)) continue;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    el.scrollIntoView({block: 'center'});
    el.click();
    return t;
  }
  return null;
}"""

COOKIE_JS = """([sels, re]) => {
  const visible = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  for (const s of sels) {
    const el = document.querySelector(s);
    if (el && visible(el)) { el.click(); return s; }
  }
  const rx = new RegExp(re, 'i');
  for (const el of document.querySelectorAll('button, a, [role=button]')) {
    const t = (el.innerText || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ');
    if (t && t.length < 60 && rx.test(t) && visible(el)) { el.click(); return t; }
  }
  return null;
}"""

DETAIL_JS = """() => {
  const cands = [...document.querySelectorAll('main, article, [role=main], #main, #content, .content')];
  let best = document.body, len = 0;
  for (const c of cands) { const n = (c.innerText || '').length; if (n > len) { best = c; len = n; } }
  if (len < 400) best = document.body;
  return (best.innerText || '').trim();
}"""


class Blocked(Exception):
    pass


# ---------------------------------------------------------------------------
# small helpers

def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def log(*a):
    print(*a, flush=True)


def clean(s, n=200):
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def clean_text(s, n=600):
    s = re.sub(r"[ \t ]+", " ", s or "")
    s = re.sub(r"\s*\n\s*", "\n", s).strip()
    return s[:n]


def fix_title(title, text):
    strip = lambda s: clean(s).lstrip("/|·•-–— ").strip()  # noqa: E731
    t = strip(title)
    lines = [l for l in (strip(x) for x in (text or "").splitlines()) if l]
    # a first line that shows up again on the card is a badge ("Randstad Professional ... Randstad Professional")
    if t and len(lines) > 1 and t == lines[0] and lines.count(t) > 1 and len(lines[1]) > len(t):
        t = lines[1]
    # cards written as a sentence: "Nacho Media Games / is hiring a / 2D Character Animator / to work from / Anywhere"
    # (the studio comes first, so it got picked as the title)
    for i, line in enumerate(lines):
        m = HIRING.search(line)
        if not m:
            continue
        before = line[:m.start()].strip() or (lines[i - 1] if i else "")
        role = re.split(r"\s+to (?:work|join)\b", m.group("rest") or (lines[i + 1] if i + 1 < len(lines) else ""), flags=re.I)[0].strip()
        if t and t == before and len(role) > 3 and not GENERIC_TITLE.match(role):
            t = role
        break
    if t and not GENERIC_TITLE.match(t) and len(t) > 3:
        return t
    for line in lines:
        if len(line) > 3 and not GENERIC_TITLE.match(line):
            return line
    return t


def normalize_url(url, keep_query=False):
    # job links often carry the search they came from (?location=..&page=..): drop it unless
    # the source says the query is what identifies the job
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return None
    if p.scheme not in ("http", "https"):
        return None
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k)] if keep_query else []
    path = p.path or "/"
    return urlunsplit((p.scheme, p.netloc.lower(), path, urlencode(q), ""))


def job_id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def slugify(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def dig(obj, path):
    cur = obj
    for part in [p for p in (path or "").split(".") if p]:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def fill(tpl, item):
    # "{slug:jobTitle}-{lower:jobId}" -> values from a json item
    def rep(m):
        fn, _, path = m.group(1).rpartition(":")
        v = dig(item, path)
        v = "" if v is None else str(v)
        if fn == "slug":
            v = slugify(v)
        elif fn == "lower":
            v = v.lower()
        return v
    return re.sub(r"\{([^{}]+)\}", rep, tpl)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    tmp.replace(path)


# ---------------------------------------------------------------------------
# robots.txt (Python's robotparser ignores * and $ wildcards, so a tiny own one)

def parse_robots(text):
    groups, agents, rules, last = [], [], [], None
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            if last == "rule":
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(v.lower())
            last = "agent"
        elif k in ("allow", "disallow") and agents:
            rules.append((k == "allow", v))
            last = "rule"
    if agents:
        groups.append((agents, rules))
    return groups


def crawl_delay(text, agent=AGENT, cap=30.0):
    """Seconds robots.txt asks between requests (Crawl-delay) for our agent, else for *. Capped: a delay meant
    for a search engine's thousands of hits isn't one a few pages a day need, but up to 30 s is kept."""
    named, star, agents, last = None, None, [], None
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            if last != "agent":
                agents = []
            agents.append(v.lower())
            last = "agent"
            continue
        last = "rule"
        if k == "crawl-delay":
            try:
                d = float(v)
            except ValueError:
                continue
            if any(a != "*" and a in agent for a in agents):
                named = d
            elif "*" in agents:
                star = d
    d = named if named is not None else star
    return min(max(d or 0.0, 0.0), cap)


def robots_allows(groups, url, agent=AGENT):
    p = urlsplit(url)
    path = (p.path or "/") + ("?" + p.query if p.query else "")
    mine = [r for a, r in groups if any(x != "*" and x in agent for x in a)]
    rules = [rule for g in (mine or [r for a, r in groups if "*" in a]) for rule in g]
    best = None
    for allow, pat in rules:
        if not pat:
            continue
        rx = "^" + re.escape(pat).replace(r"\*", ".*")
        if rx.endswith(r"\$"):
            rx = rx[:-2] + "$"
        if re.match(rx, path):
            key = (len(pat), allow)
            if best is None or key > best:
                best = key
    return True if best is None else best[1]


class Robots:
    def __init__(self):
        self.cache = {}
        self.last = {}      # when each site was last asked for a page (for its Crawl-delay)

    def check(self, ctx, url):
        """(allowed, note)"""
        p = urlsplit(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self.cache:
            note, delay = "", 0.0
            try:
                r = ctx.request.get(base + "/robots.txt", timeout=15000)
                if r.status == 200 and "html" not in (r.headers.get("content-type") or ""):
                    text = r.text()
                    groups, delay = parse_robots(text), crawl_delay(text)
                else:
                    groups, note = [], f"robots.txt status {r.status}"
            except Exception as e:  # unreachable robots.txt: no rules known
                groups, note = [], f"robots.txt unreachable ({type(e).__name__})"
            self.cache[base] = (groups, note, delay)
        groups, note, _ = self.cache[base]
        return robots_allows(groups, url), note

    def delay(self, url):
        """The site's Crawl-delay in seconds (0 when it asks for none or robots.txt wasn't read yet)."""
        p = urlsplit(url)
        return (self.cache.get(f"{p.scheme}://{p.netloc}") or ([], "", 0.0))[2]

    def wait_turn(self, url):
        """Sleep until the site's Crawl-delay has passed since our last page there."""
        p = urlsplit(url)
        base, d = f"{p.scheme}://{p.netloc}", self.delay(url)
        if d and base in self.last:
            time.sleep(max(0.0, self.last[base] + d - time.time()))
        self.last[base] = time.time()


# ---------------------------------------------------------------------------
# browser side

class Collector:
    def __init__(self, keep_query=False):
        self.items = {}
        self.keep_query = keep_query

    def add(self, found):
        added = 0
        for it in found or []:
            url = normalize_url(it.get("url") or "", self.keep_query)
            if not url:
                continue
            text = clean_text(it.get("text"))
            prev = self.items.get(url)
            if prev is None:
                self.items[url] = {"url": url, "title": fix_title(it.get("title"), text), "text": text}
                added += 1
            elif len(text) > len(prev["text"]):
                prev["text"] = text
                prev["title"] = fix_title(it.get("title") or prev["title"], text)
        return added


def new_context(browser):
    return browser.new_context(user_agent=UA, locale="nl-NL", timezone_id="Europe/Amsterdam",
                               viewport={"width": 1366, "height": 900})


def polite(cfg):
    a, b = cfg["polite_ms"]
    time.sleep(random.uniform(a, b) / 1000)


def dismiss_cookies(page):
    try:
        return page.evaluate(COOKIE_JS, [COOKIE_SELECTORS, COOKIE_TEXT])
    except Exception:
        return None


def page_title(page):
    try:
        return page.title() or ""
    except Exception:
        return ""


def check_blocked(page, status):
    title = page_title(page)
    # a "please wait" page often clears by itself after a few seconds, as it does for a person:
    # give it that time. Nothing gets clicked; if it stays, the site counts as blocked.
    waited = 0
    while BLOCKED_TITLE.search(title) and waited < 15000:
        page.wait_for_timeout(1500)
        waited += 1500
        title = page_title(page)
        if not BLOCKED_TITLE.search(title):
            status = 200
            page.wait_for_timeout(800)
            dismiss_cookies(page)
    if BLOCKED_TITLE.search(title):
        raise Blocked(f"blocked/challenge page ({title[:60]})")
    if status in (401, 403, 429):
        raise Blocked(f"HTTP {status}")
    return status


def open_page(page, url, cfg):
    resp = page.goto(url, wait_until="domcontentloaded", timeout=cfg["timeout_ms"])
    status = resp.status if resp else 0
    for wait_s in (8, 20):
        # Manpower & co. throw the odd 502/503; give the server a moment and try again
        if status < 500:
            break
        time.sleep(wait_s)
        resp = page.goto(url, wait_until="domcontentloaded", timeout=cfg["timeout_ms"])
        status = resp.status if resp else 0
    page.wait_for_timeout(400)
    if dismiss_cookies(page):
        page.wait_for_timeout(400)
    status = check_blocked(page, status)
    if status >= 500:
        raise RuntimeError(f"HTTP {status} on {url}")
    return status


def count_links(page, src):
    try:
        return page.evaluate(COUNT_JS, [src.get("include", []), src.get("exclude", [])])
    except Exception:
        return 0


def wait_links(page, src, cfg, prev=0, timeout_ms=None):
    """Wait until the number of job links grows past prev and then holds still."""
    end = time.time() + (timeout_ms or cfg["timeout_ms"]) / 1000
    last = -1
    while time.time() < end:
        n = count_links(page, src)
        if n > prev and n == last:
            break
        last = n
        page.wait_for_timeout(700)
    page.wait_for_timeout(src.get("wait_ms", cfg["wait_ms"]))
    dismiss_cookies(page)
    return count_links(page, src)


def extract(page, src):
    return page.evaluate(EXTRACT_JS, {"include": src.get("include", []), "exclude": src.get("exclude", [])})


def run_single(page, src, col, res, cfg):
    open_page(page, src["url"], cfg)
    wait_links(page, src, cfg, timeout_ms=src.get("wait_first_ms", 15000))
    # some pages lazy-load the list further down
    for _ in range(src.get("scrolls", 2)):
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(800)
    col.add(extract(page, src))
    res["pages"] = 1


def run_pages(page, src, col, res, cfg):
    start, step = src.get("page_start", 1), src.get("page_step", 1)
    for i in range(src.get("max_pages", cfg["max_pages"])):
        if i == 0 and src.get("url"):
            url = src["url"]
        else:
            url = src["url_template"].format(page=start + i * step)
        open_page(page, url, cfg)
        # first page may be slow to render; an empty page past the end shouldn't cost much
        wait_links(page, src, cfg, timeout_ms=15000 if i == 0 else 9000)
        found = extract(page, src)
        res["pages"] += 1
        if not found or col.add(found) == 0:
            break
        polite(cfg)


def run_loadmore(page, src, col, res, cfg):
    open_page(page, src["url"], cfg)
    wait_links(page, src, cfg, timeout_ms=20000)
    col.add(extract(page, src))
    res["pages"] = 1
    stale = 0
    for _ in range(src.get("max_clicks", cfg["max_pages"])):
        before = count_links(page, src)
        if not page.evaluate(CLICK_TEXT_JS, src["loadmore_text"]):
            break
        wait_links(page, src, cfg, prev=before, timeout_ms=15000)
        res["pages"] += 1
        if col.add(extract(page, src)) == 0:
            stale += 1
            if stale >= 2:
                break
        else:
            stale = 0


def run_scroll(page, src, col, res, cfg):
    open_page(page, src["url"], cfg)
    wait_links(page, src, cfg, timeout_ms=20000)
    col.add(extract(page, src))
    res["pages"] = 1
    stale = 0
    for _ in range(src.get("max_scrolls", cfg["max_scrolls"])):
        before = count_links(page, src)
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.mouse.wheel(0, 2500)
        if src.get("loadmore_text"):
            page.evaluate(CLICK_TEXT_JS, src["loadmore_text"])
        wait_links(page, src, cfg, prev=before, timeout_ms=6000)
        res["pages"] += 1
        if col.add(extract(page, src)) == 0:
            stale += 1
            if stale >= 3:
                break
        else:
            stale = 0


def run_capture(page, src, col, res, cfg):
    """For sites that render jobs from a JSON call without real links (Adecco):
    load each result page and read the JSON the page itself fetches."""
    cap = src["capture"]
    rx = re.compile(cap["url"])
    must = cap.get("request_contains")   # skip the page's own unfiltered calls
    seen = []

    def keep(r):
        if not rx.search(r.url):
            return False
        if must:
            try:
                body = r.request.post_data or ""
            except Exception:
                body = ""
            return must in body or must in r.url
        return True

    page.on("response", lambda r: seen.append(r) if keep(r) else None)
    start = src.get("page_start", 1)
    for i in range(src.get("max_pages", cfg["max_pages"])):
        seen.clear()
        open_page(page, src["url_template"].format(page=start + i), cfg)
        end = time.time() + 20
        while not seen and time.time() < end:
            page.wait_for_timeout(300)
        page.wait_for_timeout(src.get("wait_ms", cfg["wait_ms"]))
        found = []
        for r in list(seen):
            try:
                data = r.json()
            except Exception:
                continue
            for item in dig(data, cap["items"]) or []:
                found.append(map_item(item, cap))
        res["pages"] += 1
        if not found or col.add(found) == 0:
            break
        polite(cfg)


def map_item(item, cap):
    title = str(dig(item, cap.get("title", "title")) or "")
    lines = [title]
    pay = cap.get("pay")
    if pay:
        lo, hi, unit = dig(item, pay["min"]), dig(item, pay["max"]), dig(item, pay["unit"]) or ""
        if lo or hi:
            lines.append(f"€ {lo or hi} - € {hi or lo} per {str(unit).lower()}")
    for f in cap.get("text", []):
        v = dig(item, f)
        if v not in (None, "", [], {}):
            lines.append(f"{f}: {v if not isinstance(v, list) else ', '.join(map(str, v))}")
    return {"url": fill(cap["link"], item), "title": title, "text": "\n".join(lines)}


INJECT_JS = """async ([url, field]) => {
  const r = await fetch(url, {credentials: 'same-origin'});
  if (!r.ok) return -r.status;
  let html = await r.text();
  if (field) {
    try { html = field.split('.').reduce((o, k) => (o ? o[k] : ''), JSON.parse(html)) || ''; }
    catch (e) { return -1; }
  }
  document.body.innerHTML = '<div id="radar-injected">' + html + '</div>';
  return html.length;
}"""


def run_fetchhtml(page, src, col, res, cfg):
    """For lists that come from an ajax call returning HTML (WP Job Manager and the like):
    open the site once, then fetch each page from inside it and read the links."""
    open_page(page, src["url"], cfg)
    page.wait_for_timeout(1000)
    start = src.get("page_start", 1)
    for tpl in src.get("fetch_templates") or [src["fetch_template"]]:
        for i in range(src.get("max_pages", cfg["max_pages"])):
            got = page.evaluate(INJECT_JS, [tpl.format(page=start + i), src.get("json_field")])
            if got is None or got <= 0:
                if got and got < -1 and res["pages"] == 0:
                    raise RuntimeError(f"ajax HTTP {-got}")
                break
            found = extract(page, src)
            res["pages"] += 1
            if not found or col.add(found) == 0:
                break
            polite(cfg)


def run_workday(page, src, col, res, cfg):
    """Workday career sites have a public JSON search endpoint used by their own page."""
    wd = src["workday"]
    base = f"https://{wd['host']}"
    api = f"{base}/wday/cxs/{wd['tenant']}/{wd['site']}/jobs"
    loc = re.compile(wd["location"], re.I) if wd.get("location") else None
    open_page(page, f"{base}/{wd['site']}", cfg)      # same cookies as a visitor
    offset, total = 0, None
    while total is None or offset < total:
        r = page.request.post(api, data={"appliedFacets": {}, "limit": 20, "offset": offset,
                                         "searchText": wd.get("search", "")},
                              headers={"content-type": "application/json", "accept": "application/json"})
        if r.status != 200:
            raise RuntimeError(f"workday api HTTP {r.status}")
        data = r.json()
        total = data.get("total", 0) if total is None else total
        posts = data.get("jobPostings") or []
        res["pages"] += 1
        found = []
        for p in posts:
            where = p.get("locationsText") or ""
            if loc and not loc.search(where + " " + (p.get("title") or "")):
                continue
            found.append({"url": base + "/" + wd["site"] + p.get("externalPath", ""),
                          "title": p.get("title", ""),
                          "text": "\n".join(x for x in [p.get("title", ""), where, p.get("postedOn", ""),
                                                         " ".join(p.get("bulletFields") or [])] if x)})
        col.add(found)
        if not posts or res["pages"] > 60:
            break
        offset += 20
        polite(cfg)


RUNNERS = {"single": run_single, "pages": run_pages, "loadmore": run_loadmore, "scroll": run_scroll,
           "capture": run_capture, "fetchhtml": run_fetchhtml, "workday": run_workday}


def first_url(src):
    if src.get("url"):
        return src["url"]
    if src.get("url_template"):
        return src["url_template"].format(page=src.get("page_start", 1))
    if src.get("workday"):
        return f"https://{src['workday']['host']}/{src['workday']['site']}"
    return None


def run_source(browser, src, cfg, robots):
    t0 = time.time()
    res = {"status": "ok", "count": 0, "pages": 0, "message": ""}
    col = Collector(src.get("keep_query", False))
    # a source can ask for its own pace (polite_ms) or settle time (wait_ms)
    cfg = cfg | {k: src[k] for k in ("polite_ms", "wait_ms", "timeout_ms") if k in src}
    ctx = new_context(browser)
    page = ctx.new_page()
    try:
        allowed, note = robots.check(ctx, first_url(src))
        if note:
            res["message"] = note
        delay = robots.delay(first_url(src))
        if delay:   # robots.txt asks for pauses: never go faster than that between this site's pages
            lo, hi = cfg["polite_ms"]
            cfg = cfg | {"polite_ms": [max(lo, delay * 1000), max(hi, delay * 1000 + 500)]}
        if src.get("mode") == "fetchhtml" and allowed:
            # the ajax urls get the same robots.txt check as the page
            base = first_url(src)
            ok = [t for t in (src.get("fetch_templates") or [src.get("fetch_template")])
                  if robots.check(ctx, urljoin(base, t.format(page=1)))[0]]
            src = dict(src, fetch_templates=ok)
            allowed = bool(ok)
        if not allowed:
            res.update(status="skipped", message="robots.txt disallows this page")
        else:
            RUNNERS[src.get("mode", "single")](page, src, col, res, cfg)
            # no links: if the site's own "no vacancies" text is there, the list is just empty right now
            if not col.items and src.get("empty_text"):
                res["none"] = empty_text_says(src["empty_text"], page.evaluate("document.body ? document.body.innerText : ''"))
    except Blocked as e:
        res.update(status="blocked", message=str(e))
    except Exception as e:
        res.update(status="fail", message=f"{type(e).__name__}: {e}"[:300])
        traceback.print_exc()
    finally:
        try:
            ctx.close()
        except Exception:
            pass
    items = list(col.items.values())
    res["count"] = len(items)
    res["duration_s"] = round(time.time() - t0, 1)
    none = res.pop("none", False)
    if res["status"] == "ok" and not items:
        if none:
            res.update(status="none", message=NO_OPENINGS + (f" ({res['message']})" if res["message"] else ""))
        else:
            res.update(status="empty", message=res["message"] or "no job links found - page layout may have changed")
    return res, items


def empty_text_says(pattern, text):
    try:
        return bool(re.search(pattern, text or "", re.I))
    except re.error:
        return False


def fetch_details(browser, jobs, order, cfg, data_dir, robots, verbose=False):
    ddir = Path(data_dir) / "details"
    ddir.mkdir(parents=True, exist_ok=True)
    ctx = new_context(browser)
    page = ctx.new_page()
    end = time.time() + cfg["detail_budget_s"]
    done = 0
    for jid in order:
        if done >= cfg["detail_max"] or time.time() > end:
            break
        job = jobs[jid]
        job["detail_tries"] = job.get("detail_tries", 0) + 1
        if not robots.check(ctx, job["url"])[0]:
            job["detail_status"] = "robots"
            job["detail_tries"] = cfg["detail_tries"]     # don't ask again
            continue
        robots.wait_turn(job["url"])
        try:
            open_page(page, job["url"], cfg)
            page.wait_for_timeout(1500)
            text = page.evaluate(DETAIL_JS)
        except Blocked as e:
            job["detail_status"] = "blocked"
            if verbose:
                log("  detail blocked", job["url"], e)
            continue
        except Exception as e:
            job["detail_status"] = "error"
            if verbose:
                log("  detail error", job["url"], type(e).__name__)
            continue
        text = clean_text(text, 15000)
        if len(text) < 150:
            job["detail_status"] = "short"
            continue
        (ddir / f"{jid}.txt").write_text(text)
        job["detail"] = True
        job["detail_status"] = "ok"
        job["hints"] = hints.analyse(job["title"], job.get("text", ""), text)
        done += 1
        polite(cfg)
    ctx.close()
    return done


# ---------------------------------------------------------------------------
# bookkeeping

def judge_health(src_id, res, health, cfg):
    """ok -> trusted for 'gone'. A big drop against the usual count is flagged instead."""
    hist = [h for h in health.get("history", {}).get(src_id, []) if h.get("status") == "ok" and h.get("count")]
    counts = [h["count"] for h in hist[-7:]]
    res["usual"] = int(statistics.median(counts)) if counts else None
    if res["status"] == "ok" and len(counts) >= 2 and res["count"] < cfg["drop_ratio"] * res["usual"]:
        res["status"] = "drop"
        res["message"] = f"only {res['count']} jobs, usually ~{res['usual']} - not marking anything gone"
    return res


def merge(prev_jobs, results, trusted, known_sources, now, baseline_sources=(), partial_sources=(), partial_days=30):
    """results: {source_id: [items]}. Returns (jobs, new_ids, gone_ids, back_ids).
    partial_sources only show part of their list (e.g. page 1), so missing there doesn't mean gone:
    their jobs go only after partial_days without being seen."""
    jobs = {k: dict(v) for k, v in prev_jobs.items()}
    new_ids, gone_ids, back_ids, seen = [], [], [], set()
    for sid, items in results.items():
        for it in items:
            jid = job_id(it["url"])
            if jid in seen:
                continue
            seen.add(jid)
            j = jobs.get(jid)
            if j is None:
                j = {"id": jid, "source": sid, "url": it["url"], "title": it["title"], "text": it["text"],
                     "first_seen": now, "last_seen": now, "status": "active"}
                if sid in baseline_sources:
                    j["baseline"] = True
                else:
                    new_ids.append(jid)
                j["hints"] = hints.analyse(j["title"], j["text"])
                jobs[jid] = j
                continue
            if j["status"] == "gone":
                back_ids.append(jid)
                j.pop("gone_since", None)
            j["status"], j["last_seen"] = "active", now
            if it["title"]:
                j["title"] = it["title"]
            if it["text"] and len(it["text"]) >= 0.6 * len(j.get("text", "")) and it["text"] != j.get("text"):
                j["text"] = it["text"]
                if not j.get("detail"):
                    j["hints"] = hints.analyse(j["title"], j["text"])
    cutoff = (datetime.fromisoformat(now) - timedelta(days=partial_days)).isoformat() if partial_sources else ""
    for jid, j in jobs.items():
        if j["status"] != "active" or jid in seen:
            continue
        if j["source"] in partial_sources:
            if j.get("last_seen", now) < cutoff:
                j["status"], j["gone_since"] = "gone", now
                gone_ids.append(jid)
            continue
        if j["source"] in trusted or j["source"] not in known_sources:
            j["status"], j["gone_since"] = "gone", now
            gone_ids.append(jid)
    return jobs, new_ids, gone_ids, back_ids


def purge(jobs, data_dir, keep_days, now):
    cutoff = (datetime.fromisoformat(now) - timedelta(days=keep_days)).isoformat()
    for jid in [k for k, j in jobs.items() if j["status"] == "gone" and j.get("gone_since", now) < cutoff]:
        jobs.pop(jid)
        try:
            (Path(data_dir) / "details" / f"{jid}.txt").unlink()
        except OSError:
            pass


def detail_order(jobs, new_ids, cfg):
    order = [j for j in new_ids if not jobs[j].get("detail")]
    rest = [j for j in jobs.values() if j["status"] == "active" and not j.get("detail")
            and j["id"] not in order and j.get("detail_tries", 0) < cfg["detail_tries"]]
    # backlog: newest first, then likely-interesting first (only an ordering, nothing is skipped)
    rest.sort(key=lambda j: (j.get("first_seen", ""), (j.get("hints") or {}).get("track") == "dev",
                             (j.get("hints") or {}).get("pay_month_max", 0)), reverse=True)
    return order + [j["id"] for j in rest]


def review_item(job, data_dir):
    d = {k: job.get(k) for k in ("id", "source", "title", "url", "first_seen")}
    d["card"] = job.get("text", "")
    d["hints"] = job.get("hints", {})
    if job.get("agent"):
        d["agent"] = job["agent"]
    if job.get("detail"):
        try:
            d["detail_excerpt"] = hints.excerpt((Path(data_dir) / "details" / f"{job['id']}.txt").read_text())
        except OSError:
            pass
    return d


def write_outputs(data_dir, jobs, sources, run, new_ids, gone_ids, back_ids):
    data_dir = Path(data_dir)
    names = {s["id"]: s.get("name", s["id"]) for s in sources}
    kinds = {s["id"]: s.get("kind", "") for s in sources}
    for j in jobs.values():
        j["source_name"] = names.get(j["source"], j["source"])
        j["kind"] = kinds.get(j["source"], "")
    ordered = sorted(jobs.values(), key=lambda j: j.get("first_seen", ""), reverse=True)
    save_json(data_dir / "jobs.json", {"updated": run["run_at"], "jobs": ordered})

    latest = {
        "run_at": run["run_at"],
        "duration_s": run["duration_s"],
        "counts": {"active": sum(j["status"] == "active" for j in jobs.values()),
                   "new": len(new_ids), "gone": len(gone_ids), "back": len(back_ids),
                   "baseline": run.get("baseline", 0)},
        "problems": run["problems"],
        "new": [review_item(jobs[i], data_dir) for i in new_ids],
        "back": [review_item(jobs[i], data_dir) for i in back_ids],
        "gone": [{k: jobs[i].get(k) for k in ("id", "source", "title", "url", "first_seen")} for i in gone_ids],
    }
    save_json(data_dir / "latest.json", latest)

    # one file per day, merged across runs, so a missed daily review can catch up
    day = run["run_at"][:10]
    dpath = data_dir / "days" / f"{day}.json"
    dd = load_json(dpath, {"date": day, "runs": [], "new": [], "gone": [], "back": []})
    dd["runs"].append(run["run_at"])
    for key, ids in (("new", new_ids), ("gone", gone_ids), ("back", back_ids)):
        dd[key] = list(dict.fromkeys(dd[key] + ids))
    save_json(dpath, dd)
    cutoff = (datetime.fromisoformat(run["run_at"]) - timedelta(days=35)).date().isoformat()
    for f in (data_dir / "days").glob("*.json"):
        if f.stem < cutoff:
            f.unlink()

    runs = load_json(data_dir / "runs.json", [])
    runs.append({k: run[k] for k in ("run_at", "duration_s", "problems")} | latest["counts"])
    save_json(data_dir / "runs.json", runs[-90:])
    write_overview(data_dir, jobs, names, run["run_at"], {s["id"]: s.get("scope", "") for s in sources})


OVERVIEW_DAYS = 60   # gone jobs and the day-by-day counts go back this far


def write_overview(data_dir, jobs, names, run_at, scopes=None):
    """overview.json: every job with its field, level, place and remote/hybrid label, plus how many
    appeared and disappeared each day. The phone page's and the app's map and charts read only this.
    Rows are arrays to keep the file small: see "columns"."""
    data_dir = Path(data_dir)
    fields, levels = labels.field_info(), labels.level_info()
    fidx = {f["id"]: i for i, f in enumerate(fields)}
    lidx = {lv["id"]: i for i, lv in enumerate(levels)}
    sources = sorted({j["source"] for j in jobs.values()})
    sidx = {sid: i for i, sid in enumerate(sources)}
    today = run_at[:10]
    since = (datetime.fromisoformat(run_at) - timedelta(days=OVERVIEW_DAYS)).date().isoformat()
    places, pidx, rows = [], {}, []
    new_by_day, gone_by_day = {}, {}
    ads_seen = set()        # the same ad listed in several cities: its pay counts once (column "repeat")
    for j in sorted(jobs.values(), key=lambda j: j.get("first_seen", ""), reverse=True):
        first = (j.get("first_seen") or "")[:10]
        gone = (j.get("gone_since") or "")[:10] if j.get("status") != "active" else ""
        if gone and gone < since:
            continue
        detail = ""
        if j.get("detail"):
            try:
                detail = (data_dir / "details" / f"{j['id']}.txt").read_text(encoding="utf-8")[:4000]
            except OSError:
                pass
        lab = labels.label(j.get("title", ""), j.get("text", ""), detail, (scopes or {}).get(j["source"], ""))
        # what Claude read in the ad beats the guesses from the title
        ag = j.get("agent") or {}
        if ag.get("level"):
            lab["level"] = ag["level"]
        if ag.get("remote") in ("remote", "hybrid"):
            lab["remote"] = ag["remote"]
        elif ag.get("remote") == "onsite":
            lab["remote"] = ""
        spot = labels.place_of(ag.get("place")) if ag.get("place") else None
        if spot:
            lab["place"], lab["lat"], lab["lon"] = spot
        f = fidx[lab["field"]]
        if first >= since and not j.get("baseline"):
            new_by_day.setdefault(first, [0] * len(fields))[f] += 1
        if gone:
            gone_by_day.setdefault(gone, [0] * len(fields))[f] += 1
        p = -1
        if lab["place"]:
            if lab["place"] not in pidx:
                pidx[lab["place"]] = len(places)
                places.append([lab["place"], lab["lat"], lab["lon"]])
            p = pidx[lab["place"]]
        h = j.get("hints") or {}
        pay_lo, pay_hi = labels.agent_pay_month(ag) if ag else (None, None)
        if pay_lo is None:
            pay_lo, pay_hi = h.get("pay_month_min"), h.get("pay_month_max")
        repeat = 0
        ad = labels.same_ad_key(j.get("title", ""), j.get("text", "")) if pay_lo else None
        if ad:
            k = (j["source"], j.get("status") == "active", ad, pay_lo, pay_hi)
            repeat = 1 if k in ads_seen else 0
            ads_seen.add(k)
        rows.append([j["id"], (j.get("title") or "")[:140], sidx[j["source"]], f, lidx[lab["level"]], p,
                     {"": 0, "hybrid": 1, "remote": 2}[lab["remote"]], 0 if j.get("status") == "active" else 1,
                     first, gone or None, pay_lo, pay_hi, j.get("url", ""),
                     1 if j.get("baseline") else 0, 1 if ag else 0, repeat])
    # the timeline starts at the radar's first day (or 60 days back once it's older than that)
    firsts = [(j.get("first_seen") or "")[:10] for j in jobs.values() if j.get("first_seen")]
    d = datetime.fromisoformat(max(since, min(firsts or [today])))
    days = []
    while d.date().isoformat() <= today:
        days.append(d.date().isoformat())
        d += timedelta(days=1)
    zero = [0] * len(fields)
    save_json(data_dir / "overview.json", {
        "updated": run_at,
        "columns": ["id", "title", "source", "field", "level", "place", "remote", "gone", "first_seen", "gone_since",
                    "pay_month_min", "pay_month_max", "url", "baseline", "checked", "repeat"],
        "fields": fields, "levels": levels,
        "sources": [{"id": sid, "name": names.get(sid, sid)} for sid in sources],
        "places": places,
        "places_credit": "Place coordinates: GeoNames (geonames.org), CC BY 4.0",
        "jobs": rows,
        "timeline": {"days": days, "new": [new_by_day.get(x, zero) for x in days],
                     "gone": [gone_by_day.get(x, zero) for x in days]},
    })


def keep_his_fields(src, items):
    """What a list keeps. One that covers every field (all of Magnet.me's traineeships) keeps only the fields he
    asked for: "only_fields". A worldwide board keeps only cards whose text says the job is open to him:
    "keep_text" must match the title + card, "drop_text" mustn't (regexes, e.g. remote "Anywhere" yes, "USA" no)."""
    want = src.get("only_fields")
    keep = re.compile(src["keep_text"], re.I) if src.get("keep_text") else None
    drop = re.compile(src["drop_text"], re.I) if src.get("drop_text") else None
    if not (want or keep or drop):
        return items
    scope = src.get("scope", "")
    out = []
    for it in items:
        blob = f"{it.get('title', '')}\n{it.get('text', '')}"
        if want and labels.field_of(it.get("title", ""), it.get("text", ""), scope) not in want:
            continue
        if (keep and not keep.search(blob)) or (drop and drop.search(blob)):
            continue
        out.append(it)
    return out


def read_inbox_file(f):
    try:
        raw = Path(f).read_bytes()
        if str(f).endswith(".gz"):
            raw = gzip.decompress(raw)
        return json.loads(raw)
    except (OSError, ValueError, EOFError):
        return None


def load_inbox(inbox_dir, by_id):
    """Jobs collected on his own computer: the desktop app (one file with every source, v2)
    or an older single-source send (v1). Only links that match a source's include patterns count.
    Returns (items per source, meta per source, ad texts by url, files, Claude's readings by url)."""
    out, meta, details, files, agent = {}, {}, {}, [], {}
    for f in sorted(list(Path(inbox_dir).glob("*.json")) + list(Path(inbox_dir).glob("*.json.gz"))):
        files.append(f)
        data = read_inbox_file(f)
        if not isinstance(data, dict):
            continue
        # what Claude read in each new ad, by link (the app's reading of jobs found here or on GitHub)
        for url, tags in (data.get("agent") or {}).items() if isinstance(data.get("agent"), dict) else []:
            tags = labels.clean_agent(tags)
            if tags and isinstance(url, str):
                agent[url] = {**tags, "at": str(data.get("collected_at") or "")[:19]}
        if data.get("v") == 2 and isinstance(data.get("sources"), dict):
            parts = data["sources"].items()
        elif data.get("source"):
            parts = [(data["source"], {"status": "ok" if data.get("complete") else "partial", **data})]
        else:
            continue
        for sid, part in parts:
            if sid not in by_id or not isinstance(part, dict):
                continue
            src = by_id[sid]
            inc = [re.compile(r, re.I) for r in src.get("include", [])]
            items = [it for it in part.get("items") or [] if isinstance(it, dict) and isinstance(it.get("url"), str)
                     and (not inc or any(r.search(it["url"]) for r in inc))]
            col = Collector(src.get("keep_query", False))
            col.add(items)
            out.setdefault(sid, {}).update(col.items)
            for it in items:
                if isinstance(it.get("detail"), str) and len(it["detail"]) >= 150:
                    url = normalize_url(it["url"], src.get("keep_query", False))
                    if url:
                        details[url] = clean_text(it["detail"], 15000)
            m = meta.setdefault(sid, {"complete": False, "pages": 0, "at": "", "status": "", "message": ""})
            ok = part.get("status", "ok") == "ok" and part.get("complete", True) is not False
            m["complete"] = m["complete"] or ok
            m["pages"] = max(m["pages"], int(part.get("pages") or 0))
            at = str(part.get("collected_at") or data.get("collected_at") or "")
            if at >= m["at"]:
                m["at"], m["status"], m["message"] = at, str(part.get("status") or ""), str(part.get("message") or "")
    return {k: list(v.values()) for k, v in out.items()}, meta, details, files, agent


# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default=str(DEFAULT_SOURCES))
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--only", help="comma separated source ids")
    ap.add_argument("--no-details", action="store_true")
    ap.add_argument("--detail-max", type=int)
    ap.add_argument("--dry-run", action="store_true", help="don't write anything")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--chrome", default=os.environ.get("CHROME_PATH"), help="use this Chrome binary")
    args = ap.parse_args(argv)

    conf = load_json(args.sources, None)
    if conf is None:
        sys.exit(f"can't read {args.sources}")
    cfg = DEFAULTS | conf.get("defaults", {})
    if args.detail_max is not None:
        cfg["detail_max"] = args.detail_max
    sources = [s for s in conf["sources"] if not s.get("disabled")]
    if args.list:
        for s in sources:
            log(f"{s['id']:<24} {s.get('mode', 'single'):<9} {s.get('kind', ''):<8} {first_url(s)}")
        return 0
    inbox_only = args.only == "inbox"          # "inbox" = just merge what his browser sent
    only = set(args.only.split(",")) if args.only and not inbox_only else None
    todo = [] if inbox_only else [s for s in sources if not only or s["id"] in only]
    if not todo and not inbox_only:
        sys.exit("no sources selected")

    data_dir = Path(args.data)
    by_id = sources_by_id(sources)
    imported, imeta, idetails, inbox_files, iagent = load_inbox(data_dir / "inbox", by_id)
    if inbox_only and not inbox_files:
        log("inbox is empty - nothing to merge")
        return 0
    state = load_json(data_dir / "jobs.json", {"jobs": []})
    prev_jobs = {j["id"]: j for j in state.get("jobs", [])}
    health = load_json(data_dir / "health.json", {"history": {}, "sources": {}})
    run_at = now_iso()
    t0 = time.time()

    results, report = {}, {}
    want_details = not (args.no_details or args.dry_run or inbox_only)
    pw = browser = None
    if todo or want_details:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        launch = {"headless": True}
        if args.chrome:
            launch["executable_path"] = args.chrome
        browser = pw.chromium.launch(**launch)
    robots = Robots()
    try:
        for src in todo:
            log(f"[{src['id']}] {src.get('mode', 'single')} {first_url(src)}")
            res, items = run_source(browser, src, cfg, robots)
            kept = keep_his_fields(src, items)
            if len(kept) != len(items):
                res["message"] = (res.get("message", "") + f" ({len(items) - len(kept)} left out: not his fields or not open to him)").strip()
                items, res["count"] = kept, len(kept)
            res = judge_health(src["id"], res, health, cfg)
            results[src["id"]] = items
            report[src["id"]] = res
            log(f"   -> {res['status']} {res['count']} jobs, {res['pages']} pages, {res['duration_s']}s {res['message']}")
            if args.verbose:
                for it in items[:200]:
                    log(f"      {it['title'][:70]:<70} {it['url']}")

        # what his computer collected counts like a run of that source; a link found by both is one job
        for sid in set(imported) | set(imeta):
            items = keep_his_fields(by_id.get(sid, {}), imported.get(sid, []))
            gh_status = report.get(sid, {}).get("status") if sid in results else None
            ran_here = gh_status == "ok"
            merged = {it["url"]: it for it in results.get(sid, [])}
            for it in items:
                merged.setdefault(it["url"], it)
            results[sid] = list(merged.values())
            m = imeta[sid]
            when = m["at"][:16].replace("T", " ")
            if not results[sid] and "none" in (m["status"], gh_status):
                # read fine (here and/or on his computer) and the site says it has no openings now
                who = " + ".join(w for w, st in ((f"your computer {when}", m["status"]), ("GitHub", gh_status)) if st == "none")
                status, msg = "none", f"{NO_OPENINGS} ({who})"
            elif m["complete"] or ran_here:
                status, msg = "ok", f"from your computer {when}" + (" + GitHub" if ran_here else "")
            elif items:
                status, msg = "partial", f"from your computer {when}: {m['status']} {m['message']}".strip()
            else:
                status, msg = m["status"] or "fail", f"from your computer {when}: {m['message']}".strip()
            res = {"status": status, "count": len(results[sid]), "pages": m["pages"], "duration_s": 0, "message": msg}
            report[sid] = judge_health(sid, res, health, cfg)
            log(f"[{sid}] from your computer -> {res['status']} {res['count']} jobs")

        trusted = {sid for sid, r in report.items() if r["status"] in GOOD}
        known = {s["id"] for s in sources}
        # a source's first run that finds anything is the baseline: index it, don't call it all "new"
        first_run = {sid for sid in report
                     if not any(h.get("count") for h in health.get("history", {}).get(sid, []))}
        # a source read only partly here (page 1) but read completely on his computer is complete
        partial = {s["id"] for s in sources if s.get("partial")} - {sid for sid, m in imeta.items() if m["complete"]}
        jobs, new_ids, gone_ids, back_ids = merge(prev_jobs, results, trusted, known, run_at, first_run, partial)

        # Claude's reading of the ad, done in the app: kept with the job, it beats the guesses on the map
        for j in (jobs.values() if not args.dry_run else []):
            tags = iagent.get(j["url"])
            if tags:
                j["agent"] = tags

        # ad texts his computer already fetched for new jobs
        for j in (jobs.values() if not args.dry_run else []):
            text = idetails.get(j["url"])
            if text and not j.get("detail"):
                (data_dir / "details").mkdir(parents=True, exist_ok=True)
                (data_dir / "details" / f"{j['id']}.txt").write_text(text)
                j["detail"], j["detail_status"] = True, "ok"
                j["hints"] = hints.analyse(j["title"], j.get("text", ""), text)

        n_details = 0
        if want_details:
            skip = {s["id"] for s in sources if s.get("no_details")}
            order = [j for j in detail_order(jobs, new_ids, cfg) if jobs[j]["source"] not in skip]
            n_details = fetch_details(browser, jobs, order, cfg, data_dir, robots, args.verbose)
    finally:
        if browser:
            browser.close()
        if pw:
            pw.stop()

    problems = find_problems(report, by_id)
    baseline = sum(1 for j in jobs.values() if j.get("baseline") and j["first_seen"] == run_at)
    run = {"run_at": run_at, "duration_s": round(time.time() - t0), "problems": problems, "baseline": baseline,
           "details_fetched": n_details}
    log(f"\nnew {len(new_ids)}, gone {len(gone_ids)}, back {len(back_ids)}, baseline {baseline}, "
        f"details {n_details}, problems {len(problems)}")
    for p in problems:
        log("  !", p)
    if args.dry_run:
        return 0

    purge(jobs, data_dir, cfg["keep_gone_days"], run_at)
    refresh_hints(jobs, data_dir)
    hist = health.setdefault("history", {})
    for sid, r in report.items():
        hist.setdefault(sid, []).append({"at": run_at, "status": r["status"], "count": r["count"]})
        hist[sid] = hist[sid][-20:]
    health["sources"] = {s["id"]: {"name": s.get("name", s["id"]), "kind": s.get("kind", ""), "url": first_url(s),
                                   **(report.get(s["id"]) or health.get("sources", {}).get(s["id"], {}))}
                         for s in sources}
    # problems = every source's latest state, so a quick inbox run doesn't hide the daily run's findings
    run["problems"] = problems = find_problems({k: v for k, v in health["sources"].items() if v.get("status")}, by_id)
    health["run_at"], health["problems"] = run_at, problems
    save_json(data_dir / "health.json", health)
    write_outputs(data_dir, jobs, sources, run, new_ids, gone_ids, back_ids)
    for f in inbox_files:          # merged: the sends are done
        f.unlink()
    # all sources broken at once is worth a red run in GitHub
    return 1 if report and all(r["status"] not in GOOD for r in report.values()) else 0


def refresh_hints(jobs, data_dir):
    """Every job's hints read again from its card and saved ad text, each run: a better reading (or a card
    that changed) then reaches the jobs the radar already had, not only the new ones."""
    ddir = Path(data_dir) / "details"
    for j in jobs.values():
        detail = ""
        if j.get("detail"):
            try:
                detail = (ddir / f"{j['id']}.txt").read_text(encoding="utf-8")
            except OSError:
                pass
        j["hints"] = hints.analyse(j.get("title", ""), j.get("text", ""), detail)


def sources_by_id(sources):
    return {s["id"]: s for s in sources}


def find_problems(report, by_id):
    # optional pages may be empty/blocked/partial; anything else that isn't "ok" (or "none": the site
    # itself says it has no openings) is worth a look
    return [f"{by_id[sid].get('name', sid)}: {r['status']} - {r.get('message', '')}"
            for sid, r in report.items()
            if sid in by_id and r.get("status") not in GOOD
            and not (by_id[sid].get("optional") and r.get("status") in ("empty", "skipped", "blocked", "partial"))]


if __name__ == "__main__":
    sys.exit(main())
