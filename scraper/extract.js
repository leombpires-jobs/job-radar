// Collects job links from a rendered results page.
// Same code runs in Playwright (scraper) and in a normal browser console (for checking a source by hand).
// args: { include: [regex strings], exclude: [regex strings] }
(args) => {
  const inc = (args.include || []).map(s => new RegExp(s, 'i'));
  const exc = (args.exclude || []).map(s => new RegExp(s, 'i'));
  const isJob = (href) => (!inc.length || inc.some(r => r.test(href))) && !exc.some(r => r.test(href));
  const clean = (h) => { try { const u = new URL(h, location.href); u.hash = ''; return u.href; } catch (e) { return null; } };
  const out = new Map();
  for (const a of document.querySelectorAll('a[href]')) {
    const href = clean(a.getAttribute('href'));
    if (!href || !isJob(href)) continue;
    // walk up to the card that holds the job's details, but stop before a box
    // that also holds another job (that would be the whole list)
    let card = a, text = (a.innerText || '').trim();
    for (let i = 0; i < 7 && card.parentElement; i++) {
      const p = card.parentElement;
      const t = (p.innerText || '').trim();
      if (t.length > 1500) break;
      let other = false;
      for (const b of p.querySelectorAll('a[href]')) {
        const h = clean(b.getAttribute('href'));
        if (h && h !== href && isJob(h)) { other = true; break; }
      }
      if (other) break;
      card = p; text = t;
      if (t.length > 120 && /\d/.test(t)) break;
    }
    // the card's own heading is the most reliable title (first lines are often badges like "Technisch" or "Nieuw")
    let heading = '';
    for (const h of card.querySelectorAll('h1, h2, h3, h4, h5, [role=heading]')) {
      const t = (h.innerText || '').trim().split('\n')[0];
      if (t.length > 3) { heading = t; break; }
    }
    const title = (heading || (a.innerText || '').trim().split('\n')[0] || text.split('\n')[0] || '').slice(0, 160);
    const prev = out.get(href);
    if (!prev || text.length > prev.text.length) {
      out.set(href, { url: href, title, text: text.replace(/\s+\n/g, '\n').replace(/[ \t]+/g, ' ').slice(0, 600) });
    }
  }
  return [...out.values()];
}
