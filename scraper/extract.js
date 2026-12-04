// Collects job links from a rendered results page.
// Same code runs in Playwright (scraper) and in a normal browser console (for checking a source by hand).
// args: { include: [regex strings], exclude: [regex strings] }
(args) => {
  const inc = (args.include || []).map(s => new RegExp(s, 'i'));
  const exc = (args.exclude || []).map(s => new RegExp(s, 'i'));
  const isJob = (href) => (!inc.length || inc.some(r => r.test(href))) && !exc.some(r => r.test(href));
  const clean = (h) => { try { const u = new URL(h, location.href); u.hash = ''; return u.href; } catch (e) { return null; } };
  const firstLine = (el) => ((el && el.innerText) || '').trim().split('\n')[0].trim();
  const norm = (s) => (s || '').toLowerCase().replace(/\s+/g, ' ').trim();
  // "job-title", "card__title", "vgj-card-title": a title box on cards without h1-h5
  // (but not a subtitle, the company line or the page's/section's own title)
  const NOT_TITLE = /sub-?title|company|employer|organi[sz]|location|date|meta|section|page|site|modal|filter|nav|menu/i;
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
    // the title: first lines are often badges ("Technisch", "Nieuw") and the link can be a button
    // ("View & apply"), so look at the card's headings and title boxes. One that the job's own link
    // repeats (its text, title= or aria-label=) is the surest; then a heading; then a title box;
    // then the first link to the job with real text (buttons usually come after the title)
    const links = [card, ...card.querySelectorAll('a[href]')].filter(b => b.matches('a[href]') && clean(b.getAttribute('href')) === href);
    const said = links.flatMap(b => [b.innerText, b.getAttribute('title'), b.getAttribute('aria-label')]).map(norm).filter(Boolean);
    const seen = [];
    for (const h of card.querySelectorAll('h1, h2, h3, h4, h5, [role=heading], [class*="title" i]')) {
      const head = h.matches('h1, h2, h3, h4, h5, [role=heading]');
      if (!head && NOT_TITLE.test(h.getAttribute('class') || '')) continue;
      const t = firstLine(h);
      if (t.length > 3) seen.push({ t, head });
    }
    const sure = seen.find(c => said.some(s => s.includes(norm(c.t))));
    const title = ((sure || seen.find(c => c.head) || seen[0] || {}).t || links.map(firstLine).find(t => t.length > 3)
                   || text.split('\n')[0] || '').slice(0, 160);
    const item = { url: href, title, text: text.replace(/\s+\n/g, '\n').replace(/[ \t]+/g, ' ').slice(0, 600), sure: !!sure, n: text.length };
    // a job shown twice (a "new this week" teaser and its card in the list, or a title link and a button):
    // keep the card whose title the link repeats, then the one with more text
    const prev = out.get(href);
    if (!prev || (item.sure && !prev.sure) || (item.sure === prev.sure && item.n > prev.n)) out.set(href, item);
  }
  return [...out.values()].map(({ url, title, text }) => ({ url, title, text }));
}
