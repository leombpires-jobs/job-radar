// Runs collector.js against the fake job site with a real Chrome, like the desktop app does:
// the full set over Chrome's pipe (Mac/Linux in the app), a short set over the relay (Windows in
// the app; relay_stand_in.mjs speaks relay.ps1's protocol) and over a plain socket.
//   CHROME_PATH=/usr/bin/google-chrome node desktop/test_collector.mjs
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { collect, launchBrowser, gzipBase64, normalizeUrl, robotsAllows, parseRobots, crawlDelay, Tab, NO_OPENINGS } from './collector.js';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const CHROME = process.env.CHROME_PATH || '/usr/bin/google-chrome';

// the same extract.js the cloud scraper uses, without its leading comment lines
const extractJs = readFileSync(join(root, 'scraper/extract.js'), 'utf8').split('\n')
  .filter((l, i, a) => !a.slice(0, i + 1).every((x) => !x.trim() || x.trim().startsWith('//'))).join('\n');

const site = spawn('python3', [join(here, 'fake_site.py')], { cwd: root });
const port = await new Promise((resolve, reject) => {
  site.stdout.on('data', (d) => { const m = String(d).match(/READY (\d+)/); if (m) resolve(+m[1]); });
  site.on('exit', (c) => reject(new Error('fake site exited ' + c)));
});
const base = `http://127.0.0.1:${port}`;

// the process handle the collector expects - the app builds the same from its desktop API
const nodeSpawn = (cmd, args) => {
  const p = spawn(cmd, args, { stdio: ['pipe', 'pipe', 'pipe'] });
  p.stdout.setEncoding('utf8');
  p.stderr.setEncoding('utf8');
  const exits = [];
  let done = false;
  const exited = (code, why) => { if (!done) { done = true; for (const cb of exits) cb(code, why); } };
  p.on('exit', (code) => exited(code));
  p.on('error', (e) => exited(-1, e.message));
  p.stdin.on('error', () => {});
  return {
    onStdout: (cb) => p.stdout.on('data', cb),
    onStderr: (cb) => p.stderr.on('data', cb),
    onExit: (cb) => exits.push(cb),
    write: (text) => new Promise((r) => p.stdin.write(text, () => r())),
    end: () => p.stdin.end(),
    kill: () => p.kill('SIGKILL'),
  };
};
const startBrowser = (via, profile) => launchBrowser(nodeSpawn, CHROME, profile, {
  headless: true, via,
  relay: (wsUrl) => [process.execPath, [join(here, 'relay_stand_in.mjs'), wsUrl]],
  portFile: join(profile, 'DevToolsActivePort'), readFile: (f) => readFile(f, 'utf8'),
});
const profile = mkdtempSync(join(tmpdir(), 'jr-profile-'));
const browser = await startBrowser('pipe', profile);
assert.equal(browser.via, 'pipe');
assert.ok(!/HeadlessChrome/.test(browser.userAgent), 'user agent should look like normal Chrome');

const sources = [
  { id: 'pages', mode: 'pages', url_template: base + '/pages?page={page}', include: ['/job/'] },
  { id: 'loadmore', mode: 'loadmore', url: base + '/loadmore', include: ['/job/'], loadmore_text: '^toon volgende' },
  { id: 'scroll', mode: 'scroll', url: base + '/scroll', include: ['/job/'], max_scrolls: 10 },
  // loads more only on a visible page: read side by side with the others, every tab has to count as on screen
  { id: 'lazy', mode: 'scroll', url: base + '/lazy', include: ['/job/lz-'], max_scrolls: 10 },
  { id: 'pleasewait', mode: 'single', url: base + '/pleasewait', include: ['/job/pw-'] },
  { id: 'capture', mode: 'capture', url_template: base + '/capture?pg={page}', capture: {
      url: '/api/jobs', request_contains: 'Zwolle', items: 'jobs', title: 'jobTitle',
      link: base + '/job/{slug:jobTitle}-{slug:cityName}/{lower:jobId}',
      pay: { min: 'minsalary', max: 'maxsalary', unit: 'salaryTimeScale' }, text: ['cityName'] } },
  { id: 'fetchhtml', mode: 'fetchhtml', url: base + '/ajaxlist', include: ['/job/ax-'], json_field: 'html',
    fetch_templates: ['/ajax?page={page}&kw=junior', '/ajax?page={page}&kw=trainee'] },
  { id: 'cookie', mode: 'single', url: base + '/cookie', include: ['/job/'] },
  { id: 'badges', mode: 'single', url: base + '/badges', include: ['/job/'] },
  { id: 'flaky', mode: 'single', url: base + '/flaky', include: ['/job/'], wait_first_ms: 3000 },
  { id: 'blocked', mode: 'single', url: base + '/blocked', include: ['/job/'] },
  { id: 'private', mode: 'single', url: base + '/private', include: ['/job/'] },
  { id: 'appconf', mode: 'pages', url_template: base + '/pages?page={page}', include: ['/job/'], max_pages: 1, app: { max_pages: 10 } },
  { id: 'off', disabled: true, mode: 'single', url: base + '/pages', include: ['/job/'] },
  // the site's own "nothing found" text: no openings right now, not a broken page
  { id: 'noopen', mode: 'single', url: base + '/noopenings', include: ['/vacature/'], empty_text: 'Niets gevonden' },
  { id: 'noopenajax', mode: 'fetchhtml', url: base + '/ajaxlist', include: ['/job/'], json_field: 'html',
    fetch_template: '/ajaxnone?page={page}', empty_text: 'no listings matching your search' },
  // no links and no such text is still a warning
  { id: 'emptypage', mode: 'single', url: base + '/pages?page=9', include: ['/job/'], empty_text: 'Niets gevonden' },
  // left out of the app (e.g. a robot check on this computer): only the GitHub run reads it
  { id: 'skipme', mode: 'single', url: base + '/blocked', include: ['/job/'], app: { skip: 'robot check here' } },
];

const seen = {};
const t0 = Date.now();
const known = new Set([normalizeUrl(base + '/job/p1-0')]);
const payload = await collect({
  browser, sources, extractJs, knownUrls: known,
  cfg: { wait_ms: 200, polite_ms: [0, 10], timeout_ms: 8000, detail_max: 5 },
  onProgress: (id, p) => { seen[id] = p; },
});
await browser.close();
rmSync(profile, { recursive: true, force: true });

const s = payload.sources;
const count = (id) => s[id].items.length;
console.log(Object.entries(s).map(([k, v]) => `${k}: ${v.status} ${v.items.length}`).join(' | '), `(${Math.round((Date.now() - t0) / 1000)}s)`);
assert.equal(payload.v, 2);
assert.equal(count('pages'), 12); assert.equal(s.pages.status, 'ok'); assert.equal(s.pages.complete, true);
assert.equal(count('loadmore'), 15);
assert.equal(count('scroll'), 18);
assert.equal(count('capture'), 6);
assert.ok(s.capture.items.every((i) => !/noise/i.test(i.url)), 'capture took the unfiltered call');
assert.ok(s.capture.items[0].text.includes('€ 2800 - € 3400 per maand'));
assert.equal(count('fetchhtml'), 12);
assert.equal(count('cookie'), 2);
assert.deepEqual(s.badges.items.map((i) => i.title).sort(), ['Monteur 0', 'Monteur 1', 'Monteur 2']);
assert.equal(s.flaky.status, 'ok'); assert.equal(count('flaky'), 2);
assert.equal(s.blocked.status, 'blocked'); assert.equal(s.blocked.complete, false);
assert.equal(s.lazy.items.length, 24, 'a page that loads more on scroll, read in a tab beside others');
assert.equal(s.pleasewait.status, 'ok', 'a check page that clears by itself is waited for');
assert.equal(s.pleasewait.items.length, 2);
assert.equal(s.private.status, 'skipped');
assert.equal(count('appconf'), 12, 'the app settings should override max_pages');
assert.ok(!('off' in s), 'disabled sources are skipped');
assert.equal(seen.pages.state, 'ok');
assert.equal(s.noopen.status, 'none', 'the site says it has no openings');
assert.equal(s.noopen.complete, true); assert.equal(s.noopen.message, NO_OPENINGS);
assert.equal(s.noopenajax.status, 'none', 'same for an ajax list that answers "no listings"');
assert.equal(s.emptypage.status, 'empty', 'no links and no "nothing found" text stays a warning');
assert.ok(!('skipme' in s), 'a source the app skips stays out of the payload, so GitHub\'s result stands');
assert.equal(seen.skipme.state, 'later'); assert.equal(seen.skipme.message, 'robot check here');
// ad text only for jobs the radar didn't know, at most detail_max
const withDetail = [...new Map(Object.values(s).flatMap((x) => x.items).filter((i) => i.detail).map((i) => [i.url, i])).values()];
assert.equal(withDetail.length, 5);
// taken in turns from the sources, not five from the first one
assert.ok(new Set(withDetail.map((i) => i.url.split('/job/')[1].split('-')[0])).size >= 3);
assert.ok(withDetail.every((i) => i.url !== normalizeUrl(base + '/job/p1-0')));
assert.ok(withDetail[0].detail.includes('Nederlandse taal'));
// robots helpers match radar.py
const rules = parseRobots('User-agent: *\nDisallow: /vacatures?\nAllow: /vacatures?page=\nDisallow: /vacatures?page=*&\n');
assert.ok(robotsAllows(rules, 'https://x.nl/vacatures?page=2'));
assert.ok(!robotsAllows(rules, 'https://x.nl/vacatures?page=2&sort=x'));
assert.ok(!robotsAllows(rules, 'https://x.nl/vacatures?loc=a'));
assert.ok(robotsAllows(rules, 'https://x.nl/zoeken?page=2'));
// Crawl-delay: the * group's (not a search engine's), capped at 30 s, like radar.py
assert.equal(crawlDelay('User-agent: *\nCrawl-delay: 5\n\nUser-agent: Bingbot\nCrawl-delay: 60\n'), 5);
assert.equal(crawlDelay('User-agent: *\nDisallow: /x\n'), 0);
assert.equal(crawlDelay('User-agent: *\nCrawl-delay: 120\n'), 30);
// the upload is gzip+base64 of the json
const b64 = await gzipBase64(JSON.stringify(payload));
assert.ok(b64.length > 100 && b64.length < JSON.stringify(payload).length);
{
  const b2 = await startBrowser('pipe', mkdtempSync(join(tmpdir(), 'jr-vis-')));
  const tabs = await Promise.all([0, 1, 2].map(() => Tab.open(b2.cdp)));
  const vis = await Promise.all(tabs.map((t) => t.expr('document.visibilityState')));
  await b2.close();
  assert.deepEqual(vis, ['visible', 'visible', 'visible'], 'tabs opened side by side all count as on screen');
}
{
  // no_details: no ad-text visits to that site (its ad pages are blocked, or robots.txt asks for long pauses)
  const b3 = await startBrowser('pipe', mkdtempSync(join(tmpdir(), 'jr-nod-')));
  const nod = sources.filter((x) => ['badges', 'cookie'].includes(x.id)).map((x) => (x.id === 'badges' ? { ...x, no_details: true } : x));
  const o = (await collect({ browser: b3, sources: nod, extractJs, cfg: { wait_ms: 200, polite_ms: [0, 10], timeout_ms: 8000, detail_max: 5 } })).sources;
  await b3.close();
  assert.ok(o.badges.items.length === 3 && o.badges.items.every((i) => !i.detail), 'no ad texts from a no_details source');
  assert.ok(o.cookie.items.length === 2 && o.cookie.items.every((i) => i.detail), 'the other source still gets its ad texts');
}
console.log('collector OK (pipe)');

// --- the other two ways to reach the browser, with the parts that lean on the connection most:
// network events (capture), big answers (pages), accents both ways (the capture text has a euro sign)
for (const via of ['relay', 'websocket']) {
  const prof = mkdtempSync(join(tmpdir(), `jr-${via}-`));
  const b = await startBrowser(via, prof);
  const few = sources.filter((x) => ['pages', 'capture', 'badges', 'blocked'].includes(x.id));
  const out = await collect({ browser: b, sources: few, extractJs, cfg: { wait_ms: 200, polite_ms: [0, 10], timeout_ms: 8000, detail_max: 2 } });
  await b.close();
  rmSync(prof, { recursive: true, force: true });
  const o = out.sources;
  console.log(`${via}:`, Object.entries(o).map(([k, v]) => `${k}: ${v.status} ${v.items.length}`).join(' | '));
  assert.equal(o.pages.items.length, 12);
  assert.equal(o.capture.items.length, 6);
  assert.ok(o.capture.items[0].text.includes('€ 2800 - € 3400 per maand'), 'accents survive the ' + via);
  assert.equal(o.badges.items.length, 3);
  assert.equal(o.blocked.status, 'blocked');
  assert.equal(Object.values(o).flatMap((x) => x.items).filter((i) => i.detail).length, 2);
}
// a browser that won't start gives a clear error, not a hang
await assert.rejects(launchBrowser(nodeSpawn, '/nonexistent/chrome', tmpdir(), { via: 'websocket', timeoutMs: 5000 }), /closed right away|did not start/);
await assert.rejects(launchBrowser(nodeSpawn, '/nonexistent/chrome', tmpdir(), { via: 'pipe', timeoutMs: 5000 }), /no answer from the browser/);
console.log('transports OK');
site.kill();

// --- plan B: --dump-dom per page, no DevTools connection ---
{
  const { collectSimple } = await import('./collector.js');
  const site2 = spawn('python3', [join(here, 'fake_site.py')], { cwd: root });
  const port2 = await new Promise((resolve) => site2.stdout.on('data', (d) => { const m = String(d).match(/READY (\d+)/); if (m) resolve(+m[1]); }));
  const b2 = `http://127.0.0.1:${port2}`;
  const prof2 = mkdtempSync(join(tmpdir(), 'jr-dump-'));
  const dump = (url) => new Promise((resolve, reject) => {
    const p = spawn(process.env.CHROME_PATH || '/usr/bin/google-chrome',
      ['--headless=new', '--disable-gpu', '--dump-dom', '--virtual-time-budget=3000', `--user-data-dir=${prof2}`, url]);
    let out = '';
    p.stdout.on('data', (d) => { out += d; });
    p.on('exit', () => resolve(out));
    p.on('error', reject);
  });
  const seenB = {};
  const simple = await collectSimple({
    dump, cfg: { polite_ms: [0, 10] },
    sources: [
      { id: 'pages', mode: 'pages', url_template: b2 + '/pages?page={page}', include: ['/job/'] },
      { id: 'single', mode: 'single', url: b2 + '/badges', include: ['/job/'] },
      { id: 'loadmore', mode: 'loadmore', url: b2 + '/loadmore', include: ['/job/'], loadmore_text: 'x' },
      { id: 'blocked', mode: 'single', url: b2 + '/blocked', include: ['/job/'] },
      { id: 'private', mode: 'single', url: b2 + '/private', include: ['/job/'] },
      { id: 'noopen', mode: 'single', url: b2 + '/noopenings', include: ['/vacature/'], empty_text: 'Niets gevonden' },
      { id: 'emptypage', mode: 'single', url: b2 + '/pages?page=9', include: ['/job/'], empty_text: 'Niets gevonden' },
      { id: 'skipme', mode: 'single', url: b2 + '/blocked', include: ['/job/'], app: { skip: 'robot check here' } },
    ],
    onProgress: (id, p) => { seenB[id] = p; },
  });
  site2.kill();
  rmSync(prof2, { recursive: true, force: true });
  const ss = simple.sources;
  console.log('plan B:', Object.entries(ss).map(([k, v]) => `${k}: ${v.status} ${v.items.length}`).join(' | '));
  assert.equal(ss.pages.items.length, 12);
  assert.equal(ss.single.items.length, 3);
  assert.ok(!('loadmore' in ss), 'a source plan B cannot read stays out of the payload');
  assert.equal(ss.blocked.status, 'blocked');
  assert.equal(ss.private.status, 'skipped');
  assert.equal(ss.noopen.status, 'none'); assert.equal(ss.noopen.complete, true);
  assert.equal(ss.emptypage.status, 'empty');
  assert.ok(!('skipme' in ss)); assert.equal(seenB.skipme.state, 'later');
  console.log('plan B OK');
}
