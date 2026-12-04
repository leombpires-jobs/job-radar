// Phone page for job-radar: reads data/*.json written by the daily run.
// Stars / hidden / "seen up to" live in localStorage on this device only.

const $ = (s) => document.querySelector(s);
const store = {
  get(k, d) { try { const v = localStorage.getItem('jr.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('jr.' + k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
};

const state = {
  jobs: [], health: {}, latest: {}, tab: 'new',
  stars: new Set(store.get('stars', [])),
  hidden: new Set(store.get('hidden', [])),
  seenUpTo: store.get('seenUpTo', null),
};

// owner/repo from https://<owner>.github.io/<repo>/, unless set in Settings
function repoSlug() {
  const saved = store.get('repo', '');
  if (saved) return saved;
  const owner = location.hostname.split('.')[0];
  const repo = location.pathname.split('/').filter(Boolean)[0] || '';
  return location.hostname.endsWith('github.io') && repo ? `${owner}/${repo}` : '';
}

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : '#');

function ago(iso) {
  if (!iso) return 'never';
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 36) return `${h} h ago`;
  return `${Math.round(h / 24)} days ago`;
}

function money(v) { return v >= 1000 ? `€${(v / 1000).toFixed(1).replace('.0', '')}k` : `€${v.toFixed(2).replace(/\.00$/, '')}`; }

function payLabel(h) {
  if (!h || !h.pay_max) return '';
  const unit = { hour: '/h', month: '/mo', year: '/yr', week: '/wk' }[h.pay_unit] || '';
  const range = h.pay_min && h.pay_min !== h.pay_max ? `${money(h.pay_min)}–${money(h.pay_max)}` : money(h.pay_max);
  const per = h.pay_unit !== 'month' && h.pay_month_max ? ` ≈ ${money(h.pay_month_max)}/mo` : '';
  return range + unit + per;
}

function isNew(j) {
  if (j.status !== 'active' || j.baseline) return false;
  const since = state.seenUpTo || (state.latest.run_at ? new Date(new Date(state.latest.run_at).getTime() - 26 * 3600e3).toISOString() : '');
  return !since || j.first_seen > since;
}

function englishFriendly(h) { return h && (h.english_ok || h.posting_lang === 'en'); }

// the guesses from the ad text (hints), overruled by what Claude read in the ad (j.agent) where it said something
function facts(j) {
  const h = { ...(j.hints || {}) };
  const a = j.agent;
  if (!a) return h;
  if (a.dutch === 'required') { h.dutch_required = true; h.english_ok = false; }
  if (a.dutch === 'not needed') { h.dutch_required = false; h.english_ok = true; }
  if (a.pay_min || a.pay_max) {
    const lo = a.pay_min || a.pay_max, hi = a.pay_max || a.pay_min;
    const k = a.pay_per === 'hour' ? (a.hours_max || a.hours_min || 40) * 4.33 : a.pay_per === 'year' ? 1 / 12 : 1;
    Object.assign(h, { pay_min: lo, pay_max: hi, pay_unit: a.pay_per || 'month', pay_month_min: Math.round(lo * k), pay_month_max: Math.round(hi * k) });
  }
  return h;
}

const LEVEL_WORD = { intern: 'internship', trainee: 'traineeship', junior: 'junior', medior: 'medior', senior: 'senior' };
function agentChips(a) {
  const out = ['<span class="chip ok" title="Claude read the ad">✓ ad read</span>'];
  if (a.level) out.push(`<span class="chip lvl">${esc(LEVEL_WORD[a.level])}</span>`);
  if (a.hours_min || a.hours_max) {
    const hrs = a.hours_min && a.hours_max && a.hours_min !== a.hours_max ? `${a.hours_min}–${a.hours_max}` : (a.hours_max || a.hours_min);
    out.push(`<span class="chip">${esc(hrs)} h/wk</span>`);
  }
  if (a.schedule && a.schedule.length) out.push(`<span class="chip">${esc(a.schedule.join(' · '))}</span>`);
  if (a.dutch === 'required') out.push('<span class="chip nl">Dutch required</span>');
  else if (a.dutch === 'preferred') out.push('<span class="chip">Dutch a plus</span>');
  else if (a.dutch === 'not needed') out.push('<span class="chip en">no Dutch needed</span>');
  if (a.english === 'required') out.push('<span class="chip en">English required</span>');
  if (a.other_languages && a.other_languages.length) out.push(`<span class="chip">${esc(a.other_languages.join(', '))}</span>`);
  if (a.diploma) out.push(`<span class="chip">${esc(a.diploma === 'none' ? 'no diploma asked' : a.diploma.toUpperCase())}${a.diploma_field ? ' · ' + esc(a.diploma_field) : ''}</span>`);
  if (a.experience_years === 0) out.push('<span class="chip">no experience needed</span>');
  else if (a.experience_years) out.push(`<span class="chip">${esc(a.experience_years)}+ yrs exp</span>`);
  if (a.remote && a.remote !== 'onsite') out.push(`<span class="chip">${esc(a.remote)}</span>`);
  if (a.contract && ['agency', 'temporary', 'freelance'].includes(a.contract)) out.push(`<span class="chip">${esc(a.contract === 'agency' ? 'via agency' : a.contract)}</span>`);
  if (a.car) out.push('<span class="chip nl">car needed</span>');
  if (a.lifting) out.push('<span class="chip">physical</span>');
  for (const sk of (a.skills || []).slice(0, 4)) out.push(`<span class="chip skill">${esc(sk)}</span>`);
  return out;
}

function filtered() {
  const q = $('#q').value.trim().toLowerCase();
  const track = $('#track').value, src = $('#source').value;
  const fEn = $('#fEnglish').checked, fNoNl = $('#fNoDutch').checked, showHidden = $('#fHidden').checked;
  let list = state.jobs.filter((j) => {
    if (state.tab === 'new' && !isNew(j)) return false;
    if (state.tab === 'active' && j.status !== 'active') return false;
    if (state.tab === 'gone' && j.status !== 'gone') return false;
    if (state.tab === 'starred' && !state.stars.has(j.id)) return false;
    if (!showHidden && state.hidden.has(j.id) && state.tab !== 'starred') return false;
    const h = facts(j);
    if (track && !(h.track === track || h.track === 'both' || (h.track === '?' && track === 'stepup'))) return false;
    if (src && j.source !== src) return false;
    if (fEn && !englishFriendly(h)) return false;
    if (fNoNl && h.dutch_required && !h.english_ok) return false;
    if (q && !(`${j.title} ${j.text} ${j.source_name}`.toLowerCase().includes(q))) return false;
    return true;
  });
  if ($('#sort').value === 'pay') {
    list = list.slice().sort((a, b) => (facts(b).pay_month_max || 0) - (facts(a).pay_month_max || 0));
  }
  return list;
}

function chips(j) {
  const h = facts(j);
  const out = [];
  if (isNew(j)) out.push('<span class="chip new">NEW</span>');
  if (j.status === 'gone') out.push(`<span class="chip gone">GONE ${esc(ago(j.gone_since))}</span>`);
  const pay = payLabel(h);
  if (pay) out.push(`<span class="chip pay">${esc(pay)}</span>`);
  // Claude read the ad: its facts instead of the guesses
  if (j.agent) return out.concat(agentChips(j.agent)).join('');
  if (h.english_ok) out.push('<span class="chip en">EN ok</span>');
  else if (h.posting_lang === 'en') out.push('<span class="chip en">ad in English</span>');
  if (h.dutch_required) out.push('<span class="chip nl">Dutch asked</span>');
  if (h.track === 'dev') out.push('<span class="chip">dev/IT</span>');
  if (h.shifts) out.push('<span class="chip">shifts</span>');
  if (h.heavy) out.push('<span class="chip">physical</span>');
  if (h.senior) out.push('<span class="chip">senior</span>');
  if (h.exp_years) out.push(`<span class="chip">${h.exp_years}+ yrs exp</span>`);
  if (h.edu && h.edu.length) out.push(`<span class="chip">${esc(h.edu.join('/').toUpperCase())}</span>`);
  return out.join('');
}

function render() {
  const list = filtered();
  const shown = list.slice(0, 300);
  $('#list').innerHTML = shown.map((j) => `
    <article class="card${state.hidden.has(j.id) ? ' hidden' : ''}" data-id="${esc(j.id)}">
      <h3><a href="${esc(safeUrl(j.url))}" target="_blank" rel="noopener noreferrer">${esc(j.title || '(no title)')}</a></h3>
      <div class="meta">${esc(j.source_name || j.source)} · first seen ${esc(ago(j.first_seen))}</div>
      ${j.agent && j.agent.summary ? `<p class="sum">${esc(j.agent.summary)}${j.agent.place ? ' · ' + esc(j.agent.place) : ''}</p>` : ''}
      <p class="snip">${esc((j.text || '').split('\n').filter((l) => l.trim() && l.trim() !== j.title).slice(0, 3).join('\n'))}</p>
      <div class="chips">${chips(j)}</div>
      <div class="cardbar">
        <button data-act="star">${state.stars.has(j.id) ? '★ Starred' : '☆ Star'}</button>
        <button data-act="hide">${state.hidden.has(j.id) ? 'Unhide' : 'Hide'}</button>
        ${j.detail ? '<button data-act="detail">Ad text</button>' : ''}
      </div>
    </article>`).join('');
  $('#empty').hidden = list.length > 0;
  $('#shown').textContent = `${list.length} shown${list.length > shown.length ? ' (first 300)' : ''}`;
  $('#cNew').textContent = state.jobs.filter(isNew).length;
  $('#cActive').textContent = state.jobs.filter((j) => j.status === 'active').length;
  $('#cGone').textContent = state.jobs.filter((j) => j.status === 'gone').length;
  $('#cStar').textContent = state.stars.size;
}

async function getJSON(path) {
  const r = await fetch(`${path}?t=${Date.now()}`, { cache: 'no-store' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

async function load() {
  try {
    const [jobs, health, latest] = await Promise.all([getJSON('data/jobs.json'), getJSON('data/health.json'), getJSON('data/latest.json')]);
    state.jobs = jobs.jobs || [];
    state.health = health;
    state.latest = latest;
  } catch (e) {
    $('#status').textContent = 'no data yet';
    $('#status').className = 'status warn';
    return;
  }
  const problems = state.health.problems || [];
  $('#status').textContent = `updated ${ago(state.latest.run_at)}`;
  $('#status').className = 'status' + (problems.length ? ' warn' : '');
  $('#problems').hidden = !problems.length;
  $('#problemsTitle').textContent = problems.length === 1 ? '1 source needs a look' : `${problems.length} sources need a look`;
  $('#problemsList').innerHTML = problems.map((p) => `<li>${esc(p)}</li>`).join('');

  const sources = Object.entries(state.health.sources || {});
  $('#source').innerHTML = '<option value="">All sources</option>' + sources
    .map(([id, s]) => `<option value="${esc(id)}">${esc(s.name || id)}</option>`).join('');
  $('#sourcesTable').innerHTML = sources.map(([id, s]) => {
    // "none" = the site itself says it has no openings right now: as fine as "ok"
    const cls = ['ok', 'none'].includes(s.status) ? 'st-ok' : ['fail', 'blocked', 'empty'].includes(s.status) ? 'st-bad' : 'st-warn';
    return `<tr><td><a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.name || id)}</a></td>
      <td class="${cls}">${esc(s.status === 'none' ? 'no openings' : s.status || '-')}</td><td>${esc(s.count ?? '')}</td><td class="small">${esc(s.message || '')}</td></tr>`;
  }).join('');
  render();
}

// --- card buttons ---
$('#list').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const cardEl = btn.closest('.card');
  const id = cardEl.dataset.id;
  const act = btn.dataset.act;
  if (act === 'star') {
    state.stars.has(id) ? state.stars.delete(id) : state.stars.add(id);
    store.set('stars', [...state.stars]);
    render();
  } else if (act === 'hide') {
    state.hidden.has(id) ? state.hidden.delete(id) : state.hidden.add(id);
    store.set('hidden', [...state.hidden]);
    render();
  } else if (act === 'detail') {
    const open = cardEl.querySelector('.detail');
    if (open) { open.remove(); return; }
    const box = document.createElement('div');
    box.className = 'detail';
    box.textContent = 'Loading…';
    cardEl.appendChild(box);
    try {
      const r = await fetch(`data/details/${encodeURIComponent(id)}.txt?t=${Date.now()}`);
      box.textContent = r.ok ? await r.text() : 'Ad text not saved.';
    } catch (err) { box.textContent = 'Could not load the ad text.'; }
  }
});

// --- tabs and filters ---
document.querySelectorAll('.tab').forEach((t) => t.addEventListener('click', () => {
  document.querySelectorAll('.tab').forEach((x) => x.classList.toggle('on', x === t));
  state.tab = t.dataset.tab;
  const map = state.tab === 'map';
  $('.filters').hidden = map;
  $('#list').hidden = map;
  $('#overview').hidden = !map;
  if (map) { $('#empty').hidden = true; openOverview(); } else render();
}));

// --- map & charts: overview.js draws them from data/overview.json, loaded the first time the tab opens
let overviewOpen = false;
async function openOverview() {
  if (overviewOpen) return;
  overviewOpen = true;
  const box = $('#overview');
  box.textContent = 'Loading the map…';
  try {
    if (!window.JobOverview) {
      await new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = 'overview.js?v=3';
        s.onload = resolve;
        s.onerror = () => reject(new Error('overview.js did not load'));
        document.head.append(s);
      });
    }
    const data = await getJSON('data/overview.json');
    window.JobOverview.mount(box, data, { storageKey: 'jr.overview' });
  } catch (e) {
    overviewOpen = false;
    box.textContent = /404/.test(e.message)
      ? 'The map appears after the next search (the radar has to write it once).'
      : `The map could not load: ${e.message}`;
  }
}
['#q', '#track', '#source', '#sort', '#fEnglish', '#fNoDutch', '#fHidden'].forEach((s) => $(s).addEventListener('input', () => {
  if (s !== '#q') store.set('f' + s.slice(1), $(s).type === 'checkbox' ? $(s).checked : $(s).value);
  render();
}));
['#track', '#sort'].forEach((s) => { const v = store.get('f' + s.slice(1), null); if (v !== null) $(s).value = v; });
['#fEnglish', '#fNoDutch'].forEach((s) => { $(s).checked = !!store.get('f' + s.slice(1), false); });
$('#markSeen').addEventListener('click', () => {
  state.seenUpTo = new Date().toISOString();
  store.set('seenUpTo', state.seenUpTo);
  render();
});

// --- Search now: start the GitHub Actions workflow ---
const WORKFLOW = 'scrape.yml';
function setRunState(text) { $('#runState').hidden = !text; $('#runState').textContent = text || ''; }

async function gh(path, opts = {}) {
  const token = store.get('token', '');
  const headers = { Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', ...(opts.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.body) headers['Content-Type'] = 'application/json';
  return fetch(`https://api.github.com/repos/${repoSlug()}${path}`, { ...opts, headers });
}

async function searchNow() {
  if (!repoSlug()) { openSettings(); return; }
  if (!store.get('token', '')) {
    // no token on this phone: open GitHub's own "Run workflow" page instead
    window.open($('#actionsLink').href, '_blank');
    setRunState('No token saved: use "Run workflow" on the GitHub page (or add a token in ⚙).');
    return;
  }
  $('#searchNow').disabled = true;
  const startedAt = new Date(Date.now() - 60e3).toISOString();
  const r = await gh(`/actions/workflows/${WORKFLOW}/dispatches`, { method: 'POST', body: JSON.stringify({ ref: 'main' }) });
  if (r.status !== 204) {
    setRunState(`GitHub said ${r.status}. Token missing "Actions: write", expired, or wrong repo?`);
    $('#searchNow').disabled = false;
    return;
  }
  setRunState('Started. A run takes about 15–25 minutes; you can close this page.');
  pollRun(startedAt);
}

async function pollRun(startedAt, tries = 0) {
  if (tries > 120) { $('#searchNow').disabled = false; return; }
  try {
    const r = await gh(`/actions/workflows/${WORKFLOW}/runs?per_page=1&event=workflow_dispatch`);
    const run = ((await r.json()).workflow_runs || [])[0];
    if (run && run.created_at >= startedAt) {
      if (run.status !== 'completed') {
        setRunState(`Search ${run.status.replace('_', ' ')}… (${ago(run.created_at).replace(' ago', '')} so far)`);
      } else if (run.conclusion === 'success') {
        setRunState('Search finished. Waiting for the page to update…');
        return waitForData(state.latest.run_at, 0);
      } else {
        setRunState(`Search ended: ${run.conclusion}. Open GitHub for the log.`);
        $('#searchNow').disabled = false;
        return;
      }
    }
  } catch (e) { /* network hiccup, try again */ }
  setTimeout(() => pollRun(startedAt, tries + 1), 20000);
}

async function waitForData(prevRun, tries) {
  try {
    const latest = await getJSON('data/latest.json');
    if (latest.run_at !== prevRun) {
      await load();
      setRunState(`Updated: ${latest.counts.new} new, ${latest.counts.gone} gone.`);
      $('#searchNow').disabled = false;
      return;
    }
  } catch (e) { /* not deployed yet */ }
  if (tries > 20) { setRunState('Finished, but the page has not refreshed yet. Pull to reload in a minute.'); $('#searchNow').disabled = false; return; }
  setTimeout(() => waitForData(prevRun, tries + 1), 20000);
}

// --- settings ---
function openSettings() {
  $('#token').value = store.get('token', '');
  $('#repo').value = store.get('repo', '');
  $('#settings').showModal();
}
$('#settingsBtn').addEventListener('click', openSettings);
$('#settings').addEventListener('close', () => {
  const v = $('#settings').returnValue;
  if (v === 'save') {
    store.set('token', $('#token').value.trim());
    store.set('repo', $('#repo').value.trim());
    updateLinks();
  } else if (v === 'clear') {
    store.set('token', '');
  }
});
$('#searchNow').addEventListener('click', searchNow);

function updateLinks() {
  const slug = repoSlug();
  $('#actionsLink').href = slug ? `https://github.com/${slug}/actions/workflows/${WORKFLOW}` : 'https://github.com';
}

updateLinks();
load();
