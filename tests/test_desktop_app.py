"""The desktop app (desktop/app.html) end to end. This test plays the Claude desktop API (files in a
temp home folder, processes started for real), so the app starts a real Chrome over its pipe, reads
the fake job site, and sends to a fake GitHub that runs the real radar.py merge on what arrives.
    python -m pytest -q tests/test_desktop_app.py"""
import base64
import codecs
import gzip
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import pytest

import test_radar as T

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "github_pat_" + "T" * 40

# --- the desktop API, as far as the app uses it -------------------------------------------------
MOCK_JS = r"""
(() => {
  const py = async (op, ...a) => { const r = await window.__py(op, ...a); if (r.error) throw new Error(r.error); return r.ok; };
  const perms = { 'full-access': 'prompt', notifications: 'prompt', 'menu-bar': 'prompt' };
  const proc = (cmd, args) => {
    const h = { data: [], err: [], exit: [], close: [], error: [] };
    let id = null;
    const ready = window.__py('proc_spawn', cmd, args).then((r) => {
      if (r.error) { setTimeout(() => h.error.forEach((f) => f(new Error(r.error))), 0); return; }
      id = r.ok;
      poll();
    });
    async function poll() {
      const r = (await window.__py('proc_poll', id)).ok;
      if (r.out) h.data.forEach((f) => f(r.out));
      if (r.err) h.err.forEach((f) => f(r.err));
      if (r.done) { h.exit.forEach((f) => f(r.code, null)); h.close.forEach((f) => f(r.code, null)); return; }
      setTimeout(poll, 15);
    }
    return {
      pid: ready.then(() => id),
      stdout: { on: (e, f) => h.data.push(f) },
      stderr: { on: (e, f) => h.err.push(f) },
      stdin: { write: async (t) => { await ready; return py('proc_write', id, t); }, end: async () => { await ready; return py('proc_end', id); } },
      on: (e, f) => { (h[e] || (h[e] = [])).push(f); },
      kill: async () => { await ready; return py('proc_kill', id); },
    };
  };
  const desktop = {
    install: { state: async () => 'installed', request: async () => 'installed' },
    permissions: {
      state: async (n) => (n ? perms[n] : { ...perms, overlay: 'unavailable', shortcuts: 'unavailable' }),
      request: async (names) => { for (const n of names || Object.keys(perms)) if (perms[n] === 'prompt') perms[n] = 'granted'; return { ...perms }; },
      manage: async () => {},
    },
    window: { setOptions: async (o) => ({ applied: 'now', reloading: false, options: o }), show: async () => {}, hide: async () => {} },
    app: { dock: { setIcon: async (u) => { window.__icon = u; return { written: false }; }, setBadge: async (t) => { window.__badge = t; return true; } } },
    fs: {
      readFile: (p, e) => py('fs_read', p, e || null), writeFile: (p, d, e) => py('fs_write', p, d),
      mkdir: (p, o) => py('fs_mkdir', p), rm: (p, o) => py('fs_rm', p, !!(o && o.force)), rename: (a, b) => py('fs_rename', a, b),
      readdir: (p) => py('fs_readdir', p), exists: (p) => py('fs_exists', p),
    },
    childProcess: { spawn: (c, a) => proc(c, a || []) },
    os: { platform: async () => 'linux', homedir: () => py('homedir') },
    shell: { openPath: async () => {}, showItemInFolder: async () => {}, trashItem: async () => {} },
    notification: { show: async (o) => { window.__notes.push(o.body); } },
    tray: { set: async (o) => { window.__tray = (o.menu || []).map((m) => m.label || ''); return true; }, remove: async () => {} },
  };
  // Claude reading an ad: the same answer for every ad, counted
  const sample = async () => ({ text: '{}', truncated: false });
  sample.json = async (input, opts) => {
    window.__reads = (window.__reads || 0) + 1;
    if (!/Ad text:/.test(input) || !opts || opts.modelTier !== 'quick') throw { code: 'bad_request', message: 'unexpected call' };
    return { level: 'junior', hours_min: 32, hours_max: 40, schedule: ['day'], pay_min: 3000, pay_max: 3400, pay_per: 'month',
             dutch: 'not needed', english: 'required', diploma: 'hbo', skills: ['C#', 'SQL'], place: 'Zwolle', summary: 'Test job', extra: 1 };
  };
  window.__notes = [];
  window.claude = { use: async (n) => (n === 'desktop' ? desktop : n === 'sample' ? sample : null) };
})();
"""


class Desk:
    """Python side of the mock: files under a temp home, real processes."""

    def __init__(self, home, chrome):
        self.home, self.chrome = Path(home), chrome
        self.procs, self.next = {}, 1
        self.spawned = []

    def call(self, op, *a):
        try:
            return {"ok": getattr(self, op)(*a)}
        except FileNotFoundError as e:
            return {"error": f"ENOENT: {e}"}
        except Exception as e:  # noqa: BLE001 - every error goes back to the page, like the real API
            return {"error": f"EIO: {e}"}

    def homedir(self):
        return str(self.home)

    def fs_read(self, p, enc):
        return Path(p).read_text(encoding="utf-8")

    def fs_write(self, p, data):
        Path(p).write_text(data, encoding="utf-8")

    def fs_mkdir(self, p):
        Path(p).mkdir(parents=True, exist_ok=True)

    def fs_rm(self, p, force):
        if Path(p).is_dir():
            shutil.rmtree(p)
        elif Path(p).exists() or not force:
            Path(p).unlink()

    def fs_rename(self, a, b):
        Path(a).rename(b)

    def fs_readdir(self, p):
        return [{"name": x.name, "isFile": x.is_file(), "isDirectory": x.is_dir(), "isSymbolicLink": x.is_symlink()}
                for x in Path(p).iterdir()]

    def fs_exists(self, p):
        return Path(p).exists()

    def proc_spawn(self, cmd, args):
        # a missing program raises FileNotFoundError: the page gets it as an 'error' event
        p = subprocess.Popen([cmd] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pid = self.next
        self.next += 1
        st = {"p": p, "out": [], "err": [], "lock": threading.Lock(), "open": 2}

        def reader(stream, key):
            dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
            while True:
                b = os.read(stream.fileno(), 65536)
                if not b:
                    break
                with st["lock"]:
                    st[key].append(dec.decode(b))
            with st["lock"]:
                st["open"] -= 1

        for stream, key in ((p.stdout, "out"), (p.stderr, "err")):
            threading.Thread(target=reader, args=(stream, key), daemon=True).start()
        self.procs[pid] = st
        self.spawned.append([cmd] + args)
        return pid

    def proc_poll(self, pid):
        st = self.procs[pid]
        with st["lock"]:
            out, err = "".join(st["out"]), "".join(st["err"])
            st["out"].clear()
            st["err"].clear()
            drained = st["open"] == 0
        code = st["p"].poll()
        return {"out": out, "err": err, "done": drained and code is not None, "code": code}

    def proc_write(self, pid, text):
        p = self.procs[pid]["p"]
        try:
            p.stdin.write(text.encode("utf-8"))
            p.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def proc_end(self, pid):
        try:
            self.procs[pid]["p"].stdin.close()
        except (BrokenPipeError, ValueError):
            pass

    def proc_kill(self, pid):
        p = self.procs[pid]["p"]
        if p.poll() is None:
            p.terminate()

    def stop_all(self):
        for st in self.procs.values():
            if st["p"].poll() is None:
                st["p"].kill()


# --- GitHub, as far as the app uses it ---------------------------------------------------------
class FakeGitHub(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, data_dir, sources_path):
        super().__init__(("127.0.0.1", 0), GHHandler)
        self.data, self.sources_path = Path(data_dir), Path(sources_path)
        self.puts, self.dispatches, self.runs = [], [], []
        self.fail_puts = 0
        self.auth_seen = set()
        self.cors = True     # off: browsers can't call it, so the app has to fall back to curl

    def merge(self, run):
        run["status"] = "in_progress"
        r = subprocess.run([sys.executable, str(ROOT / "scraper" / "radar.py"), "--sources", str(self.sources_path),
                            "--data", str(self.data), "--only", "inbox"], capture_output=True, text=True, timeout=120)
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
        run["status"], run["conclusion"] = "completed", "success" if r.returncode == 0 else "failure"


class GHHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body="", ctype="application/json"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        # like api.github.com: no page scripts on its own pages, but CORS for any origin
        self.send_header("Content-Security-Policy", "default-src 'none'")
        if self.server.cors:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        if self.server.cors:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Accept, X-GitHub-Api-Version")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def authed(self):
        self.server.auth_seen.add(self.headers.get("Authorization", ""))
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self.reply(401, '{"message":"Bad credentials"}')
            return False
        return True

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.reply(200, '{"current_user_url":"x"}')
        if u.path == "/favicon.ico":   # the browser tab asks for it by itself
            return self.reply(404, "")
        if not self.authed():
            return
        if u.path == "/repos/o/r":
            return self.reply(200, '{"full_name":"o/r"}')
        m = re.fullmatch(r"/repos/o/r/contents/(.+)", u.path)
        if m:
            path = m.group(1)
            f = self.server.sources_path if path == "scraper/sources.json" else ROOT / path if path.startswith("scraper/") \
                else self.server.data / path[len("docs/data/"):] if path.startswith("docs/data/") else None
            if not f or not f.exists():
                return self.reply(404, '{"message":"Not Found"}')
            return self.reply(200, f.read_text(encoding="utf-8"), "application/vnd.github.raw")
        if u.path == "/repos/o/r/actions/workflows/scrape.yml/runs":
            return self.reply(200, json.dumps({"workflow_runs": self.server.runs[::-1]}))
        self.reply(404, "{}")

    def do_PUT(self):
        if not self.authed():
            return
        m = re.fullmatch(r"/repos/o/r/contents/docs/data/inbox/([\w.-]+)", urlparse(self.path).path)
        b = self.body()
        if not m:
            return self.reply(404, '{"message":"Not Found"}')
        if self.server.fail_puts:
            self.server.fail_puts -= 1
            return self.reply(500, '{"message":"Server Error"}')
        raw = base64.b64decode(b["content"])
        (self.server.data / "inbox").mkdir(parents=True, exist_ok=True)
        (self.server.data / "inbox" / m.group(1)).write_bytes(raw)
        self.server.puts.append({"name": m.group(1), "raw": raw, "message": b.get("message"), "branch": b.get("branch")})
        self.reply(201, '{"content":{}}')

    def do_POST(self):
        if not self.authed():
            return
        if urlparse(self.path).path != "/repos/o/r/actions/workflows/scrape.yml/dispatches":
            return self.reply(404, "{}")
        self.server.dispatches.append(self.body())
        run = {"id": len(self.server.runs) + 1, "status": "queued", "conclusion": None,
               "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "html_url": "https://x"}
        self.server.runs.append(run)
        threading.Thread(target=self.server.merge, args=(run,), daemon=True).start()
        self.reply(204)


def find_chrome():
    for c in (os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("chromium")):
        if c and Path(c).exists():
            return c
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        return p.chromium.executable_path


@pytest.fixture
def world(tmp_path):
    site = T.Server(("127.0.0.1", 0), T.Handler)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{site.server_address[1]}"
    conf = {"defaults": {"wait_ms": 200, "polite_ms": [0, 10], "timeout_ms": 8000, "detail_max": 3},
            "sources": [
                {"id": "pg", "name": "Pages agency", "kind": "agency", "mode": "pages",
                 "url_template": base + "/pages?page={page}", "include": ["/job/"]},
                {"id": "cap", "name": "Capture agency", "kind": "agency", "mode": "capture",
                 "url_template": base + "/capture?pg={page}",
                 "capture": {"url": "/api/jobs", "request_contains": "Zwolle", "items": "jobs", "title": "jobTitle",
                             "link": base + "/job/{slug:jobTitle}-{slug:cityName}/{lower:jobId}", "text": ["cityName"]}},
                {"id": "badges", "name": "Company with badges", "kind": "company", "mode": "single",
                 "url": base + "/badges", "include": ["/job/"]},
                # a careers page whose own list says "Niets gevonden": no openings, not a warning
                {"id": "none", "name": "Company without openings", "kind": "company", "mode": "single",
                 "url": base + "/noopenings", "include": ["/vacature/"], "empty_text": "Niets gevonden"},
                # asks this computer for a robot check: the app leaves it to the GitHub run
                {"id": "skip", "name": "Agency with a robot check", "kind": "agency", "mode": "single",
                 "url": base + "/blocked", "include": ["/job/"], "app": {"skip": "asks this computer for a robot check"}}]}
    sp = tmp_path / "sources.json"
    sp.write_text(json.dumps(conf))
    data = tmp_path / "data"
    # the radar already knows the agencies (a few of their jobs), so the rest counts as new
    (data / "inbox").mkdir(parents=True)
    seed = {"v": 2, "collected_at": "2026-11-27T08:00:00+00:00", "sources": {
        "pg": {"status": "ok", "complete": False, "items": [{"url": base + "/job/p1-0", "title": "Job p1-0", "text": "x"}]},
        "cap": {"status": "ok", "complete": False, "items": [{"url": base + "/job/x", "title": "x", "text": "x"}]},
        "badges": {"status": "ok", "complete": False, "items": [{"url": base + "/job/b-0", "title": "b", "text": "x"}]}}}
    (data / "inbox" / "seed.json").write_text(json.dumps(seed))
    r = subprocess.run([sys.executable, str(ROOT / "scraper" / "radar.py"), "--sources", str(sp), "--data", str(data),
                        "--only", "inbox"], capture_output=True, text=True, timeout=120)
    # (exit code 1: every source in the seed is only partial - worth a red run on GitHub, fine here)
    assert (data / "jobs.json").exists(), r.stdout[-2000:] + r.stderr[-2000:]
    gh = FakeGitHub(data, sp)
    threading.Thread(target=gh.serve_forever, daemon=True).start()
    home = tmp_path / "home"
    (home / ".job-radar").mkdir(parents=True)
    chrome = find_chrome()
    (home / ".job-radar" / "config.json").write_text(json.dumps(
        {"repo": "o/r", "apiBase": f"http://127.0.0.1:{gh.server_address[1]}", "autoOn": False,
         "browserPath": chrome, "helperPage": base + "/badges"}))
    desk = Desk(home, chrome)
    yield {"site": base, "gh": gh, "home": home, "desk": desk, "data": data}
    desk.stop_all()
    gh.shutdown()
    site.shutdown()


def open_app(world):
    pw_mod = pytest.importorskip("playwright.sync_api")
    pw = pw_mod.sync_playwright().start()
    b = pw.chromium.launch(headless=True)
    page = b.new_page()
    page.expose_function("__py", world["desk"].call)
    page.add_init_script(MOCK_JS)
    page.on("pageerror", lambda e: print("PAGE ERROR", e))
    subprocess.run([sys.executable, str(ROOT / "desktop" / "build.py")], check=True, capture_output=True)
    page.goto((ROOT / "desktop" / "app.html").as_uri(), wait_until="domcontentloaded")
    return pw, b, page


def search_and_wait(page, until=r"^(Done|Sent|Something|Couldn|The )", timeout=240000):
    page.click("#go")
    page.wait_for_function("re => !document.querySelector('#go').disabled && new RegExp(re).test(document.querySelector('#status').textContent)",
                           arg=until, timeout=timeout)
    return page.text_content("#status")


def test_desktop_app_end_to_end(world):
    pw, b, page = open_app(world)
    try:
        gh, home = world["gh"], world["home"]
        # outside permission: the gate asks first, and nothing runs before the click
        page.wait_for_selector("#gate-btn:not([hidden])")
        assert page.text_content("#gate-btn") == "Allow"
        assert page.is_disabled("#go")
        page.click("#gate-btn")
        page.wait_for_function("document.querySelector('#status').textContent.includes('GitHub token')")
        assert page.evaluate("window.__icon.startsWith('data:image/png')")

        # the token goes in through Settings and stays in the config file only
        page.fill("#f-token", "not a token")
        page.click("#form button[type=submit]")
        assert "doesn't look like" in page.text_content("#saved")
        page.fill("#f-token", TOKEN)
        page.click("#form button[type=submit]")
        page.wait_for_function("document.querySelector('#saved').textContent === 'Saved.'")
        cfg = json.loads((home / ".job-radar" / "config.json").read_text())
        assert cfg["token"] == TOKEN and cfg["apiBase"].startswith("http://127.0.0.1")
        assert page.input_value("#f-token") == ""

        status = search_and_wait(page)
        log = page.text_content("#log")
        assert status.startswith("Done: 4 of 4 sites read"), status + "\n" + log   # the skipped one isn't counted
        assert "connected via pipe" in log
        assert "GitHub calls go through the browser" in log, log

        # what reached GitHub: one gzip v2 file, then a merge-only run
        assert len(gh.puts) == 1 and gh.puts[0]["name"].startswith("device-") and gh.puts[0]["branch"] == "main"
        sent = json.loads(gzip.decompress(gh.puts[0]["raw"]))
        assert sent["v"] == 2 and set(sent["sources"]) == {"pg", "cap", "badges", "none"}
        assert sent["sources"]["none"]["status"] == "none" and sent["sources"]["none"]["complete"] is True
        # the site list: "no openings" and "left to GitHub" are notes in the quiet colour, nothing in the warning one
        notes = page.evaluate("""[...document.querySelectorAll('#legend li')].map(li => [li.dataset.id,
            li.querySelector('.dot').className, (li.querySelector('.why') || {}).className || '', (li.querySelector('.why') || {}).textContent || ''])""")
        by = {n[0]: n for n in notes}
        assert by["none"][1] == "dot s-none" and by["none"][2] == "why calm" and by["none"][3] == "no openings right now"
        assert by["skip"][1] == "dot s-later" and by["skip"][2] == "why calm" and "robot check" in by["skip"][3]
        assert not [n for n in notes if n[2] == "why"], notes
        assert len(sent["sources"]["pg"]["items"]) == 12 and sent["sources"]["pg"]["complete"] is True
        assert len(sent["sources"]["cap"]["items"]) == 6
        assert sum(1 for s in sent["sources"].values() for i in s["items"] if i.get("detail")) == 3
        # Claude read the three ads that came with their text; its readings go along in the same file
        with_text = {i["url"] for s in sent["sources"].values() for i in s["items"] if i.get("detail")}
        assert set(sent["agent"]) == with_text and page.evaluate("window.__reads") == 3
        assert sent["agent"][next(iter(with_text))]["level"] == "junior" and "extra" not in sent["agent"][next(iter(with_text))]
        assert gh.dispatches == [{"ref": "main", "inputs": {"only": "inbox"}}]
        assert gh.auth_seen == {f"Bearer {TOKEN}"}

        # the merge ran and the app shows its result
        latest = json.loads((world["data"] / "latest.json").read_text())
        n = latest["counts"]["new"]
        assert n >= 10, latest["counts"]
        assert page.text_content("#big") == str(n)
        assert page.locator("#newlist li").count() == min(n, 40)
        assert not list((world["data"] / "inbox").iterdir()), "merged inbox files are cleared"
        merged = {j["url"]: j for j in json.loads((world["data"] / "jobs.json").read_text())["jobs"]}
        assert all(merged[u]["agent"]["dutch"] == "not needed" for u in with_text)
        assert json.loads((home / ".job-radar" / "config.json").read_text())["checkOk"] is True
        assert any(f"{n} new jobs" in x for x in page.evaluate("window.__notes"))
        page.wait_for_function("window.__tray && window.__tray[0] === 'Search now'")
        assert page.evaluate("window.__badge") == str(n)
        jr = home / ".job-radar"
        assert not list((jr / "outbox").iterdir()) and len(list((jr / "sent").iterdir())) == 1
        assert json.loads((jr / "config.json").read_text())["via"] == "pipe"
        assert "search started" in (jr / "last-run.log").read_text()

        # map & charts: the merge's overview.json comes along, is kept for the next start, and filters live
        page.wait_for_selector("#overview .ov-map svg")
        assert (jr / "overview.json").read_text() == (world["data"] / "overview.json").read_text()
        assert page.is_visible("#ov-refresh")
        open_now = sum(1 for r in json.loads((jr / "overview.json").read_text())["jobs"] if not r[7])
        assert open_now >= n
        def summary():
            return int(re.sub(r"\D", "", page.text_content("#overview .ov-sum b")))
        assert summary() == open_now
        page.click("#overview button:has-text('None')")
        assert summary() == 0
        page.click("#overview button:has-text('All fields')")
        assert summary() == open_now

        # GitHub fails the upload: the results stay on the computer and go with the next search
        gh.fail_puts = 1
        status = search_and_wait(page)
        assert "kept" in status and "next search" in status, status
        assert len(list((jr / "outbox").iterdir())) == 1
        status = search_and_wait(page)
        assert status.startswith("Done:"), status + "\n" + page.text_content("#log")
        assert len(gh.puts) == 3 and not list((jr / "outbox").iterdir())
        assert len(gh.dispatches) == 2

        # a GitHub the browser can't call: curl takes over and the search still gets through
        gh.cors = False
        status = search_and_wait(page)
        log = page.text_content("#log")
        assert status.startswith("Done:"), status + "\n" + log
        assert "GitHub calls go through curl" in log, log
        assert len(gh.puts) == 4 and len(gh.dispatches) == 3

        # Refresh, outside a search, gets the newest map & charts through curl
        (jr / "overview.json").unlink()
        page.click("#ov-refresh")
        page.wait_for_function("document.querySelector('#log').textContent.includes('map & charts refreshed')", timeout=60000)
        assert (jr / "overview.json").exists()

        # an automatic search that was due while the app was closed runs as soon as it opens again
        slot = datetime.now() - timedelta(minutes=1)
        cfg = json.loads((jr / "config.json").read_text())
        cfg.update(autoOn=True, autoTimes=[slot.strftime("%H:%M")], autoDone="2026-01-01 00:00", autoGraceMs=0)
        cfg["last"]["at"] = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        (jr / "config.json").write_text(json.dumps(cfg))
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("#gate-btn:not([hidden])")
        page.click("#gate-btn")
        # the saved map & charts show before anything else happens
        page.wait_for_selector("#overview .ov-map svg")
        page.wait_for_function("!document.querySelector('#go').disabled && /^(Done|Sent|Something|Couldn|The )/.test(document.querySelector('#status').textContent)",
                               timeout=240000)
        status, log = page.text_content("#status"), page.text_content("#log")
        assert status.startswith("Done:"), status + "\n" + log
        assert f"the automatic search planned for {slot.strftime('%Y-%m-%d %H:%M')}" in log, log
        assert len(gh.puts) == 5 and len(gh.dispatches) == 4
        assert any("(automatic search)" in x for x in page.evaluate("window.__notes"))
        assert json.loads((jr / "config.json").read_text())["autoDone"] == slot.strftime("%Y-%m-%d %H:%M")
    finally:
        b.close()
        pw.stop()
