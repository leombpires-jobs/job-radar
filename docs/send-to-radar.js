/* Send to radar: reads Olympia's job list in my own browser and hands it to the job radar page.
   Used as a bookmark (bookmark.html turns this file into one). Runs only when I tap it.
   Rules for this file: statements end with ; and only block comments - the bookmark is one line. */
(async () => {
  const RADAR = 'https://leombpires-jobs.github.io/job-radar/';
  const SITES = {
    'www.olympia.nl': {
      source: 'olympia',
      /* same search as the radar: 50 km around Zwolle, 10 jobs a page */
      list: (p) => '/zoeken?lat=52.5167747&lon=6.083021899999999&range=50&loc=Zwolle&page=' + p,
      job: /^\/vacature\/[^/]+\/?$/,
      max: 45
    }
  };
  const site = SITES[location.host];
  if (!site) {
    alert('Job radar: open www.olympia.nl first, then tap "Send to radar" again.');
    return;
  }
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;z-index:2147483647;top:12px;left:12px;right:12px;padding:14px 16px;' +
    'background:#0f172a;color:#fff;font:600 16px/1.4 system-ui,sans-serif;border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.35)';
  document.body.appendChild(box);
  const say = (t) => { box.textContent = 'Job radar: ' + t; };
  const norm = (h) => { try { const u = new URL(h, location.href); u.hash = ''; u.search = ''; return u; } catch (e) { return null; } };
  const isJob = (u) => !!u && u.host === location.host && site.job.test(u.pathname);
  const clean = (t) => (t || '').replace(/\s+/g, ' ').trim();
  const items = new Map();
  let page = 1;
  let complete = false;
  for (; page <= site.max; page++) {
    say('reading page ' + page + ' (' + items.size + ' jobs so far)...');
    let html = '';
    try {
      const r = await fetch(site.list(page), { credentials: 'include' });
      if (!r.ok) { break; }
      html = await r.text();
    } catch (e) { break; }
    const doc = new DOMParser().parseFromString(html, 'text/html');
    let added = 0;
    for (const a of doc.querySelectorAll('a[href]')) {
      const u = norm(a.getAttribute('href'));
      if (!isJob(u) || items.has(u.href)) { continue; }
      /* walk up to the job's card, stop before a box that holds another job */
      let card = a;
      for (let i = 0; i < 7 && card.parentElement; i++) {
        const up = card.parentElement;
        if (clean(up.textContent).length > 1500) { break; }
        let other = false;
        for (const b of up.querySelectorAll('a[href]')) {
          const v = norm(b.getAttribute('href'));
          if (isJob(v) && v.href !== u.href) { other = true; break; }
        }
        if (other) { break; }
        card = up;
      }
      const head = card.querySelector('h1, h2, h3, h4');
      items.set(u.href, {
        url: u.href,
        title: clean((head && head.textContent) || a.textContent).slice(0, 160),
        text: clean(card.textContent).slice(0, 400)
      });
      added++;
    }
    if (!added) { complete = true; break; }
    await new Promise((r) => setTimeout(r, 400));
  }
  if (!items.size) {
    say('no jobs found. If Olympia shows a check page, open its search once by hand, then tap again.');
    return;
  }
  say(items.size + ' jobs read, opening your radar...');
  const json = JSON.stringify({
    v: 1, source: site.source, host: location.host, complete: complete, pages: page - 1,
    collected_at: new Date().toISOString(), items: [...items.values()]
  });
  const gz = await new Response(new Blob([json]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer();
  const bytes = new Uint8Array(gz);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) { bin += String.fromCharCode(bytes[i]); }
  const b64 = btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  /* ?t= makes the browser load a fresh radar page instead of a cached one */
  location.href = RADAR + '?t=' + Date.now() + '#import=' + b64;
})();
