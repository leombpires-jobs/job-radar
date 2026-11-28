# job-radar

Snapshot of job ads near Zwolle (step-up jobs + developer/IT starter jobs).
The **Job radar desktop app** reads every source on my own PC when I press **Search now**
(reminders at 08:15 and 19:15); a GitHub Actions run merges what it found, keeps track of
what is **new**, **still there** and **gone**, and publishes the phone page. A backup run
on GitHub reads the sites it can reach every morning, so a day without pressing still
gets the big agencies.

```
Search now in the desktop app (my PC, my own Chrome/Edge in the background)
  └─ desktop/collector.js ── all 23 sources ──> docs/data/inbox/ ──┐
05:17 backup run on GitHub (sites that don't block GitHub)          │
  └─ scraper/radar.py ──────────────────────────────────────────────┴─> docs/data/*.json ──> phone page
                                       └─> review by Claude at 08:45 / 19:45 ──> shortlist sheet + phone notification
```

## Desktop app

`desktop/app.html` is published as a Claude artifact and installed from the Claude desktop
app (**Install as app**). It needs "full access" once: it starts Chrome or Edge headless with
its own profile (`~/.job-radar/browser-*`), reads every source the way `radar.py` does
(same `sources.json`, same `extract.js`, robots.txt respected), saves the ad text of new jobs,
gzips the lot into one file and commits it to `docs/data/inbox/` with the GitHub token from
its settings (Contents + Actions: read and write). Then it starts a `scrape` run with
`only=inbox`, waits for it (1-3 min) and shows the new jobs.

- How it talks to the browser: an artifact page may not open sockets itself, so on Mac/Linux
  Chrome runs with `--remote-debugging-pipe` (the DevTools messages go over the process's
  stdin/stdout) and on Windows a small PowerShell relay (`desktop/relay.ps1`) passes them on.
  If neither works it falls back to `--dump-dom` for the plain page lists.
- Nothing gets lost: results go to `~/.job-radar/outbox/` first and only move to `sent/`
  after GitHub has them; whatever didn't get through goes with the next search.
- Merging: a link found by both the app and the GitHub run is one job. Only a source read
  completely can mark jobs as gone, so the backup run never undoes the app's finds.
- `app` in a source = settings for the app only (Science at Work: every page, not just page 1).
- Build after changing `collector.js`, `relay.ps1`, `sources.json` or `extract.js`:
  `python3 desktop/build.py`, then republish `desktop/app.html`.
- Tests: `node desktop/test_collector.mjs` (collector over the pipe, the relay protocol and a
  socket) and `tests/test_desktop_app.py` (the whole app against a fake GitHub).

## Phone page

`https://<github-user>.github.io/job-radar/` — tabs New / All / ★ / Gone, filters for
step-up vs developer, English-friendly, pay sort, and the saved ad text per job.
Stars and "hide" are kept on the phone only.

**Search now** needs a GitHub token once (⚙ on the page):
GitHub → Settings → Developer settings → Fine-grained tokens → only this repo →
*Actions: Read and write*. Without a token the button opens GitHub's own
"Run workflow" page instead.

## One-time setup

1. Public repo `job-radar` with these files on `main`.
2. Settings → Pages → Source: **GitHub Actions**.
3. Settings → Actions → General → Workflow permissions: **Read and write**.
4. Actions → `scrape` → **Run workflow** (first run = baseline: everything found is
   indexed, nothing is called "new"; from the second run on you get real new/gone).

## Sources

`scraper/sources.json`. Modes:

| mode | for |
|---|---|
| `single` | one page with all jobs |
| `pages` | `?page=N` style pagination (`url_template` with `{page}`) |
| `loadmore` | a "toon volgende 30" / "show more" button (`loadmore_text` regex) |
| `scroll` | infinite scroll |
| `capture` | jobs come from a JSON call without real links (Adecco) |
| `fetchhtml` | ajax endpoint returning HTML (WP Job Manager, Career Value) |
| `workday` | Workday career sites |

`include` = regex a job link must match. `optional: true` = may be empty or blocked
without counting as a problem (it still shows in the Sources table). `polite_ms`
slows one site down. `note` = why a source is set up that way.

Check one source without saving anything:

```
pip install -r scraper/requirements.txt && python -m playwright install chromium
python scraper/radar.py --only randstad --dry-run --no-details -v
```

## What "needs a look" means

| status | meaning | jobs marked gone? |
|---|---|---|
| ok | normal | yes |
| drop | under half the usual count | no |
| empty | no job links found (layout changed?) | no |
| blocked | captcha / "just a moment" page — not bypassed | no |
| fail | error loading the site | no |
| skipped | robots.txt disallows it | no |

A broken source never makes its jobs disappear; they stay "active" until the
source works again.

## House rules

- robots.txt is respected, one page at a time per site with pauses; the app at most twice a day by hand, plus one backup run.
- Captchas/verification pages are reported, never bypassed.
- Indeed and LinkedIn are not scraped (their terms forbid it); their own job-alert
  emails cover them.
- Pay / language / shift labels are guesses from the ad text and only sort and label
  jobs; nothing is filtered out because of them.

## Files

```
scraper/radar.py      runner: browser, modes, robots, diff, details, outputs
scraper/extract.js    link + card text extraction (same code works in a browser console)
scraper/hints.py      pay / language / shifts / track guesses
scraper/sources.json  the sites
desktop/app-src.html  the desktop app's page; build.py puts collector.js & co. inside -> app.html
desktop/collector.js  the same reading in the app (DevTools protocol), plus plan B (--dump-dom)
desktop/relay.ps1     Windows: passes DevTools messages between the app and Chrome
docs/                 phone page (index.html, app.js, style.css), reminders.ics
docs/data/            jobs.json, latest.json, health.json, runs.json, days/, details/, inbox/
tests/                fake job site + tests (pytest), incl. the desktop app end to end
```
