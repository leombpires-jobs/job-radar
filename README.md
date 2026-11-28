# job-radar

Daily snapshot of job ads near Zwolle (step-up jobs + developer/IT starter jobs).
GitHub Actions opens every source in a headless browser once a day, keeps track of
what is **new**, **still there** and **gone**, saves the ad text of new jobs, and
publishes a phone page with a **Search now** button.

```
05:17 every day (or "Search now")
  └─ scraper/radar.py ── 23 sources ──> docs/data/*.json ──> GitHub Pages (phone page)
                                                  └─> daily review by Claude ──> shortlist sheet + phone notification
```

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

## Olympia: "Send to radar" bookmark

Olympia blocks the GitHub servers, so it's filled from your own browser instead:
open `docs/bookmark.html` on the phone page (link at the bottom), install the bookmark,
then open Olympia and tap it. It reads Olympia's list in your browser, hands it to the
phone page, and after you tap **Save** the page commits it to `docs/data/inbox/` and starts
a quick merge run (`only=inbox`, ~1-2 min, no Claude involved). Two calendar reminders a
day: `docs/reminders.ics`.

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

- robots.txt is respected, one page at a time with pauses, one run a day (+ manual runs).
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
docs/                 phone page (index.html, app.js, style.css)
docs/data/            jobs.json, latest.json, health.json, runs.json, days/, details/
tests/                fake job site + tests (pytest)
```
