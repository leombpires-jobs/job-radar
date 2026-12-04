# job-radar

Job ads near Zwolle (step-up jobs) and across the Netherlands (software, testing, data,
bioinformatics, games and IT support jobs at every level, and IT traineeships).
The **Job radar desktop app** reads every source on my own PC, by itself at 11:00 and 23:00
and whenever I press **Search now**; a GitHub Actions run merges what it found, keeps track of
what is **new**, **still there** and **gone**, and publishes the phone page with a **Map & charts**
tab. A backup run on GitHub reads the sites it can reach every morning, so a day with the PC off
still gets the big agencies.

```
Desktop app at 11:00 / 23:00 or Search now (my PC, my own Chrome/Edge in the background)
  └─ desktop/collector.js ── every source ─────> docs/data/inbox/ ──┐
05:17 backup run on GitHub (sites that don't block GitHub)          │
  └─ scraper/radar.py ──────────────────────────────────────────────┴─> docs/data/*.json ──> phone page
                                       └─> review by Claude at 13:45 ──> shortlist sheet + phone notification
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
- `app` in a source = settings for the app only, e.g. more pages. `"app": {"skip": "why"}` leaves a site out of
  the app (shown as "left to GitHub"): Science at Work asks his computer for a robot check, so only the GitHub
  run reads it (page 1). Nothing tries to get past such a check.
- Claude reads every new ad (the artifact's `sample` capability, quick model): level, hours, shifts, pay, Dutch/English,
  diploma, experience, skills, contract, remote, place, car, heavy work and a one-line summary. The readings travel in
  the same inbox file (`agent`, by link); `radar.py` cleans them (`labels.clean_agent`), keeps them as `agent` on the job,
  and they overrule the guessed level, place, remote and pay on the map. Up to 150 a search; the rest waits in
  `to-check.json`. The first reading asks for consent, so automatic searches skip it until Search now was pressed once.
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
without counting as a problem (it still shows in the Sources table). `empty_text` = a regex for the
site's own "no vacancies" text (Nedfinity: "Niets gevonden"): no links + that text = **none**,
no openings right now. `polite_ms` slows one site down (a `Crawl-delay` in its robots.txt does the same by
itself). `note` = why a source is set up that way. `keep_text` / `drop_text` = regexes on a card's text for
worldwide boards: keep "Anywhere", "Remote", "Europe" or "Netherlands", drop "United States" or "Remote US".

How a card's title is picked (`extract.js`, then `fix_title` in `radar.py`): the card's heading or title box
(`job-title`, `card-title`...) that the job's own link repeats, else any heading, else the first link to the job
with real text, so a studio name above the title or a "View & apply" button isn't taken for it. A job shown twice
on a page (a "new this week" teaser and its card in the list) keeps the card. Cards written as a sentence
("Nacho Media Games / is hiring a / 2D Character Animator") take the role.

Check one source without saving anything:

```
pip install -r scraper/requirements.txt && python -m playwright install chromium
python scraper/radar.py --only randstad --dry-run --no-details -v
```

## What "needs a look" means

| status | meaning | jobs marked gone? |
|---|---|---|
| ok | normal | yes |
| none | no links, and the site's own text says it has no openings (`empty_text`) | yes |
| drop | under half the usual count | no |
| empty | no job links found (layout changed?) | no |
| blocked | captcha / "just a moment" page — not bypassed | no |
| fail | error loading the site | no |
| skipped | robots.txt disallows it | no |

A broken source never makes its jobs disappear; they stay "active" until the
source works again.

## Map & charts

Every run writes `docs/data/overview.json`: one row per job (open, or gone in the last 60 days) with
a **field** (software, test automation, testing & QA, data & BI, bioinformatics, lab & scientific
software, IT support & application management, game development, game QA & localisation, other IT,
IT traineeship, and the step-up fields), a **level** (internship, traineeship, junior, open to all levels,
medior, senior, not stated), a **place** and **remote/hybrid**, plus how many jobs appeared and disappeared each day.
`docs/overview.js` draws it: a map of the Netherlands with rings at 25/50/100 km around Zwolle,
counts per field and level, pay ranges, the daily appear/disappear chart and the job list, with
field and level checkboxes that apply live. The phone page shows it in its **Map & charts** tab,
the desktop app below its results (from its own copy, refreshed after every search).

- Labels are guesses from the title (then the card and ad text), in `scraper/labels.py`; they only
  sort and colour, nothing is dropped because of them. `tests/test_labels.py` pins the rules.
- `scope` in a source (`it`, `games`, `bio`) says what every job on that list is about, so an IT
  board's "Solution Architect" is IT, not building work.
- A source's first read is a baseline: its jobs count as already there, not as appearing that day.
- An experience range from beginner far up ("0 - 5 jaar", "0 - 25 jaar") is **open to all levels**, not junior:
  on the radar's own ads "0 - 2" pays about €3,100 a month but "0 - 5" about €4,500, near the medior ads.
- Pay ranges count each ad once: an ad listed in several cities (Magnet.me gives each city its own vacancy
  number) is marked `repeat` after its first city, when the cards are the same apart from the town and the
  card says enough to be sure (`labels.same_ad_key`). Those jobs stay in the list; only the pay figures skip them.
- The checkboxes are saved as what he switched off, so a field or level added later shows up by itself.

## House rules

- robots.txt is respected, one page at a time per site with pauses; the app twice a day (plus Search now by hand), plus one backup run.
- Captchas/verification pages are reported, never bypassed.
- Indeed and LinkedIn are not scraped (their terms forbid it); their own job-alert
  emails cover them.
- Pay / language / shift labels are guesses from the ad text and only sort and label
  jobs; nothing is filtered out because of them.
- Pay is the card's salary badge, or else the ad's own salary field or first amount worded as salary.
  Never the highest number on the page: pages also show bonuses, growth paths and, under the ad, other
  jobs with their salaries (cut off at headings such as "Gerelateerde vacatures" / "Similar jobs").
  What Claude read in the ad (the app) overrules it. Every run reads all jobs' hints again, so a better
  reading reaches old jobs too.

## Files

```
scraper/radar.py      runner: browser, modes, robots, diff, details, outputs
scraper/extract.js    link + card text extraction (same code works in a browser console)
scraper/hints.py      pay / language / shifts / track guesses
scraper/labels.py     field / level / place / remote labels for the map & charts
scraper/nl_places.json  Dutch places with coordinates (GeoNames, CC BY 4.0)
scraper/sources.json  the sites
desktop/app-src.html  the desktop app's page; build.py puts collector.js & co. inside -> app.html
desktop/collector.js  the same reading in the app (DevTools protocol), plus plan B (--dump-dom)
desktop/relay.ps1     Windows: passes DevTools messages between the app and Chrome
docs/                 phone page (index.html, app.js, style.css); overview.js = map & charts (also inside the app)
docs/data/            jobs.json, latest.json, health.json, runs.json, days/, details/, inbox/
tests/                fake job site + tests (pytest), incl. the desktop app end to end
```
