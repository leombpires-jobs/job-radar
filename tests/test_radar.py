# Tests run against a small fake job site on localhost, one route per pagination style.
#   pytest -q                      (uses $CHROME_PATH if set, else Playwright's own Chromium)

import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import hints  # noqa: E402
import radar  # noqa: E402

STATE = {"removed": set()}


def card(href, title, extra=""):
    return f'<li class="job"><a href="{href}">{title}</a><p>Zwolle · € 15,05 per uur · 40 uur {extra}</p></li>'


def page(body, title="Jobs", script=""):
    return f"<!doctype html><html><head><title>{title}</title></head><body>{body}<script>{script}</script></body></html>"


def jobs_html(prefix, n, start=0):
    return "".join(card(f"/job/{prefix}-{i}", f"Operator {prefix} {i}") for i in range(start, start + n)
                   if f"{prefix}-{i}" not in STATE["removed"])


class Handler(http.server.BaseHTTPRequestHandler):
    def send(self, body, ctype="text/html", status=200):
        data = body.encode()
        self.send_response(status)
        self.send_header("content-type", ctype + "; charset=utf-8")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        if p == "/robots.txt":
            return self.send("User-agent: *\nDisallow: /private\nDisallow: /*?secret=\n", "text/plain")
        if p == "/pages":
            n = int(q.get("page", 1))
            return self.send(page(f"<ul>{jobs_html('p' + str(n), 4) if n <= 3 else ''}</ul>"))
        if p == "/loadmore":
            # 5 jobs, a button adds 5 more each click up to 15
            script = """
              let shown = 5;
              document.getElementById('more').onclick = () => {
                setTimeout(() => {
                  const ul = document.querySelector('ul');
                  for (let i = shown; i < shown + 5; i++) ul.insertAdjacentHTML('beforeend',
                    `<li><a href="/job/lm-${i}">Monteur ${i}</a><p>Kampen € 3.100 - € 3.600 per maand</p></li>`);
                  shown += 5;
                  if (shown >= 15) document.getElementById('more').remove();
                }, 300);
              };"""
            return self.send(page(f"<ul>{jobs_html('lm', 5)}</ul><button id='more'>Toon volgende 5</button>", script=script))
        if p == "/lazy":
            # like real sites: more jobs when the bottom marker comes into view (only on a visible page)
            script = """
              let shown = 6;
              const ul = document.querySelector('ul');
              const io = new IntersectionObserver((es) => {
                if (!es.some((e) => e.isIntersecting) || shown >= 24) return;
                setTimeout(() => {
                  for (let i = shown; i < shown + 6; i++) ul.insertAdjacentHTML('beforeend',
                    `<li style="height:220px"><a href="/job/lz-${i}">Lazy job ${i}</a></li>`);
                  shown += 6;
                }, 250);
              });
              io.observe(document.getElementById('end'));"""
            items = "".join(f'<li style="height:220px"><a href="/job/lz-{i}">Lazy job {i}</a></li>' for i in range(6))
            return self.send(page(f"<ul>{items}</ul><div id='end'>end</div>", script=script))
        if p == "/pleasewait":
            # a check page that clears by itself after 2.5 s, like Science at Work's "Even geduld..."
            script = """
              setTimeout(() => {
                document.title = 'Vacatures';
                document.body.innerHTML = '<ul><li><a href="/job/pw-1">Analist 1</a></li><li><a href="/job/pw-2">Analist 2</a></li></ul>';
              }, 2500);"""
            return self.send(page("<p>Even geduld...</p>", title="Even geduld...", script=script))
        if p == "/scroll":
            script = """
              let shown = 6;
              window.addEventListener('scroll', () => {
                if (shown >= 18) return;
                if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 50) {
                  const ul = document.querySelector('ul');
                  for (let i = shown; i < shown + 6; i++) ul.insertAdjacentHTML('beforeend',
                    `<li style="height:200px"><a href="/job/sc-${i}">Picker ${i}</a></li>`);
                  shown += 6;
                }
              });"""
            items = "".join(f'<li style="height:200px"><a href="/job/sc-{i}">Picker {i}</a></li>' for i in range(6))
            return self.send(page(f"<ul>{items}</ul>", script=script))
        if p == "/capture":
            n = int(q.get("pg", 1))
            script = f"""
              fetch('/api/jobs', {{method: 'POST', body: JSON.stringify({{loc: ''}})}});
              fetch('/api/jobs', {{method: 'POST', body: JSON.stringify({{loc: 'Zwolle', pg: {n}}})}})
                .then(r => r.json()).then(d => document.body.insertAdjacentHTML('beforeend',
                  d.jobs.map(j => '<div class=card>' + j.jobTitle + '</div>').join('')));"""
            return self.send(page("<h1>results</h1>", script=script))
        if p == "/ajaxlist":
            return self.send(page("<div id=list>loading</div>"))
        if p == "/ajax":
            n = int(q.get("page", 1))
            kw = q.get("kw", "")
            html = "".join(f'<li><a href="/job/ax-{kw}-{n}-{i}">Junior dev {kw} {n}.{i}</a> Deventer</li>' for i in range(3)) if n <= 2 else ""
            return self.send(json.dumps({"html": html, "max": 2}), "application/json")
        if p == "/cookie":
            body = ('<div id="cc" style="position:fixed;inset:0;background:#fff"><button onclick="window.declined=1;'
                    'document.getElementById(\'cc\').remove()">Alles weigeren</button><button>Accepteren</button></div>'
                    + "<ul>" + jobs_html("ck", 2) + "</ul>")
            return self.send(page(body))
        if p == "/badges":
            cards = "".join(f'<li><a href="/job/bd-{i}"><span>Technisch</span><h3>Monteur {i}</h3><p>Zwolle € 20,50 per uur</p></a></li>'
                            for i in range(3))
            return self.send(page("<ul>" + cards + "</ul>"))
        if p == "/flaky":
            # first visit fails like an overloaded server, the retry works
            STATE["flaky_hits"] = STATE.get("flaky_hits", 0) + 1
            if STATE["flaky_hits"] == 1:
                return self.send("bad gateway", status=502)
            return self.send(page("<ul>" + jobs_html("fl", 2) + "</ul>"))
        if p == "/blocked":
            return self.send(page("checking your browser", title="Just a moment..."))
        if p == "/noopenings":
            # a careers page with no openings right now, like Nedfinity's: its own list says so
            return self.send(page("<h1>Werken bij</h1><a href='/solliciteer-nu'>Solliciteer nu</a>"
                                  "<div class=filters>Filters</div><p>Niets gevonden</p>"))
        if p == "/ajaxnone":
            # WP Job Manager's answer when its location search finds nothing (ATS Global, Netherlands)
            return self.send(json.dumps({"found_jobs": False, "html":
                                         '<li class="no_job_listings_found">There are no listings matching your search.</li>'}),
                             "application/json")
        if p == "/private":
            return self.send(page("<a href='/job/x-1'>x</a>"))
        if p.startswith("/job/"):
            text = ("<main><h1>Operator</h1><p>Wij zoeken een operator in Zwolle.</p>"
                    "<p>Je beheerst de Nederlandse taal in woord en geschrift.</p>"
                    "<p>Salaris € 2.900 - € 3.300 bruto per maand, 3-ploegendienst.</p>" + "<p>tekst</p>" * 40 + "</main>")
            return self.send(page(text, title="job"))
        self.send("not found", status=404)

    def do_POST(self):
        u = urlsplit(self.path)
        length = int(self.headers.get("content-length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if u.path == "/api/jobs":
            if body.get("loc") != "Zwolle":
                jobs = [{"jobTitle": "Noise job elsewhere", "jobId": "JN-999", "cityName": "Maastricht"}]
            else:
                n = body.get("pg", 1)
                jobs = [{"jobTitle": f"Productiemedewerker {n}.{i}", "jobId": f"JN-00{n}{i}", "cityName": "Kampen",
                         "minsalary": 2800, "maxsalary": 3400, "salaryTimeScale": "Maand", "workMaxHours": 40}
                        for i in range(3)] if n <= 2 else []
            return self.send(json.dumps({"jobs": jobs}), "application/json")
        self.send("{}", "application/json", 404)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


@pytest.fixture(scope="module")
def site():
    srv = Server(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    pw_mod = pytest.importorskip("playwright.sync_api")
    pw = pw_mod.sync_playwright().start()
    opts = {"headless": True}
    if os.environ.get("CHROME_PATH"):
        opts["executable_path"] = os.environ["CHROME_PATH"]
    b = pw.chromium.launch(**opts)
    yield b
    b.close()
    pw.stop()


FAST = radar.DEFAULTS | {"wait_ms": 200, "polite_ms": [0, 10], "timeout_ms": 8000}


def run(browser, src):
    return radar.run_source(browser, src, FAST, radar.Robots())


# --- modes -------------------------------------------------------------------

def test_pages(site, browser):
    res, items = run(browser, {"id": "t", "mode": "pages", "url_template": site + "/pages?page={page}",
                               "include": ["/job/"]})
    assert res["status"] == "ok", res
    assert len(items) == 12
    assert res["pages"] == 4          # 3 with jobs + the empty one that stops it
    one = next(i for i in items if i["url"].endswith("/job/p1-1"))
    assert "Operator p1 1" in one["text"] and "Operator p1 2" not in one["text"]   # card = one job
    assert hints.analyse(one["title"], one["text"])["pay_unit"] == "hour"


def test_loadmore(site, browser):
    res, items = run(browser, {"id": "t", "mode": "loadmore", "url": site + "/loadmore",
                               "include": ["/job/"], "loadmore_text": "^toon volgende"})
    assert res["status"] == "ok", res
    assert len(items) == 15


def test_scroll(site, browser):
    res, items = run(browser, {"id": "t", "mode": "scroll", "url": site + "/scroll", "include": ["/job/"],
                               "max_scrolls": 10})
    assert res["status"] == "ok", res
    assert len(items) == 18


def test_capture_skips_unfiltered_calls(site, browser):
    src = {"id": "t", "mode": "capture", "url_template": site + "/capture?pg={page}",
           "capture": {"url": "/api/jobs", "request_contains": "Zwolle", "items": "jobs",
                       "link": site + "/job/{slug:jobTitle}-{slug:cityName}/{lower:jobId}", "title": "jobTitle",
                       "pay": {"min": "minsalary", "max": "maxsalary", "unit": "salaryTimeScale"},
                       "text": ["cityName", "workMaxHours"]}}
    res, items = run(browser, src)
    assert res["status"] == "ok", res
    assert len(items) == 6
    assert not any("noise" in i["url"] for i in items)
    assert items[0]["url"].endswith("/job/productiemedewerker-1-0-kampen/jn-0010")
    h = hints.analyse(items[0]["title"], items[0]["text"])
    assert h["pay_unit"] == "month" and h["pay_max"] == 3400


def test_fetchhtml(site, browser):
    src = {"id": "t", "mode": "fetchhtml", "url": site + "/ajaxlist",
           "fetch_templates": ["/ajax?page={page}&kw=junior", "/ajax?page={page}&kw=trainee"],
           "json_field": "html", "include": ["/job/ax-"]}
    res, items = run(browser, src)
    assert res["status"] == "ok", res
    assert len(items) == 12


def test_cookie_banner_declined(site, browser):
    ctx = radar.new_context(browser)
    pg = ctx.new_page()
    radar.open_page(pg, site + "/cookie", FAST)
    assert pg.evaluate("window.declined") == 1
    ctx.close()


def test_blocked_and_robots(site, browser):
    res, _ = run(browser, {"id": "t", "mode": "single", "url": site + "/blocked", "include": ["/job/"]})
    assert res["status"] == "blocked"
    res, _ = run(browser, {"id": "t", "mode": "single", "url": site + "/private", "include": ["/job/"]})
    assert res["status"] == "skipped"


def test_title_from_heading_not_badge(site, browser):
    res, items = run(browser, {"id": "t", "mode": "single", "url": site + "/badges", "include": ["/job/"]})
    assert res["status"] == "ok" and len(items) == 3
    assert sorted(i["title"] for i in items) == ["Monteur 0", "Monteur 1", "Monteur 2"]


def test_retry_after_502(site, browser, monkeypatch):
    monkeypatch.setattr(radar.time, "sleep", lambda s: None)
    STATE["flaky_hits"] = 0
    res, items = run(browser, {"id": "t", "mode": "single", "url": site + "/flaky", "include": ["/job/"],
                               "wait_first_ms": 3000})
    assert res["status"] == "ok" and len(items) == 2
    assert STATE["flaky_hits"] == 2


def test_empty_page_is_reported(site, browser):
    res, items = run(browser, {"id": "t", "mode": "single", "url": site + "/pages?page=9", "include": ["/job/"],
                               "wait_first_ms": 1500})
    assert res["status"] == "empty" and not items
    # an empty_text that isn't on the page changes nothing: still "page layout may have changed"
    res, _ = run(browser, {"id": "t", "mode": "single", "url": site + "/pages?page=9", "include": ["/job/"],
                           "empty_text": "Niets gevonden"})
    assert res["status"] == "empty"


def test_empty_text_means_no_openings(site, browser):
    # the site's own "nothing found" text: no openings right now, not a broken page
    src = {"id": "t", "mode": "single", "url": site + "/noopenings", "include": ["/vacature/"]}
    res, items = run(browser, src)
    assert res["status"] == "empty" and not items
    res, items = run(browser, dict(src, empty_text="Niets gevonden"))
    assert res["status"] == "none" and not items and res["message"] == radar.NO_OPENINGS
    # same for an ajax list (WP Job Manager's location search)
    res, items = run(browser, {"id": "t", "mode": "fetchhtml", "url": site + "/ajaxlist", "fetch_template": "/ajaxnone?page={page}",
                               "json_field": "html", "include": ["/job/"], "empty_text": "no listings matching your search"})
    assert res["status"] == "none" and not items


# --- full run: baseline, then new / gone / back --------------------------------

def cli(args):
    # the real command, in its own process (a second sync Playwright can't share this one)
    script = Path(__file__).resolve().parent.parent / "scraper" / "radar.py"
    r = subprocess.run([sys.executable, str(script)] + args, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:])
    return r.returncode


def test_full_run(site, tmp_path):
    conf = {"defaults": {"wait_ms": 200, "polite_ms": [0, 10], "timeout_ms": 8000, "detail_budget_s": 60},
            "sources": [{"id": "pg", "name": "Pages", "mode": "pages", "url_template": site + "/pages?page={page}",
                         "include": ["/job/"]},
                        {"id": "lm", "name": "Load more", "mode": "loadmore", "url": site + "/loadmore",
                         "include": ["/job/"], "loadmore_text": "^toon volgende"}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    chrome = ["--chrome", os.environ["CHROME_PATH"]] if os.environ.get("CHROME_PATH") else []
    args = ["--sources", str(sp), "--data", str(data)] + chrome
    radar_main = cli

    STATE["removed"] = set()
    assert radar_main(args) == 0
    latest = json.loads((data / "latest.json").read_text())
    assert latest["counts"]["baseline"] == 27 and latest["counts"]["new"] == 0
    jobs = json.loads((data / "jobs.json").read_text())["jobs"]
    assert len(jobs) == 27
    assert any(j.get("detail") for j in jobs)              # details fetched for the backlog
    assert list((data / "details").glob("*.txt"))
    detailed = next(j for j in jobs if j.get("detail"))
    assert detailed["hints"].get("dutch_required") is True

    # second run: one job disappears from a healthy source
    STATE["removed"] = {"p1-0"}
    assert radar_main(args + ["--no-details"]) == 0
    latest = json.loads((data / "latest.json").read_text())
    assert latest["counts"]["gone"] == 1
    assert latest["gone"][0]["url"].endswith("/job/p1-0")

    # third run: it's back
    STATE["removed"] = set()
    assert radar_main(args + ["--no-details"]) == 0
    latest = json.loads((data / "latest.json").read_text())
    assert latest["counts"]["back"] == 1
    health = json.loads((data / "health.json").read_text())
    assert health["sources"]["pg"]["status"] == "ok" and health["sources"]["pg"]["count"] == 12
    assert (data / "days").exists() and (data / "runs.json").exists()


def test_inbox_from_browser(tmp_path):
    # what the "Send to radar" bookmark commits; merged by a run with --only inbox (no browser needed)
    conf = {"sources": [{"id": "olympia", "name": "Olympia", "mode": "pages", "optional": True, "no_details": True,
                         "url_template": "https://www.olympia.nl/zoeken?page={page}", "include": ["olympia\\.nl/vacature/"]}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    inbox = data / "inbox"
    inbox.mkdir(parents=True)

    def send(urls, name):
        items = [{"url": u, "title": "Operator " + u[-1], "text": "Zwolle € 3.100 - € 3.600 per maand"} for u in urls]
        items.append({"url": "https://evil.example/x", "title": "junk", "text": ""})     # not an Olympia job: ignored
        (inbox / name).write_text(json.dumps({"v": 1, "source": "olympia", "complete": True, "pages": 3,
                                              "collected_at": "2026-11-28T18:00:00Z", "items": items}))

    send(["https://www.olympia.nl/vacature/a", "https://www.olympia.nl/vacature/b"], "olympia-1.json")
    assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0
    jobs = json.loads((data / "jobs.json").read_text())["jobs"]
    assert sorted(j["url"][-1] for j in jobs) == ["a", "b"]
    assert all(j.get("baseline") for j in jobs)            # first send = baseline
    assert not list(inbox.glob("*.json"))                   # merged files are removed
    health = json.loads((data / "health.json").read_text())
    assert health["sources"]["olympia"]["status"] == "ok" and "computer" in health["sources"]["olympia"]["message"]

    send(["https://www.olympia.nl/vacature/b", "https://www.olympia.nl/vacature/c"], "olympia-2.json")
    assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0
    latest = json.loads((data / "latest.json").read_text())
    assert latest["counts"]["new"] == 1 and latest["new"][0]["url"].endswith("/c")
    assert latest["counts"]["gone"] == 1 and latest["gone"][0]["url"].endswith("/a")


def test_inbox_v2_from_desktop_app(tmp_path):
    # the desktop app sends every source in one gzipped file; it merges with what GitHub finds
    import gzip
    conf = {"sources": [
        {"id": "olympia", "name": "Olympia", "mode": "pages", "optional": True, "no_details": True,
         "url_template": "https://www.olympia.nl/zoeken?page={page}", "include": ["olympia\\.nl/vacature/"]},
        {"id": "saw", "name": "Science at Work", "mode": "pages", "partial": True, "max_pages": 1,
         "url_template": "https://www.scienceatwork.nl/vacatures?page={page}", "include": ["scienceatwork\\.nl/job/"]},
        {"id": "rabo", "name": "Rabobank", "mode": "single", "url": "https://rabobank.jobs/x", "include": ["rabobank"]}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    inbox = data / "inbox"
    inbox.mkdir(parents=True)
    ad = "Je beheerst de Nederlandse taal in woord en geschrift. " * 5

    def send(name, oly, saw, rabo_status="ok"):
        payload = {"v": 2, "device": "desktop-app", "collected_at": "2026-11-28T19:15:00Z", "sources": {
            "olympia": {"status": "ok", "complete": True, "pages": 3,
                        "items": [{"url": f"https://www.olympia.nl/vacature/{x}", "title": f"Operator {x}",
                                   "text": "Zwolle € 3.100 per maand", "detail": ad} for x in oly]},
            "saw": {"status": "ok", "complete": True, "pages": 6,
                    "items": [{"url": f"https://www.scienceatwork.nl/job/{x}", "title": f"Analist {x}", "text": "Lab"} for x in saw]},
            "rabo": {"status": rabo_status, "complete": rabo_status == "ok", "pages": 0, "message": "HTTP 403", "items": []}},
            # what Claude read in an ad, in the app: kept (cleaned) and used on the map
            "agent": {"https://www.olympia.nl/vacature/a": {"level": "junior", "pay_min": 15, "pay_per": "hour", "hours_max": 40,
                                                              "dutch": "required", "place": "Kampen", "remote": "hybrid",
                                                              "skills": ["forklift"], "english": "unknown", "bogus": "x"}}}
        (inbox / name).write_bytes(gzip.compress(json.dumps(payload).encode()))

    send("device-1.json.gz", ["a", "b"], ["s1", "s2"], rabo_status="blocked")
    assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0
    jobs = {j["url"].rsplit("/", 1)[1]: j for j in json.loads((data / "jobs.json").read_text())["jobs"]}
    assert set(jobs) == {"a", "b", "s1", "s2"}
    assert jobs["a"]["detail"] and (data / "details" / f"{jobs['a']['id']}.txt").exists()   # ad text from the app
    assert jobs["a"]["hints"].get("dutch_required") is True
    ag = jobs["a"]["agent"]
    assert ag["level"] == "junior" and ag["dutch"] == "required" and ag["skills"] == ["forklift"]
    assert "bogus" not in ag and "english" not in ag and "agent" not in jobs["b"]
    ov = json.loads((data / "overview.json").read_text())
    col = {c: i for i, c in enumerate(ov["columns"])}
    row = next(r for r in ov["jobs"] if r[col["url"]].endswith("/a"))
    assert ov["levels"][row[col["level"]]]["id"] == "junior" and row[col["checked"]] == 1
    assert ov["places"][row[col["place"]]][0] == "Kampen" and row[col["remote"]] == 1
    assert row[col["pay_month_min"]] == round(15 * 40 * 4.33)
    health = json.loads((data / "health.json").read_text())
    assert health["sources"]["rabo"]["status"] == "blocked"
    assert any("Rabobank" in p for p in health["problems"])
    assert not list(inbox.iterdir())

    # second send: s1 is gone - a complete read on his computer may say so even for a "partial" source
    send("device-2.json.gz", ["a", "b", "c"], ["s2"])
    assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0
    latest = json.loads((data / "latest.json").read_text())
    assert {g["url"].rsplit("/", 1)[1] for g in latest["gone"]} == {"s1"}
    assert [n["url"].rsplit("/", 1)[1] for n in latest["new"]] == ["c"]
    assert latest["new"][0].get("detail_excerpt")                     # the review sees the ad text
    health = json.loads((data / "health.json").read_text())
    assert health["sources"]["rabo"]["status"] == "ok" and not health["problems"]


def test_inbox_no_openings_from_desktop_app(tmp_path):
    # the app read a careers page and the site itself said "no openings": its old jobs go, and that's no problem
    import gzip
    conf = {"sources": [{"id": "ned", "name": "Nedfinity", "mode": "single", "url": "https://www.nedfinity.com/werken-bij",
                         "include": ["nedfinity\\.com/werken-bij/.+"], "empty_text": "Niets gevonden"}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    (data / "inbox").mkdir(parents=True)

    def send(name, status, slugs, at):
        items = [{"url": f"https://www.nedfinity.com/werken-bij/{s}", "title": f"Developer {s}", "text": "Zwolle"} for s in slugs]
        payload = {"v": 2, "device": "desktop-app", "collected_at": at, "sources": {
            "ned": {"status": status, "complete": True, "pages": 1, "items": items,
                    "message": radar.NO_OPENINGS if status == "none" else ""}}}
        (data / "inbox" / name).write_bytes(gzip.compress(json.dumps(payload).encode()))
        assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0

    send("d1.json.gz", "ok", ["a", "b"], "2026-11-29T10:00:00Z")
    send("d2.json.gz", "ok", ["a", "b"], "2026-11-29T22:00:00Z")     # two good reads: "usually 2"
    send("d3.json.gz", "none", [], "2026-11-30T10:00:00Z")
    latest = json.loads((data / "latest.json").read_text())
    assert {g["url"].rsplit("/", 1)[1] for g in latest["gone"]} == {"a", "b"}   # not held back as a "drop"
    health = json.loads((data / "health.json").read_text())
    assert health["sources"]["ned"]["status"] == "none" and radar.NO_OPENINGS in health["sources"]["ned"]["message"]
    assert not health["problems"]                                    # not optional, still no problem


def test_find_problems_skips_no_openings():
    by_id = {"a": {"name": "A"}, "b": {"name": "B"}, "c": {"name": "C", "optional": True}}
    report = {"a": {"status": "none", "message": radar.NO_OPENINGS}, "b": {"status": "empty", "message": "x"},
              "c": {"status": "empty", "message": "x"}}
    assert radar.find_problems(report, by_id) == ["B: empty - x"]


def test_only_fields_keeps_his_fields(tmp_path):
    # a list of every traineeship keeps only the fields he asked for, also when the app sent it
    import gzip
    conf = {"sources": [{"id": "trainees", "name": "All traineeships", "mode": "pages", "optional": True,
                         "url_template": "https://magnet.me/t?page={page}", "include": ["magnet\\.me/v/"],
                         "only_fields": ["trainee", "data", "test", "sw"]}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    (data / "inbox").mkdir(parents=True)
    titles = ["Traineeship Data Science", "Finance Traineeship", "Software Tester", "HR traineeship", "Data Analist",
              "Traineeship Actuarieel Specialist"]
    payload = {"v": 2, "device": "desktop-app", "collected_at": "2026-11-30T11:00:00Z", "sources": {
        "trainees": {"status": "ok", "complete": True, "pages": 2,
                     "items": [{"url": f"https://magnet.me/v/{i}", "title": t, "text": t} for i, t in enumerate(titles)]}}}
    (data / "inbox" / "device-1.json.gz").write_bytes(gzip.compress(json.dumps(payload).encode()))
    assert cli(["--sources", str(sp), "--data", str(data), "--only", "inbox"]) == 0
    kept = sorted(j["title"] for j in json.loads((data / "jobs.json").read_text())["jobs"])
    assert kept == ["Data Analist", "Software Tester", "Traineeship Data Science"]
    assert json.loads((data / "health.json").read_text())["sources"]["trainees"]["count"] == 3


# --- pure functions -----------------------------------------------------------

def test_merge_does_not_mark_gone_for_untrusted_source():
    prev = {"a": {"id": "a", "source": "s1", "url": "u1", "title": "A", "text": "", "status": "active",
                  "first_seen": "x", "last_seen": "x"},
            "b": {"id": "b", "source": "s2", "url": "u2", "title": "B", "text": "", "status": "active",
                  "first_seen": "x", "last_seen": "x"}}
    jobs, new, gone, back = radar.merge(prev, {"s1": [], "s2": []}, trusted={"s1"}, known_sources={"s1", "s2"},
                                        now="2026-11-28T05:00:00+00:00")
    assert gone == ["a"]
    assert jobs["b"]["status"] == "active"


def test_merge_new_and_back():
    url = "https://x.nl/job/1"
    jid = radar.job_id(url)
    prev = {jid: {"id": jid, "source": "s", "url": url, "title": "T", "text": "", "status": "gone",
                  "gone_since": "y", "first_seen": "x", "last_seen": "x"}}
    items = [{"url": url, "title": "T", "text": "t"}, {"url": "https://x.nl/job/2", "title": "N", "text": "n"}]
    jobs, new, gone, back = radar.merge(prev, {"s": items}, {"s"}, {"s"}, "now")
    assert back == [jid] and len(new) == 1 and not gone
    assert "gone_since" not in jobs[jid]


def test_partial_source_keeps_jobs_until_expiry():
    prev = {"a": {"id": "a", "source": "p", "url": "u1", "title": "A", "text": "", "status": "active",
                  "first_seen": "2026-11-01T05:00:00+00:00", "last_seen": "2026-11-27T05:00:00+00:00"},
            "b": {"id": "b", "source": "p", "url": "u2", "title": "B", "text": "", "status": "active",
                  "first_seen": "2026-10-01T05:00:00+00:00", "last_seen": "2026-10-20T05:00:00+00:00"}}
    jobs, new, gone, back = radar.merge(prev, {"p": []}, trusted={"p"}, known_sources={"p"},
                                        now="2026-11-28T05:00:00+00:00", partial_sources={"p"})
    assert jobs["a"]["status"] == "active"          # just not on page 1 today
    assert gone == ["b"]                            # unseen for over 30 days


def test_normalize_url():
    assert radar.normalize_url("https://A.nl/vacature/1?location=Zwolle&page=2#top") == "https://a.nl/vacature/1"
    assert radar.normalize_url("https://A.nl/job?utm_source=x&id=5#top", keep_query=True) == "https://a.nl/job?id=5"


def test_fix_title():
    assert radar.fix_title("Bekijk vacature", "Nieuw\nOperator 3 ploegen\nZwolle") == "Operator 3 ploegen"
    assert radar.fix_title("Lasser", "") == "Lasser"
    assert radar.fix_title("/Fullstack Developer", "/Fullstack Developer\nDeventer") == "Fullstack Developer"
    card = "Randstad Professional\nAgentic Engineer, Scania Logistics\nRandstad Professional\nZwolle"
    assert radar.fix_title("Randstad Professional", card) == "Agentic Engineer, Scania Logistics"


def test_robots_wildcards():
    rules = radar.parse_robots("""
User-agent: *
Disallow: /vacatures?page=*&
Allow: /vacatures?page=
Disallow: /vacatures?
Disallow: /*search=

User-agent: AhrefsBot
Disallow: /
""")
    ok = lambda u: radar.robots_allows(rules, "https://olympia.nl" + u)  # noqa: E731
    assert ok("/zoeken?lat=1&loc=Zwolle&page=2")
    assert ok("/vacatures?page=3")
    assert not ok("/vacatures?page=3&sort=x")
    assert not ok("/vacatures?loc=zwolle")
    assert not ok("/jobs?search=x")
    assert ok("/vacature/123")


@pytest.mark.parametrize("text,lo,hi,unit", [
    ("€ 3.100 - € 3.600 per maand", 3100, 3600, "month"),
    ("€ 15,05 per uur", 15.05, 15.05, "hour"),
    ("€20.11–21.48/h", 20.11, 21.48, "hour"),
    ("Salaris: € 3.516 - € 5.021", 3516, 5021, "month"),
    ("€ 2800 - € 3400 per maand", 2800, 3400, "month"),
    ("tot € 19,49 bruto per uur", 19.49, 19.49, "hour"),
    ("€42,000 - €60,000 per year", 42000, 60000, "year"),
])
def test_pay(text, lo, hi, unit):
    pays = hints.find_pay(text)
    assert pays, text
    a, b, u, _ = pays[0]
    assert (a, b, u) == (lo, hi, unit)


def test_pay_ignores_small_extras():
    assert hints.find_pay("reiskosten € 0,23 per km en € 500 bonus") == []


def test_language_hints():
    h = hints.analyse("Operator", "", "Je beheerst de Nederlandse taal in woord en geschrift. Dit is een fulltime baan bij ons team in Zwolle.")
    assert h.get("dutch_required") is True
    h = hints.analyse("Production worker", "", "You speak Dutch or English. We offer a great team and you will work in shifts with us.")
    assert h.get("english_ok") is True
    assert h.get("dutch_required") is None
    assert h.get("shifts") is True


def test_track_hint():
    assert hints.analyse("Junior .NET Developer")["track"] == "dev"
    assert hints.analyse("Procesoperator 5 ploegen")["track"] == "stepup"
