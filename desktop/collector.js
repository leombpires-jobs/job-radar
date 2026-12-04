// Job radar collector: drives a real Chrome/Edge on this computer through the DevTools protocol and
// reads every source in scraper/sources.json the same way scraper/radar.py does on GitHub.
// Runs inside the desktop app (app.html) and in test_collector.mjs - so only web APIs in here
// (WebSocket, fetch, URL...), nothing Node-only. Starting processes is the caller's job: it hands
// in a spawn(cmd, args) that returns {onStdout, onStderr, onExit, write, end, kill}.
// The app's page may not open sockets itself, so the DevTools messages can also travel over a
// process's stdin/stdout (ProcTransport): Chrome's own pipe on Mac/Linux, a small relay on Windows.

export const DEFAULTS = {
  wait_ms: 1200,
  timeout_ms: 30000,
  max_pages: 40,
  max_scrolls: 60,
  polite_ms: [800, 1600],
  detail_max: 60,
  concurrency: 3,      // different sites at the same time; one site is always one page at a time
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clean = (s, n = 200) => String(s || '').replace(/\s+/g, ' ').trim().slice(0, n);
const cleanText = (s, n = 600) => String(s || '').replace(/[ \t ]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim().slice(0, n);

const TRACKING = /^(utm_|gclid$|fbclid$|mc_|_hs|trk|cmp$|campaign$|referrer$|ref$|source$|src$|from$|sort$)/i;
const BLOCKED_TITLE = /just a moment|attention required|access denied|verify you are human|additional verification|are you a robot|captcha|request blocked|^forbidden|security check|even geduld/i;

// "none" = read fine, and the site's own text (the source's empty_text) says there are no openings right now.
// Unlike "empty" it isn't a warning, and the radar may mark that source's old jobs gone.
export const NO_OPENINGS = 'no openings right now';
const COMPLETE = new Set(['ok', 'none']);
export function emptyTextSays(pattern, text) {
  try { return new RegExp(pattern, 'i').test(String(text || '')); } catch (e) { return false; }
}
// visible text of a dumped page, for the empty_text check in plan B
const htmlText = (html) => String(html || '').replace(/<(script|style|noscript|template)\b[\s\S]*?<\/\1>/gi, ' ')
  .replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ');
const COOKIE_SELECTORS = ['#onetrust-reject-all-handler', '#CybotCookiebotDialogBodyButtonDecline',
  '#CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll', '#didomi-notice-disagree-button',
  'button[data-testid=uc-deny-all-button]', '.cc-deny', 'button.cookie-decline'];
const COOKIE_TEXT = '^(alles weigeren|alle cookies weigeren|weigeren|weiger( alle)?( cookies)?|cookies weigeren|' +
  'reject all|reject all cookies|reject|decline( all)?|deny( all)?|refuse( all)?|' +
  'alleen (noodzakelijke|functionele|essenti[eë]le|strikt noodzakelijke)( cookies)?|' +
  '(alleen )?noodzakelijke cookies( accepteren)?|' +
  '(use |allow )?(only )?(necessary|essential|required) (cookies )?(only)?|' +
  'doorgaan zonder (te )?accepteren|continue without accepting|niet akkoord|nee,? bedankt)$';

// --- the scripts that run inside the job sites (same as radar.py) ---
const COUNT_JS = `([inc, exc]) => {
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
}`;
const CLICK_TEXT_JS = `(re) => {
  const rx = new RegExp(re, 'i');
  for (const el of document.querySelectorAll('button, a, [role=button], input[type=button], input[type=submit]')) {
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
}`;
const COOKIE_JS = `([sels, re]) => {
  const visible = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  for (const s of sels) { const el = document.querySelector(s); if (el && visible(el)) { el.click(); return s; } }
  const rx = new RegExp(re, 'i');
  for (const el of document.querySelectorAll('button, a, [role=button]')) {
    const t = (el.innerText || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ');
    if (t && t.length < 60 && rx.test(t) && visible(el)) { el.click(); return t; }
  }
  return null;
}`;
const DETAIL_JS = `() => {
  const cands = [...document.querySelectorAll('main, article, [role=main], #main, #content, .content')];
  let best = document.body, len = 0;
  for (const c of cands) { const n = (c.innerText || '').length; if (n > len) { best = c; len = n; } }
  if (len < 400) best = document.body;
  return (best.innerText || '').trim();
}`;
const INJECT_JS = `async ([url, field]) => {
  const r = await fetch(url, {credentials: 'same-origin'});
  if (!r.ok) return -r.status;
  let html = await r.text();
  if (field) {
    try { html = field.split('.').reduce((o, k) => (o ? o[k] : ''), JSON.parse(html)) || ''; }
    catch (e) { return -1; }
  }
  document.body.innerHTML = '<div id="radar-injected">' + html + '</div>';
  return html.length;
}`;

export class Blocked extends Error {}
export class Cancelled extends Error {}

// --- small helpers ported from radar.py ---
export function normalizeUrl(url, keepQuery = false) {
  let u;
  try { u = new URL(String(url).trim()); } catch (e) { return null; }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return null;
  u.hash = '';
  if (!keepQuery) {
    u.search = '';
  } else {
    const q = new URLSearchParams();
    for (const [k, v] of new URLSearchParams(u.search)) if (!TRACKING.test(k)) q.append(k, v);
    u.search = q.toString();
  }
  return u.href;
}

export function slugify(s) {
  return String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

export function dig(obj, path) {
  let cur = obj;
  for (const part of String(path || '').split('.').filter(Boolean)) {
    if (cur && typeof cur === 'object') cur = Array.isArray(cur) && /^\d+$/.test(part) ? cur[+part] : cur[part];
    else return undefined;
  }
  return cur;
}

export function fill(tpl, item) {
  // "{slug:jobTitle}-{lower:jobId}" -> values from a json item
  return tpl.replace(/\{([^{}]+)\}/g, (_, expr) => {
    const i = expr.lastIndexOf(':');
    const fn = i >= 0 ? expr.slice(0, i) : '';
    let v = dig(item, i >= 0 ? expr.slice(i + 1) : expr);
    v = v === undefined || v === null ? '' : String(v);
    if (fn === 'slug') v = slugify(v);
    else if (fn === 'lower') v = v.toLowerCase();
    return v;
  });
}

function mapItem(item, cap) {
  const title = String(dig(item, cap.title || 'title') || '');
  const lines = [title];
  if (cap.pay) {
    const lo = dig(item, cap.pay.min), hi = dig(item, cap.pay.max), unit = dig(item, cap.pay.unit) || '';
    if (lo || hi) lines.push(`€ ${lo || hi} - € ${hi || lo} per ${String(unit).toLowerCase()}`);
  }
  for (const f of cap.text || []) {
    const v = dig(item, f);
    if (v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && !v.length)) lines.push(`${f}: ${Array.isArray(v) ? v.join(', ') : v}`);
  }
  return { url: fill(cap.link, item), title, text: lines.join('\n') };
}

const page = (tpl, n) => tpl.split('{page}').join(String(n));

// robots.txt with * and $ wildcards (same rules as radar.py)
export function parseRobots(text) {
  const groups = [];
  let agents = [], rules = [], last = null;
  for (const raw of String(text || '').split(/\r?\n/)) {
    const line = raw.split('#')[0].trim();
    const i = line.indexOf(':');
    if (i < 0) continue;
    const k = line.slice(0, i).trim().toLowerCase(), v = line.slice(i + 1).trim();
    if (k === 'user-agent') {
      if (last === 'rule') { groups.push([agents, rules]); agents = []; rules = []; }
      agents.push(v.toLowerCase()); last = 'agent';
    } else if ((k === 'allow' || k === 'disallow') && agents.length) {
      rules.push([k === 'allow', v]); last = 'rule';
    }
  }
  if (agents.length) groups.push([agents, rules]);
  return groups;
}

// seconds robots.txt asks between requests (Crawl-delay) for our agent, else for *; capped at 30 (same as radar.py)
export function crawlDelay(text, agent = 'job-radar', cap = 30) {
  let named = null, star = null, agents = [], last = null;
  for (const raw of String(text || '').split(/\r?\n/)) {
    const line = raw.split('#')[0].trim();
    const i = line.indexOf(':');
    if (i < 0) continue;
    const k = line.slice(0, i).trim().toLowerCase(), v = line.slice(i + 1).trim();
    if (k === 'user-agent') {
      if (last !== 'agent') agents = [];
      agents.push(v.toLowerCase()); last = 'agent';
      continue;
    }
    last = 'rule';
    if (k === 'crawl-delay') {
      const d = parseFloat(v);
      if (Number.isNaN(d)) continue;
      if (agents.some((a) => a !== '*' && agent.includes(a))) named = d;
      else if (agents.includes('*')) star = d;
    }
  }
  const d = named !== null ? named : star;
  return Math.min(Math.max(d || 0, 0), cap);
}

export function robotsAllows(groups, url, agent = 'job-radar') {
  const u = new URL(url);
  const path = (u.pathname || '/') + (u.search || '');
  const mine = groups.filter(([a]) => a.some((x) => x !== '*' && agent.includes(x))).map(([, r]) => r);
  const rules = (mine.length ? mine : groups.filter(([a]) => a.includes('*')).map(([, r]) => r)).flat();
  let best = null;
  for (const [allow, pat] of rules) {
    if (!pat) continue;
    let rx = '^' + pat.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*');
    if (rx.endsWith('\\$')) rx = rx.slice(0, -2) + '$';
    if (new RegExp(rx).test(path)) {
      const key = [pat.length, allow ? 1 : 0];
      if (!best || key[0] > best[0] || (key[0] === best[0] && key[1] > best[1])) best = key;
    }
  }
  return best ? best[1] === 1 : true;
}

// --- DevTools protocol ---
export class CDP {
  static async connect(url, WS = globalThis.WebSocket) {
    return new CDP(await openSocket(url, WS));
  }

  constructor(ws) {
    this.ws = ws;
    this.seq = 0;
    this.pending = new Map();
    this.listeners = new Set();
    this.closed = false;
    ws.onmessage = (ev) => this.onMessage(ev.data);
    ws.onclose = () => {
      this.closed = true;
      for (const p of this.pending.values()) { clearTimeout(p.timer); p.reject(new Error('browser connection closed')); }
      this.pending.clear();
    };
  }

  onMessage(data) {
    const msg = JSON.parse(typeof data === 'string' ? data : new TextDecoder().decode(data));
    if (msg.id !== undefined) {
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      clearTimeout(p.timer);
      if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message}`));
      else p.resolve(msg.result || {});
      return;
    }
    for (const fn of [...this.listeners]) {
      try { fn(msg); } catch (e) { /* one bad listener shouldn't stop the others */ }
    }
  }

  send(method, params = {}, sessionId, timeoutMs = 60000) {
    if (this.closed) return Promise.reject(new Error('browser connection closed'));
    const id = ++this.seq;
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error(`${method}: no answer`)); }, timeoutMs);
      this.pending.set(id, { resolve, reject, method, timer });
      this.ws.send(JSON.stringify(msg));
    });
  }

  on(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }

  close() { try { this.ws.close(); } catch (e) { /* already closed */ } }
}

// Stand-in for a WebSocket when the DevTools messages go through a child process.
//   'nul'     - Chrome's --remote-debugging-pipe: every message ends with \0, both ways
//   'b64line' - relay.ps1 (Windows): one base64 line per message from the browser, one plain
//               JSON line per message to it (non-ASCII escaped, so the console code page can't
//               mangle it); lines starting with # are the relay's own notes (#ready)
export class ProcTransport {
  constructor(proc, framing) {
    this.proc = proc;
    this.framing = framing;
    this.parts = [];
    this.onmessage = null;
    this.onclose = null;
    this.closed = false;
    this.ready = framing === 'nul';
    this.waiters = [];
    this.stderr = '';
    const sep = framing === 'nul' ? '\0' : '\n';
    proc.onStdout((chunk) => {
      let start = 0, i;
      // only the new chunk is searched, so a big message in many chunks stays cheap
      while ((i = chunk.indexOf(sep, start)) >= 0) {
        this.parts.push(chunk.slice(start, i));
        const msg = this.parts.join('');
        this.parts = [];
        start = i + 1;
        this.deliver(msg);
      }
      if (start < chunk.length) this.parts.push(chunk.slice(start));
    });
    proc.onStderr((chunk) => { this.stderr = (this.stderr + chunk).slice(-3000); });
    proc.onExit((code, why) => {
      const was = this.closed;
      this.closed = true;
      const err = new Error(`the helper process ended (code ${code})${why ? ': ' + why : ''}. ${this.stderr.slice(-400)}`.trim());
      for (const w of this.waiters.splice(0)) w.reject(err);
      if (!was && this.onclose) this.onclose();
    });
  }

  deliver(msg) {
    if (msg.endsWith('\r')) msg = msg.slice(0, -1);
    if (!msg) return;
    if (this.framing === 'b64line') {
      if (msg[0] === '#') {
        if (msg.startsWith('#ready')) {
          this.ready = true;
          for (const w of this.waiters.splice(0)) w.resolve();
        }
        return;
      }
      try { msg = b64ToText(msg); } catch (e) { return; }
    }
    if (this.onmessage) this.onmessage({ data: msg });
  }

  // resolves once the relay says it is connected (straight away for the pipe)
  whenReady(timeoutMs = 20000) {
    if (this.ready) return Promise.resolve();
    if (this.closed) return Promise.reject(new Error('the helper process ended. ' + this.stderr.slice(-400)));
    return new Promise((resolve, reject) => {
      const w = { resolve: () => { clearTimeout(t); resolve(); }, reject: (e) => { clearTimeout(t); reject(e); } };
      const t = setTimeout(() => {
        this.waiters = this.waiters.filter((x) => x !== w);
        reject(new Error('the helper process did not connect to the browser. ' + this.stderr.slice(-400)));
      }, timeoutMs);
      this.waiters.push(w);
    });
  }

  send(text) {
    if (this.closed) throw new Error('browser connection closed');
    const out = this.framing === 'nul' ? text + '\0' : asciiJson(text) + '\n';
    Promise.resolve(this.proc.write(out)).catch(() => {});
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    try { Promise.resolve(this.proc.end()).catch(() => {}); } catch (e) { /* already gone */ }
    if (this.onclose) this.onclose();
  }
}

export function asciiJson(text) {
  return text.replace(/[\u007f-￿]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}

export function b64ToText(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

export class Tab {
  static async open(cdp, userAgent) {
    // its own window: a tab behind another one counts as hidden, and hidden pages don't load more on scroll
    const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank', newWindow: true });
    const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
    const tab = new Tab(cdp, targetId, sessionId);
    await tab.send('Page.enable');
    await tab.send('Emulation.setFocusEmulationEnabled', { enabled: true }).catch(() => {});
    await tab.send('Network.enable');
    if (userAgent) await tab.send('Network.setUserAgentOverride', { userAgent, acceptLanguage: 'nl-NL,nl;q=0.9,en;q=0.8' });
    return tab;
  }

  constructor(cdp, targetId, sessionId) {
    this.cdp = cdp;
    this.targetId = targetId;
    this.sessionId = sessionId;
  }

  send(method, params, timeoutMs) { return this.cdp.send(method, params, this.sessionId, timeoutMs); }

  on(fn) { return this.cdp.on((m) => { if (m.sessionId === this.sessionId) fn(m); }); }

  // {status, mime} of the main document; resolves at DOMContentLoaded (or after timeoutMs)
  async goto(url, timeoutMs = 30000) {
    let status = 0, mime = '', frameId = null, ready;
    const loaded = new Promise((r) => { ready = r; });
    const off = this.on((m) => {
      if (m.method === 'Network.responseReceived' && m.params.type === 'Document' && !status &&
          (!frameId || m.params.frameId === frameId)) {
        status = m.params.response.status;
        mime = m.params.response.mimeType || '';
      }
      if (m.method === 'Page.domContentEventFired') ready();
    });
    try {
      const r = await this.send('Page.navigate', { url }, timeoutMs);
      if (r.errorText) throw new Error(`${r.errorText} on ${url}`);
      frameId = r.frameId;
      await Promise.race([loaded, sleep(timeoutMs)]);
    } finally {
      off();
    }
    return { status, mime };
  }

  async evaluate(fnSource, arg) {
    const expression = arg === undefined ? `(${fnSource})()` : `(${fnSource})(${JSON.stringify(arg)})`;
    return this.expr(expression);
  }

  async expr(expression) {
    const r = await this.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }, 60000);
    if (r.exceptionDetails) {
      const d = r.exceptionDetails;
      throw new Error('page script failed: ' + String((d.exception && d.exception.description) || d.text || '').slice(0, 200));
    }
    return r.result ? r.result.value : undefined;
  }

  close() { return this.cdp.send('Target.closeTarget', { targetId: this.targetId }).catch(() => {}); }
}

// Starts Chrome/Edge and connects to it. spawn(cmd, args) gives a process handle (see the top).
//   via 'websocket' - DevTools port, and this page opens the socket itself (the tests; an app page
//                     that may open local sockets)
//   via 'pipe'      - --remote-debugging-pipe through /bin/sh (Mac/Linux): fd 3 reads our stdin,
//                     fd 4 writes our stdout, so no socket and no helper is needed
//   via 'relay'     - DevTools port plus a helper process, relay(wsUrl) -> [cmd, args], that passes
//                     messages between its stdin/stdout and the socket (PowerShell on Windows)
// portFile + readFile: Chrome also writes its port into <profile>/DevToolsActivePort; reading it
// covers a browser that keeps its stderr to itself. Delete the old file before calling.
// the cache stays small (64 MB): this browser only ever visits the same two dozen job sites.
// The three sites read side by side must all count as on screen, or pages that load more jobs as you
// scroll stop after the first batch (Tempo-Team gave 15 of ~309): no throttling of background pages.
export const BROWSER_ARGS = ['--no-first-run', '--no-default-browser-check', '--disable-background-networking',
  '--disable-sync', '--disable-gpu', '--window-size=1366,900', '--lang=nl-NL',
  '--disk-cache-size=67108864', '--disable-gpu-shader-disk-cache',
  '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
  '--disable-features=CalculateNativeWinOcclusion'];

export async function launchBrowser(spawn, browserPath, profileDir, opts = {}) {
  const { headless = true, via = 'websocket', relay, portFile, readFile, timeoutMs = 30000 } = opts;
  const args = [`--user-data-dir=${profileDir}`, ...BROWSER_ARGS];
  if (headless) args.push('--headless=new');
  const procs = [];
  const stopAll = () => { for (const p of procs) { try { Promise.resolve(p.kill()).catch(() => {}); } catch (e) { /* gone */ } } };
  let transport = null;
  try {
    if (via === 'pipe') {
      args.push('--remote-debugging-pipe', 'about:blank');
      const proc = spawn('/bin/sh', ['-c', 'exec "$0" "$@" 3<&0 4>&1 0</dev/null 1>/dev/null', browserPath, ...args]);
      procs.push(proc);
      transport = new ProcTransport(proc, 'nul');
    } else {
      args.push('--remote-debugging-port=0', '--remote-allow-origins=*', 'about:blank');
      const proc = spawn(browserPath, args);
      procs.push(proc);
      const wsUrl = await waitForDevTools(proc, { portFile, readFile, timeoutMs });
      if (via === 'relay') {
        const [cmd, rargs] = relay(wsUrl);
        const rp = spawn(cmd, rargs);
        procs.push(rp);
        transport = new ProcTransport(rp, 'b64line');
        await transport.whenReady(timeoutMs);
      } else {
        transport = await openSocket(wsUrl);
      }
    }
    const cdp = new CDP(transport);
    let version;
    try {
      version = await cdp.send('Browser.getVersion', {}, undefined, 20000);
    } catch (e) {
      const tail = transport.stderr ? ' ' + transport.stderr.slice(-300) : '';
      throw new Error(`no answer from the browser (${via}): ${e.message}${tail}`);
    }
    return {
      cdp,
      via,
      product: version.product,
      // the headless browser says "HeadlessChrome"; send what the normal browser sends (as radar.py does)
      userAgent: String(version.userAgent || '').replace('HeadlessChrome', 'Chrome'),
      async close() {
        try { await cdp.send('Browser.close', {}, undefined, 5000); } catch (e) { /* already gone */ }
        cdp.close();
        await sleep(300);
        stopAll();
      },
    };
  } catch (e) {
    if (transport) transport.close();
    stopAll();
    throw e;
  }
}

function openSocket(url, WS = globalThis.WebSocket) {
  return new Promise((resolve, reject) => {
    let ws;
    try { ws = new WS(url); } catch (e) { reject(new Error('this page may not open the browser connection itself (' + e.message + ')')); return; }
    const timer = setTimeout(() => { try { ws.close(); } catch (e) { /* never opened */ } reject(new Error('timed out connecting to the browser')); }, 8000);
    ws.onopen = () => { clearTimeout(timer); resolve(ws); };
    ws.onerror = () => { clearTimeout(timer); reject(new Error('could not connect to the browser at ' + url)); };
  });
}

function waitForDevTools(proc, { portFile, readFile, timeoutMs }) {
  return new Promise((resolve, reject) => {
    let buf = '', done = false, poll = null;
    const finish = (err, url) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (poll) clearInterval(poll);
      if (err) reject(err); else resolve(url);
    };
    const timer = setTimeout(() => finish(new Error(`the browser did not start (no DevTools address after ${Math.round(timeoutMs / 1000)} s). ${buf.slice(-300)}`)), timeoutMs);
    proc.onStderr((chunk) => {
      buf = (buf + chunk).slice(-5000);
      const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) finish(null, m[1]);
    });
    proc.onExit((code, why) => finish(new Error(`the browser closed right away (code ${code})${why ? ': ' + why : ''}. ${buf.slice(-300)}`)));
    if (portFile && readFile) {
      poll = setInterval(async () => {
        try {
          const [port, path] = String(await readFile(portFile)).split(/\r?\n/);
          if (/^\d+$/.test(port) && path && path.startsWith('/devtools/')) finish(null, `ws://127.0.0.1:${port}${path}`);
        } catch (e) { /* not written yet */ }
      }, 400);
    }
  });
}

// --- reading the sources ---
function firstUrl(src) {
  if (src.url) return src.url;
  if (src.url_template) return page(src.url_template, src.page_start || 1);
  return null;
}

class Robots {
  constructor() { this.cache = new Map(); this.last = new Map(); }

  async check(tab, url, timeoutMs) {
    const origin = new URL(url).origin;
    if (!this.cache.has(origin)) {
      let groups = [], note = '', delay = 0;
      try {
        const { status, mime } = await tab.goto(origin + '/robots.txt', timeoutMs);
        if (status === 200 && !/html/i.test(mime)) {
          const text = await tab.expr('document.body ? document.body.innerText : ""');
          groups = parseRobots(text);
          delay = crawlDelay(text);
        } else note = `robots.txt status ${status}`;
      } catch (e) {
        note = 'robots.txt unreachable';
      }
      this.cache.set(origin, { groups, note, delay });
    }
    const { groups, note } = this.cache.get(origin);
    return { allowed: robotsAllows(groups, url), note };
  }

  // the site's Crawl-delay in seconds (0 when it asks for none)
  delay(url) { return (this.cache.get(new URL(url).origin) || { delay: 0 }).delay; }

  // wait until the site's Crawl-delay has passed since our last page there
  async waitTurn(url) {
    const origin = new URL(url).origin, d = this.delay(url);
    if (d && this.last.has(origin)) await sleep(Math.max(0, this.last.get(origin) + d * 1000 - Date.now()));
    this.last.set(origin, Date.now());
  }
}

async function politeSleep(cfg) {
  const [a, b] = cfg.polite_ms;
  await sleep(a + Math.random() * (b - a));
}

async function dismissCookies(tab) {
  try { return await tab.evaluate(COOKIE_JS, [COOKIE_SELECTORS, COOKIE_TEXT]); } catch (e) { return null; }
}

async function openPage(tab, url, cfg, signal) {
  if (signal && signal.aborted) throw new Cancelled('stopped');
  let { status } = await tab.goto(url, cfg.timeout_ms);
  for (const waitS of [8, 20]) {
    // Manpower & co. throw the odd 502/503; give the server a moment and try again
    if (status < 500) break;
    await sleep(waitS * 1000);
    ({ status } = await tab.goto(url, cfg.timeout_ms));
  }
  await sleep(400);
  if (await dismissCookies(tab)) await sleep(400);
  const titleNow = async () => String(await tab.expr('document.title').catch(() => '') || '');
  let title = await titleNow();
  // a "please wait" page (Science at Work's "Even geduld...") often clears by itself after a few seconds,
  // as it does for a person: give it that time. Nothing gets clicked; if it stays, the site counts as blocked.
  for (let i = 0; i < 10 && BLOCKED_TITLE.test(title); i++) {
    await sleep(1500);
    title = await titleNow();
    if (!BLOCKED_TITLE.test(title)) { status = 200; await sleep(800); if (await dismissCookies(tab)) await sleep(400); }
  }
  if (BLOCKED_TITLE.test(title)) throw new Blocked(`blocked/challenge page (${title.slice(0, 60)})`);
  if ([401, 403, 429].includes(status)) throw new Blocked(`HTTP ${status}`);
  if (status >= 500) throw new Error(`HTTP ${status} on ${url}`);
  return status;
}

async function countLinks(tab, src) {
  try { return await tab.evaluate(COUNT_JS, [src.include || [], src.exclude || []]); } catch (e) { return 0; }
}

async function waitLinks(tab, src, cfg, prev = 0, timeoutMs) {
  // wait until the number of job links grows past prev and then holds still
  const end = Date.now() + (timeoutMs || cfg.timeout_ms);
  let last = -1;
  while (Date.now() < end) {
    const n = await countLinks(tab, src);
    if (n > prev && n === last) break;
    last = n;
    await sleep(700);
  }
  await sleep(src.wait_ms || cfg.wait_ms);
  await dismissCookies(tab);
  return countLinks(tab, src);
}

function extract(ctx) {
  return ctx.tab.evaluate(ctx.extractJs, { include: ctx.src.include || [], exclude: ctx.src.exclude || [] });
}

const RUNNERS = {
  async single(ctx) {
    const { tab, src, cfg, res } = ctx;
    await openPage(tab, src.url, cfg, ctx.signal);
    await waitLinks(tab, src, cfg, 0, src.wait_first_ms || 15000);
    // some pages lazy-load the list further down
    for (let i = 0; i < (src.scrolls ?? 2); i++) {
      await tab.expr('window.scrollTo(0, document.documentElement.scrollHeight)');
      await sleep(800);
    }
    ctx.add(await extract(ctx));
    res.pages = 1;
  },

  async pages(ctx) {
    const { tab, src, cfg, res } = ctx;
    const start = src.page_start || 1, step = src.page_step || 1;
    for (let i = 0; i < (src.max_pages || cfg.max_pages); i++) {
      const url = i === 0 && src.url ? src.url : page(src.url_template, start + i * step);
      await openPage(tab, url, cfg, ctx.signal);
      // first page may be slow to render; an empty page past the end shouldn't cost much
      await waitLinks(tab, src, cfg, 0, i === 0 ? 15000 : 9000);
      const found = await extract(ctx);
      res.pages += 1;
      ctx.progress();
      if (!found.length || ctx.add(found) === 0) break;
      await politeSleep(cfg);
    }
  },

  async loadmore(ctx) {
    const { tab, src, cfg, res } = ctx;
    await openPage(tab, src.url, cfg, ctx.signal);
    await waitLinks(tab, src, cfg, 0, 20000);
    ctx.add(await extract(ctx));
    res.pages = 1;
    let stale = 0;
    for (let i = 0; i < (src.max_clicks || cfg.max_pages); i++) {
      if (ctx.signal && ctx.signal.aborted) throw new Cancelled('stopped');
      const before = await countLinks(tab, src);
      if (!(await tab.evaluate(CLICK_TEXT_JS, src.loadmore_text))) break;
      await waitLinks(tab, src, cfg, before, 15000);
      res.pages += 1;
      ctx.progress();
      if (ctx.add(await extract(ctx)) === 0) { if (++stale >= 2) break; } else stale = 0;
    }
  },

  async scroll(ctx) {
    const { tab, src, cfg, res } = ctx;
    await openPage(tab, src.url, cfg, ctx.signal);
    await waitLinks(tab, src, cfg, 0, 20000);
    ctx.add(await extract(ctx));
    res.pages = 1;
    let stale = 0;
    for (let i = 0; i < (src.max_scrolls || cfg.max_scrolls); i++) {
      if (ctx.signal && ctx.signal.aborted) throw new Cancelled('stopped');
      const before = await countLinks(tab, src);
      await tab.expr('window.scrollTo(0, document.documentElement.scrollHeight)');
      await tab.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 600, y: 500, deltaX: 0, deltaY: 2500 }).catch(() => {});
      if (src.loadmore_text) await tab.evaluate(CLICK_TEXT_JS, src.loadmore_text);
      await waitLinks(tab, src, cfg, before, 6000);
      res.pages += 1;
      ctx.progress();
      if (ctx.add(await extract(ctx)) === 0) { if (++stale >= 3) break; } else stale = 0;
    }
  },

  async capture(ctx) {
    // sites that render jobs from a JSON call without real links (Adecco): read the JSON the page fetches
    const { tab, src, cfg, res } = ctx;
    const cap = src.capture;
    const rx = new RegExp(cap.url);
    const must = cap.request_contains;
    const wanted = new Set();
    let bodies = [];
    const off = tab.on((m) => {
      if (m.method === 'Network.requestWillBeSent' && rx.test(m.params.request.url)) {
        const post = m.params.request.postData || '';
        // skip the page's own unfiltered calls
        if (!must || post.includes(must) || m.params.request.url.includes(must) || (!post && m.params.request.hasPostData)) {
          wanted.add(m.params.requestId);
        }
      }
      if (m.method === 'Network.loadingFinished' && wanted.has(m.params.requestId)) {
        wanted.delete(m.params.requestId);
        bodies.push(tab.send('Network.getResponseBody', { requestId: m.params.requestId }).catch(() => null));
      }
    });
    try {
      const start = src.page_start || 1;
      for (let i = 0; i < (src.max_pages || cfg.max_pages); i++) {
        bodies = [];
        await openPage(tab, page(src.url_template, start + i), cfg, ctx.signal);
        const end = Date.now() + 20000;
        while (!bodies.length && Date.now() < end) await sleep(300);
        await sleep(src.wait_ms || cfg.wait_ms);
        const found = [];
        for (const b of await Promise.all(bodies)) {
          if (!b) continue;
          let data;
          try { data = JSON.parse(b.base64Encoded ? atob(b.body) : b.body); } catch (e) { continue; }
          for (const item of dig(data, cap.items) || []) found.push(mapItem(item, cap));
        }
        res.pages += 1;
        ctx.progress();
        if (!found.length || ctx.add(found) === 0) break;
        await politeSleep(cfg);
      }
    } finally {
      off();
    }
  },

  async fetchhtml(ctx) {
    // lists that come from an ajax call returning HTML (WP Job Manager and the like)
    const { tab, src, cfg, res } = ctx;
    await openPage(tab, src.url, cfg, ctx.signal);
    await sleep(1000);
    const start = src.page_start || 1;
    for (const tpl of src.fetch_templates || [src.fetch_template]) {
      for (let i = 0; i < (src.max_pages || cfg.max_pages); i++) {
        const got = await tab.evaluate(INJECT_JS, [page(tpl, start + i), src.json_field || null]);
        if (got === null || got === undefined || got <= 0) {
          if (got && got < -1 && res.pages === 0) throw new Error(`ajax HTTP ${-got}`);
          break;
        }
        const found = await extract(ctx);
        res.pages += 1;
        ctx.progress();
        if (!found.length || ctx.add(found) === 0) break;
        await politeSleep(cfg);
      }
    }
  },
};

async function runSource(browser, src, cfg, robots, extractJs, onProgress, signal) {
  const t0 = Date.now();
  const res = { status: 'ok', count: 0, pages: 0, message: '' };
  const items = new Map();
  const keepQuery = !!src.keep_query;
  const add = (found) => {
    let added = 0;
    for (const it of found || []) {
      const url = normalizeUrl(it.url || '', keepQuery);
      if (!url) continue;
      const text = cleanText(it.text);
      const prev = items.get(url);
      if (!prev) { items.set(url, { url, title: clean(it.title, 200), text }); added++; }
      else if (text.length > prev.text.length) { prev.text = text; if (it.title) prev.title = clean(it.title, 200); }
    }
    return added;
  };
  const progress = () => onProgress(src.id, { state: 'running', count: items.size, pages: res.pages });
  let tab = null;
  try {
    if (!RUNNERS[src.mode || 'single']) throw new Error(`mode ${src.mode} isn't supported in the app`);
    tab = await Tab.open(browser.cdp, browser.userAgent);
    const first = firstUrl(src);
    const { allowed, note } = await robots.check(tab, first, cfg.timeout_ms);
    if (note) res.message = note;
    const delay = robots.delay(first);
    if (delay) {   // robots.txt asks for pauses: never go faster than that between this site's pages
      const [lo, hi] = cfg.polite_ms;
      cfg = { ...cfg, polite_ms: [Math.max(lo, delay * 1000), Math.max(hi, delay * 1000 + 500)] };
    }
    let source = src;
    let ok = allowed;
    if (src.mode === 'fetchhtml' && allowed) {
      // the ajax urls get the same robots.txt check as the page
      const keep = [];
      for (const t of src.fetch_templates || [src.fetch_template]) {
        if ((await robots.check(tab, new URL(page(t, 1), first).href, cfg.timeout_ms)).allowed) keep.push(t);
      }
      source = { ...src, fetch_templates: keep };
      ok = keep.length > 0;
    }
    if (!ok) {
      res.status = 'skipped';
      res.message = 'robots.txt disallows this page';
    } else {
      onProgress(src.id, { state: 'running', count: 0, pages: 0 });
      await RUNNERS[source.mode || 'single']({ tab, src: source, cfg, res, add, progress, extractJs, signal });
      // no links: if the site's own "no vacancies" text is there, the list is just empty right now
      if (!items.size && source.empty_text) {
        const txt = String(await tab.expr('document.body ? document.body.innerText : ""').catch(() => '') || '');
        res.none = emptyTextSays(source.empty_text, txt);
      }
    }
  } catch (e) {
    if (e instanceof Cancelled) { res.status = 'stopped'; res.message = 'stopped'; }
    else if (e instanceof Blocked) { res.status = 'blocked'; res.message = e.message; }
    else { res.status = 'fail'; res.message = String(e.message || e).slice(0, 300); }
  } finally {
    if (tab) await tab.close();
  }
  res.count = items.size;
  res.duration_s = Math.round((Date.now() - t0) / 100) / 10;
  if (res.status === 'ok' && !items.size) {
    if (res.none) {
      res.status = 'none';
      res.message = NO_OPENINGS + (res.message ? ` (${res.message})` : '');
    } else {
      res.status = 'empty';
      res.message = res.message || 'no job links found - page layout may have changed';
    }
  }
  delete res.none;
  onProgress(src.id, { state: res.status, count: res.count, pages: res.pages, message: res.message });
  return { res, items: [...items.values()] };
}

// Ad text of jobs the radar hasn't seen before, so the morning review can judge language and experience.
async function fetchDetails(browser, jobs, cfg, robots, onDetail, signal) {
  const out = new Map();
  if (!jobs.length) return out;
  const tab = await Tab.open(browser.cdp, browser.userAgent);
  try {
    for (const job of jobs.slice(0, cfg.detail_max)) {
      if (signal && signal.aborted) break;
      try {
        if (!(await robots.check(tab, job.url, cfg.timeout_ms)).allowed) continue;
        await robots.waitTurn(job.url);
        await openPage(tab, job.url, cfg, signal);
        await sleep(1500);
        const text = cleanText(await tab.evaluate(DETAIL_JS), 15000);
        if (text.length >= 150) out.set(job.url, text);
      } catch (e) {
        /* a blocked or broken ad page just stays without text */
      }
      onDetail(out.size, Math.min(jobs.length, cfg.detail_max));
      await politeSleep(cfg);
    }
  } finally {
    await tab.close();
  }
  return out;
}

// Reads every source and returns the payload the radar merges (docs/data/inbox, version 2).
// knownUrls: links already in jobs.json, so only new jobs get their ad text fetched.
export async function collect({ browser, sources, extractJs, knownUrls = new Set(), cfg: userCfg = {},
  onProgress = () => {}, onDetail = () => {}, signal } = {}) {
  const cfg = { ...DEFAULTS, ...userCfg };
  // a source can have its own settings for the app ("app": {...}), e.g. more pages or a slower pace here
  const all = sources.filter((s) => !s.disabled).map((s) => ({ ...s, ...(s.app || {}) }));
  // "app": {"skip": "why"} = left out here (e.g. the site asks this computer for a robot check);
  // it's not in the payload at all, so the radar keeps what the GitHub run says about it
  for (const s of all.filter((x) => x.skip)) onProgress(s.id, { state: 'later', count: 0, pages: 0, message: String(s.skip) });
  const todo = all.filter((s) => !s.skip);
  const robots = new Robots();
  const results = {};
  const queue = [...todo];
  const worker = async () => {
    while (queue.length) {
      if (signal && signal.aborted) break;
      const src = queue.shift();
      const merged = { ...cfg, ...['polite_ms', 'wait_ms', 'timeout_ms'].reduce((o, k) => (src[k] ? { ...o, [k]: src[k] } : o), {}) };
      results[src.id] = await runSource(browser, src, merged, robots, extractJs, onProgress, signal);
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, cfg.concurrency) }, worker));

  // new links only; taken in turns from each source so one big list can't use up detail_max alone.
  // no_details sources are left out, as in radar.py (ad pages blocked, or robots.txt asks for long pauses)
  const noDetails = new Set(todo.filter((s) => s.no_details).map((s) => s.id));
  const lists = Object.entries(results).filter(([id]) => !noDetails.has(id))
    .map(([, r]) => r.items.filter((it) => !knownUrls.has(it.url)));
  const fresh = [], picked = new Set();
  for (let i = 0; lists.some((l) => i < l.length); i++) {
    for (const l of lists) {
      if (i < l.length && !picked.has(l[i].url)) { picked.add(l[i].url); fresh.push(l[i]); }
    }
  }
  const details = await fetchDetails(browser, fresh, cfg, robots, onDetail, signal);

  const payload = { v: 2, device: 'desktop-app', collected_at: new Date().toISOString(), sources: {} };
  for (const [id, { res, items }] of Object.entries(results)) {
    payload.sources[id] = {
      // "none" is a complete read too: the site itself says there are no openings
      status: res.status, complete: COMPLETE.has(res.status), pages: res.pages, count: res.count,
      message: res.message, duration_s: res.duration_s,
      items: items.map((it) => (details.has(it.url) ? { ...it, detail: details.get(it.url) } : it)),
    };
  }
  return payload;
}

// gzip + base64, for the GitHub upload
export async function gzipBase64(text) {
  const gz = await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer();
  const bytes = new Uint8Array(gz);
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// --- plan B: no live connection to the browser ---------------------------------------------
// When the app can't hold a DevTools connection, each page is loaded with "browser --dump-dom"
// (dump(url) -> html) and the links are read from that HTML with parse(html, url). Works for
// sources that are plain page lists (single / pages); the rest are left to the GitHub run.

// rough link reader for plain HTML (the app passes a DOMParser one, which also gets card text)
export function parseLinksRegex(html, baseUrl, include = [], exclude = []) {
  const inc = include.map((s) => new RegExp(s, 'i')), exc = exclude.map((s) => new RegExp(s, 'i'));
  const out = new Map();
  const rx = /<a\b[^>]*\bhref\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))[^>]*>([\s\S]*?)<\/a>/gi;
  let m;
  while ((m = rx.exec(html))) {
    let href = (m[2] ?? m[3] ?? m[4] ?? '').replace(/&amp;/g, '&');
    try { href = new URL(href, baseUrl).href.split('#')[0]; } catch (e) { continue; }
    if (inc.length && !inc.some((r) => r.test(href))) continue;
    if (exc.some((r) => r.test(href))) continue;
    const text = m[5].replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
    const prev = out.get(href);
    if (!prev || text.length > prev.text.length) out.set(href, { url: href, title: text.slice(0, 160), text: text.slice(0, 600) });
  }
  return [...out.values()];
}

export async function collectSimple({ dump, parse = parseLinksRegex, sources, cfg: userCfg = {}, onProgress = () => {}, signal } = {}) {
  const cfg = { ...DEFAULTS, ...userCfg };
  const robotsCache = new Map();
  const allowed = async (url) => {
    const origin = new URL(url).origin;
    if (!robotsCache.has(origin)) {
      let groups = [];
      try {
        const html = await dump(origin + '/robots.txt');
        const pre = html.match(/<pre[^>]*>([\s\S]*?)<\/pre>/i);
        if (pre) groups = parseRobots(pre[1].replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>'));
      } catch (e) { /* no robots.txt known: no rules */ }
      robotsCache.set(origin, groups);
    }
    return robotsAllows(robotsCache.get(origin), url);
  };
  const payload = { v: 2, device: 'desktop-app-dump', collected_at: new Date().toISOString(), sources: {} };
  for (const s0 of sources.filter((s) => !s.disabled)) {
    const src = { ...s0, ...(s0.app || {}) };
    if (src.skip) {
      onProgress(src.id, { state: 'later', count: 0, pages: 0, message: String(src.skip) });
      continue;
    }
    if (!['single', 'pages'].includes(src.mode || 'single')) {
      // not in the payload at all, so the radar keeps what the GitHub run says about it
      onProgress(src.id, { state: 'later', count: 0, pages: 0, message: 'needs the live browser connection (left to the GitHub run)' });
      continue;
    }
    if (signal && signal.aborted) break;
    const t0 = Date.now();
    const res = { status: 'ok', pages: 0, message: '' };
    const items = new Map();
    let firstText = '';
    const add = (found) => {
      let added = 0;
      for (const it of found) {
        const url = normalizeUrl(it.url, !!src.keep_query);
        if (url && !items.has(url)) { items.set(url, { url, title: clean(it.title), text: cleanText(it.text) }); added++; }
      }
      return added;
    };
    try {
      if (signal && signal.aborted) throw new Cancelled('stopped');
      const mode = src.mode || 'single';
      const first = firstUrl(src);
      if (!(await allowed(first))) {
        res.status = 'skipped';
        res.message = 'robots.txt disallows this page';
      } else {
        onProgress(src.id, { state: 'running', count: 0, pages: 0 });
        const max = mode === 'single' ? 1 : (src.max_pages || cfg.max_pages);
        const start = src.page_start || 1, step = src.page_step || 1;
        for (let i = 0; i < max; i++) {
          if (signal && signal.aborted) throw new Cancelled('stopped');
          const url = i === 0 && src.url ? src.url : page(src.url_template, start + i * step);
          const html = await dump(url);
          const title = (html.match(/<title[^>]*>([\s\S]*?)<\/title>/i) || [, ''])[1];
          if (BLOCKED_TITLE.test(title)) throw new Blocked(`blocked/challenge page (${clean(title, 60)})`);
          if (i === 0 && src.empty_text) firstText = htmlText(html);
          const found = parse(html, url, src.include || [], src.exclude || []);
          res.pages += 1;
          onProgress(src.id, { state: 'running', count: items.size, pages: res.pages });
          if (!found.length || add(found) === 0) break;
          await politeSleep(cfg);
        }
      }
    } catch (e) {
      if (e instanceof Cancelled) { res.status = 'stopped'; res.message = 'stopped'; }
      else if (e instanceof Blocked) { res.status = 'blocked'; res.message = e.message; }
      else { res.status = 'fail'; res.message = String(e.message || e).slice(0, 300); }
    }
    if (res.status === 'ok' && !items.size) {
      if (src.empty_text && emptyTextSays(src.empty_text, firstText)) { res.status = 'none'; res.message = NO_OPENINGS; }
      else { res.status = 'empty'; res.message = 'no job links found'; }
    }
    onProgress(src.id, { state: res.status, count: items.size, pages: res.pages, message: res.message });
    payload.sources[src.id] = { status: res.status, complete: COMPLETE.has(res.status), pages: res.pages, count: items.size,
      message: res.message, duration_s: Math.round((Date.now() - t0) / 100) / 10, items: [...items.values()] };
  }
  return payload;
}
