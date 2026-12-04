// Job radar overview: a map of the Netherlands, counts per field and level, pay ranges and the jobs that
// appear and disappear each day, all from data/overview.json, with field/level filters that apply live.
// The same file runs on the phone page (docs/index.html) and inside the desktop app (desktop/build.py inlines it).
// Outline of the Netherlands: Natural Earth (public domain) via world-atlas, projected
// x = (lon - 3.2) * cos(52.2deg) * 100, y = (53.7 - lat) * 100.
(function () {
  'use strict';
  const NL_PATH = 'M244.8 45.5L245.1 48.4L245.1 49.9L244.8 51.4L244.4 53.3L243.5 55.5L243.5 56.2L243.5 57.3L243.7 58.0L244.2 59.5L244.8 66.6L244.6 70.2L244.2 73.4L242.9 76.8L237.8 84.5L237.3 85.9L236.7 87.6L236.2 90.9L235.6 101.8L235.1 105.3L234.0 107.3L231.8 106.6L230.9 106.3L227.8 106.8L224.8 105.8L218.8 106.0L216.8 106.5L215.7 107.3L214.6 108.2L215.0 109.2L215.0 110.0L214.8 110.9L214.8 111.7L215.3 112.4L217.3 114.1L213.7 115.8L212.8 115.8L213.5 117.5L213.7 119.1L213.9 121.0L214.2 122.5L215.5 123.9L217.0 124.7L221.9 125.4L225.0 126.6L226.7 126.7L228.5 126.7L229.8 126.2L230.5 125.7L230.9 125.1L234.9 131.0L235.8 133.5L235.3 137.2L234.0 139.9L233.6 141.4L233.6 143.3L234.2 145.5L234.5 146.2L234.5 147.0L231.8 148.5L231.2 149.4L229.6 151.7L228.5 152.7L225.9 153.9L224.8 155.3L223.2 158.0L222.6 158.7L218.8 159.2L217.5 159.7L216.6 160.9L216.2 161.4L215.7 162.7L215.3 163.2L214.4 163.7L213.3 163.9L212.8 165.1L213.1 166.6L213.9 167.3L215.3 167.6L219.2 169.8L220.8 171.5L221.2 172.0L221.4 172.7L221.2 174.0L220.6 174.4L220.1 174.9L218.6 177.4L217.3 179.1L215.5 180.1L210.2 180.3L204.0 182.3L200.9 184.7L200.0 185.2L198.7 185.2L194.7 184.0L195.4 186.2L195.0 187.2L192.8 187.9L192.5 186.3L191.7 185.7L189.2 185.3L188.4 183.8L187.9 183.3L187.2 183.3L185.5 183.8L183.3 182.8L181.3 181.3L179.3 180.3L177.3 181.5L178.0 182.1L180.4 184.5L181.3 185.8L180.2 185.5L178.6 185.2L176.7 184.7L174.2 185.3L173.3 185.8L172.0 186.7L170.9 187.2L168.5 187.7L167.4 188.4L167.2 189.4L168.5 190.4L169.4 192.4L169.4 194.3L168.3 195.3L167.8 196.8L168.5 197.0L170.3 197.0L170.9 197.3L172.5 198.3L172.9 199.0L172.2 201.9L173.6 203.7L177.8 205.6L176.9 207.8L176.7 209.1L176.9 210.5L181.1 216.2L183.5 219.1L183.9 222.3L184.2 224.2L183.9 226.2L183.5 228.2L183.5 230.1L184.4 231.3L183.9 232.1L183.7 234.3L183.5 235.5L182.8 236.5L181.3 237.5L180.6 238.2L177.5 244.1L176.2 245.8L175.6 246.8L175.1 248.8L174.9 251.0L175.3 252.9L176.9 253.7L179.7 251.5L181.3 252.0L179.3 253.6L180.6 254.7L179.7 256.1L176.2 257.9L170.5 262.5L169.8 263.5L168.5 266.1L167.8 266.9L166.7 267.1L165.8 266.2L165.2 265.2L164.3 264.9L162.5 265.7L163.0 268.1L163.9 270.9L163.9 273.5L164.7 273.3L166.3 272.5L167.2 272.3L168.1 272.3L169.6 273.0L171.8 272.6L171.6 274.0L171.4 274.8L171.4 276.2L171.6 277.0L172.0 277.5L173.6 278.5L175.6 279.2L175.1 280.2L174.9 280.9L175.6 282.9L175.6 283.8L175.1 284.8L174.4 285.6L173.1 285.5L172.2 286.0L171.6 287.0L171.8 287.8L171.8 288.7L171.6 289.9L170.7 290.7L169.6 290.5L170.0 291.9L170.5 292.7L171.1 293.1L171.4 293.7L171.4 294.9L170.0 295.3L165.6 295.1L165.0 294.9L164.3 294.6L159.0 294.8L158.3 294.2L157.0 292.9L156.4 292.7L155.3 294.1L154.4 294.8L153.7 294.6L152.6 293.9L153.0 291.5L153.3 290.4L152.4 290.2L151.1 289.5L149.5 288.5L148.6 287.0L148.4 284.8L152.8 279.6L153.5 279.4L154.4 279.1L155.5 277.5L156.4 275.3L157.2 274.0L156.6 273.6L155.9 273.6L154.6 274.0L157.0 270.1L157.9 267.6L157.2 266.6L157.2 265.2L157.7 264.2L158.8 264.5L159.2 263.9L159.7 263.2L160.1 261.8L159.9 261.0L159.7 260.3L160.3 260.5L161.0 260.3L161.7 260.0L160.8 258.1L161.0 256.9L161.9 256.1L161.2 254.4L160.1 254.2L158.1 254.7L157.5 254.1L156.1 252.2L155.0 251.7L154.4 251.5L151.7 252.0L150.6 252.0L150.0 251.5L149.5 250.9L148.6 250.3L145.1 249.2L144.2 248.3L143.6 245.8L143.1 243.8L142.0 242.2L140.5 241.4L139.1 241.2L138.0 241.7L135.4 243.6L134.1 244.1L127.0 243.8L125.0 244.3L123.5 244.1L123.5 240.6L122.4 239.2L121.3 239.0L118.8 239.2L118.0 238.7L117.5 238.0L116.9 235.8L116.6 235.0L114.4 232.6L114.2 231.6L114.4 229.4L115.1 227.9L115.3 226.2L114.0 223.8L112.2 222.5L111.1 222.5L110.7 223.2L110.5 224.2L110.0 225.4L109.1 226.9L107.6 228.9L106.0 230.4L104.7 230.8L102.5 229.7L101.4 229.4L97.0 229.2L95.7 228.7L96.1 227.4L96.8 227.4L99.4 228.6L99.0 226.9L99.2 225.4L99.6 224.0L99.4 222.5L99.0 221.6L97.9 221.0L96.8 220.5L95.9 220.5L93.9 221.5L89.1 227.4L88.4 227.9L87.7 228.2L86.6 228.2L84.6 227.7L82.9 228.1L82.2 228.1L80.9 227.2L81.1 226.2L81.6 224.8L81.8 223.2L81.1 222.5L80.5 222.3L78.7 222.5L75.4 223.8L72.1 225.7L73.0 226.5L72.7 227.2L72.3 228.1L72.3 229.1L72.7 229.9L74.3 231.6L74.5 232.6L74.3 234.3L73.2 235.0L70.3 234.8L69.0 234.3L66.8 233.1L65.0 233.1L64.3 231.6L64.1 230.4L64.1 229.4L64.1 228.6L63.5 228.1L62.8 229.1L61.3 229.4L55.7 229.2L54.6 228.9L53.3 228.1L50.0 225.2L48.9 224.7L46.5 224.3L45.6 225.0L43.8 228.4L42.9 229.6L42.1 230.1L39.9 230.3L39.2 230.8L38.5 230.9L37.9 230.6L36.1 228.7L32.4 226.9L29.9 224.5L29.0 224.5L26.6 225.4L25.1 225.5L21.8 224.7L20.7 224.0L19.6 222.7L18.9 221.1L18.0 220.0L16.0 218.1L15.4 217.1L15.1 215.4L15.8 214.5L22.0 210.5L38.5 208.8L39.9 209.0L40.7 209.5L41.8 210.3L42.7 211.7L43.2 213.0L41.6 214.0L41.2 215.1L47.1 215.7L50.0 216.9L52.4 219.1L53.3 220.8L54.6 224.2L55.5 225.4L56.8 225.9L60.2 225.4L61.3 226.0L62.6 225.7L64.6 225.7L65.2 225.5L66.3 225.2L67.2 223.0L66.8 220.8L65.4 219.1L63.7 218.1L61.0 217.6L58.4 216.6L57.5 216.4L55.5 216.6L54.6 216.6L53.1 215.6L48.2 211.0L51.5 209.3L53.1 209.0L58.6 209.1L60.4 209.7L61.7 211.0L61.5 209.1L60.6 208.3L57.9 208.1L57.3 208.0L56.8 207.5L56.2 207.0L56.0 206.1L55.7 204.9L55.7 203.7L56.0 202.9L56.8 202.1L57.7 201.5L59.9 201.4L59.3 200.7L57.7 199.7L53.3 198.3L52.4 197.0L52.2 193.6L51.1 191.6L49.6 190.2L47.8 189.1L46.7 189.9L45.1 190.4L43.6 190.4L42.5 190.7L41.8 191.2L41.2 191.2L40.5 188.4L42.3 187.2L46.3 186.0L46.7 185.3L48.0 185.2L50.0 185.7L51.8 186.5L52.4 186.5L53.1 186.3L53.8 185.7L53.3 184.7L51.8 182.5L51.1 181.8L50.9 181.1L50.9 180.4L51.3 179.8L51.8 179.1L51.5 177.6L50.2 173.7L49.6 172.0L50.0 171.2L50.4 170.6L53.3 171.2L55.7 170.8L57.7 169.5L66.6 158.7L74.1 147.7L80.2 136.4L84.0 125.4L84.4 122.7L84.4 121.8L85.5 119.3L88.2 99.9L89.3 95.0L89.5 93.5L90.2 90.3L92.6 83.7L93.3 80.5L93.3 78.6L93.5 76.1L93.9 74.1L94.8 73.2L98.5 73.9L99.2 73.2L99.6 74.1L98.5 77.1L100.1 78.8L102.5 79.6L104.9 79.5L106.5 78.6L108.9 76.4L110.2 75.9L112.7 75.6L115.1 74.6L127.5 63.8L128.3 62.6L129.4 61.7L132.3 61.1L133.6 60.2L134.7 57.8L136.5 50.9L137.8 47.9L139.8 45.5L141.1 44.3L143.6 43.3L144.4 42.1L145.5 40.8L146.6 39.8L147.8 39.3L150.8 38.8L152.8 36.9L162.8 33.2L165.0 31.5L166.3 31.5L170.5 29.3L176.4 29.1L183.1 29.0L188.4 28.8L189.0 29.0L190.1 29.8L190.8 30.2L192.8 28.8L201.8 26.1L216.4 23.9L222.3 24.9L223.7 25.4L224.8 26.6L226.7 34.9L228.5 36.1L229.4 36.9L229.8 37.4L231.6 38.1L234.0 39.4L235.1 39.1L235.8 39.6L236.5 39.8L237.1 39.6L237.8 39.1L238.2 39.8L237.6 40.1L237.3 40.8L237.8 41.6L237.8 43.3L239.8 44.3L244.2 45.5L244.8 45.5ZM9.2 232.4L19.1 229.2L20.0 228.4L20.9 228.4L24.8 230.9L30.8 232.6L32.8 234.5L34.1 235.0L36.5 235.0L38.8 235.7L40.3 235.5L46.3 232.8L47.1 231.8L47.6 229.9L48.0 228.9L49.3 229.1L50.9 229.6L51.8 230.1L52.2 230.8L52.9 232.3L53.3 233.0L54.0 233.1L55.5 233.5L56.2 234.0L58.6 234.3L59.7 232.6L61.3 232.4L62.6 233.1L62.1 236.0L61.7 237.0L59.3 240.4L56.4 242.7L48.7 246.6L46.0 249.0L44.5 249.3L37.2 249.5L36.5 249.2L35.7 248.0L35.4 247.0L35.7 245.8L35.2 244.6L34.1 243.8L26.6 241.2L25.1 240.9L23.5 241.1L21.1 241.6L20.2 241.7L19.3 241.9L18.7 242.6L18.5 243.8L18.7 244.9L18.5 246.0L15.6 246.5L13.6 246.1L12.3 245.4L10.3 243.6L9.4 241.1L9.4 238.9L9.6 236.3L9.2 232.4ZM51.3 201.4L53.8 202.2L55.1 202.9L55.1 204.6L54.4 205.6L53.5 206.3L52.4 206.8L47.6 207.6L46.7 207.6L44.3 206.8L42.9 205.8L42.5 204.4L42.1 203.2L41.0 202.4L38.8 201.4L37.9 200.5L37.4 200.0L36.5 200.0L35.0 201.9L31.9 202.4L30.6 201.9L29.9 200.7L29.9 197.5L32.1 196.0L37.4 195.3L38.8 195.3L39.4 195.6L45.4 195.8L46.7 196.1L47.6 197.0L50.0 199.9L50.7 200.9L51.3 201.4ZM103.8 58.9L103.8 59.5L104.9 59.5L104.5 60.9L103.8 62.4L102.1 64.9L99.2 67.3L97.9 70.0L95.7 70.5L93.5 69.7L92.4 67.1L92.8 64.6L93.9 61.6L95.5 59.2L98.3 56.7L99.9 53.6L101.4 51.3L103.4 51.3L103.6 51.9L103.6 53.0L104.3 54.8L104.7 56.5L104.7 58.2L103.8 58.9ZM103.0 47.9L105.4 44.7L109.6 41.0L113.8 38.6L116.6 39.1L116.6 39.8L115.1 39.8L114.4 40.1L112.7 40.8L107.8 45.5L106.5 47.4L104.7 48.7L103.0 47.9ZM136.3 26.9L137.2 26.3L146.2 24.6L144.7 26.6L143.1 27.1L139.4 27.3L139.8 28.3L139.1 29.1L136.5 29.3L133.8 30.5L131.6 31.0L123.0 34.7L121.3 34.7L120.6 33.2L121.3 31.5L124.6 30.3L125.7 29.3L127.0 29.3L135.2 27.8L136.3 26.9ZM151.7 23.2L166.3 22.6L168.9 23.9L162.8 25.3L156.4 25.3L154.8 25.6L151.9 26.9L150.4 26.6L149.3 25.1L149.7 23.7L150.6 22.9L151.7 23.2ZM184.6 19.2L190.6 18.5L192.3 19.2L192.3 19.9L191.4 19.9L181.1 23.1L179.7 24.6L179.3 23.7L179.7 23.2L179.1 21.9L180.6 20.5L183.1 19.5L184.6 19.2ZM198.7 14.3L199.6 14.1L202.9 15.6L202.3 16.0L199.8 15.6L198.7 15.0L198.7 14.3Z';
  const K = Math.cos(52.2 * Math.PI / 180);
  const proj = (lon, lat) => [(lon - 3.2) * K * 100, (53.7 - lat) * 100];
  const KM = 100 / 111.2;                       // map units per km
  const ZWOLLE = proj(6.083, 52.5168);
  const REMOTE_AT = [24, 52];                   // where the "remote" bubble sits: in the North Sea, off the map
  const GROUPS = [
    { id: 'dev', label: 'Software, data & IT', slot: 1 },
    { id: 'stepup', label: 'Step-up jobs', slot: 2 },
    { id: 'trainee', label: 'IT traineeships', slot: 3 },
  ];
  const groupOf = (f) => (f.id === 'trainee' ? 'trainee' : f.track === 'dev' ? 'dev' : 'stepup');
  const DAY = 86400000;
  // the job table's columns, sortable; a job without the value (no pay, no level, no place) always goes last
  const LEVEL_RANK = { intern: 0, trainee: 1, junior: 2, open: 2.5, medior: 3, senior: 4 };
  const SORT_KEYS = ['title', 'field', 'level', 'where', 'source', 'date', 'pay'];

  // Colours: three validated slots (colour-blind safe as a set, light and dark), always the same
  // colour for the same group whatever the filters show.
  const CSS = `
.ov{--ov-surface:#ffffff;--ov-land:#eef1ef;--ov-land-edge:#cfd6d2;--ov-text:#191919;--ov-text-2:#5d6662;--ov-grid:#e3e7e5;
  --ov-s1:#257de0;--ov-s2:#f47230;--ov-s3:#00b894;--ov-focus:#257de0;color-scheme:light;
  color:var(--ov-text);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;position:relative}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .ov{color-scheme:dark;--ov-surface:#191919;--ov-land:#26302c;
  --ov-land-edge:#3a4641;--ov-text:#efefef;--ov-text-2:#a3aca8;--ov-grid:#2f3834;--ov-s1:#338ced;--ov-s2:#e76624;--ov-s3:#00a888;--ov-focus:#338ced}}
:root[data-theme="dark"] .ov{color-scheme:dark;--ov-surface:#191919;--ov-land:#26302c;--ov-land-edge:#3a4641;--ov-text:#efefef;
  --ov-text-2:#a3aca8;--ov-grid:#2f3834;--ov-s1:#338ced;--ov-s2:#e76624;--ov-s3:#00a888;--ov-focus:#338ced}
.ov *{box-sizing:border-box;min-width:0}
.ov h3{font-size:15px;margin:0 0 8px;font-weight:700}
.ov .ov-sum{font-size:16px;margin:0 0 10px}
.ov .ov-sum b{font-size:20px}
.ov .ov-filters{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:flex-start;margin-bottom:12px}
.ov fieldset{border:1px solid var(--ov-grid);border-radius:10px;padding:8px 10px 6px;margin:0;background:var(--ov-surface);flex:1 1 300px}
.ov legend{font-weight:700;padding:0 4px}
.ov .ov-group{margin:2px 0 6px}
.ov .ov-group-head{display:flex;align-items:center;gap:6px;font-weight:600;font-size:13px;color:var(--ov-text-2);margin:4px 0 2px}
.ov .ov-group-head button{margin-left:auto}
.ov .ov-checks{display:flex;flex-wrap:wrap;gap:2px 10px}
.ov label.ov-c{display:inline-flex;align-items:center;gap:6px;min-height:32px;font-size:13px;cursor:pointer}
.ov label.ov-c input{flex:none;width:18px;height:18px;margin:0;accent-color:var(--ov-focus)}
.ov label.ov-c .n{color:var(--ov-text-2);font-variant-numeric:tabular-nums}
.ov .ov-key{display:inline-block;width:10px;height:10px;border-radius:50%;flex:none}
.ov .ov-btn{font:inherit;font-size:13px;min-height:32px;padding:0 10px;border-radius:999px;border:1px solid var(--ov-grid);
  background:transparent;color:var(--ov-text);cursor:pointer}
.ov .ov-btn[aria-pressed="true"]{background:var(--ov-text);color:var(--ov-surface);border-color:var(--ov-text)}
.ov .ov-btn:focus-visible,.ov input:focus-visible,.ov a:focus-visible{outline:2px solid var(--ov-focus);outline-offset:2px}
.ov .ov-legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;margin:4px 0 8px}
.ov .ov-legend span{display:inline-flex;align-items:center;gap:6px}
.ov{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);column-gap:14px;align-items:start;
  grid-template-areas:"sum sum" "filters filters" "legend legend" "map side" "time time" "pay pay" "list list"}
.ov .ov-sum{grid-area:sum}.ov .ov-filters{grid-area:filters}.ov .ov-legend{grid-area:legend}.ov .ov-map{grid-area:map}
.ov .ov-side{grid-area:side}.ov .ov-time{grid-area:time}.ov .ov-pay{grid-area:pay}.ov .ov-list{grid-area:list}
.ov .ov-card{background:var(--ov-surface);border:1px solid var(--ov-grid);border-radius:12px;padding:12px;margin-bottom:14px;position:relative}
.ov .ov-map svg{display:block;width:100%;height:auto;max-height:640px;touch-action:manipulation}
.ov .ov-note{font-size:12px;color:var(--ov-text-2);margin:6px 0 0}
.ov .ov-chip{display:inline-flex;align-items:center;gap:6px;font-size:13px;border-radius:999px;padding:2px 4px 2px 10px;
  background:var(--ov-grid);margin:0 0 8px}
.ov .ov-rows{display:grid;gap:3px}
.ov .ov-row{display:grid;grid-template-columns:minmax(0,13em) minmax(0,1fr) auto;gap:8px;align-items:center;font-size:13px;
  min-height:26px;cursor:default}
.ov .ov-row .lab{line-height:1.2}
.ov .ov-row .val{font-variant-numeric:tabular-nums;color:var(--ov-text-2);white-space:nowrap;text-align:right}
.ov .ov-track{position:relative;height:14px}
.ov .ov-bar{position:absolute;top:0;bottom:0;left:0;border-radius:0 4px 4px 0;min-width:2px}
.ov .ov-range{position:absolute;top:3px;bottom:3px;border-radius:4px;opacity:.35}
.ov .ov-mid{position:absolute;top:0;bottom:0;width:4px;margin-left:-2px;border-radius:2px}
.ov .ov-time svg{display:block;max-width:100%;height:190px}
.ov table{width:100%;border-collapse:collapse;font-size:13px}
.ov th{text-align:left;font-weight:600;color:var(--ov-text-2);border-bottom:1px solid var(--ov-grid);padding:6px 6px 6px 0}
.ov th button.ov-sort{font:inherit;font-weight:600;color:inherit;background:none;border:0;padding:4px 0;cursor:pointer;display:inline-flex;gap:4px;
  align-items:center;text-align:left}
.ov th[aria-sort="ascending"],.ov th[aria-sort="descending"]{color:var(--ov-text)}
.ov th .ov-arrow{font-size:10px;min-width:10px}
.ov td.num,.ov th.num{text-align:right}.ov th.num button.ov-sort{margin-left:auto}
.ov .ov-sortbar{display:none;gap:8px;align-items:center;margin:0 0 8px;font-size:13px;flex-wrap:wrap}
.ov .ov-sortbar select{font:inherit;font-size:13px;min-height:32px;border-radius:8px;border:1px solid var(--ov-grid);background:var(--ov-surface);
  color:var(--ov-text);padding:0 8px}
.ov td{border-bottom:1px solid var(--ov-grid);padding:7px 6px 7px 0;vertical-align:top}
.ov td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.ov td a{color:inherit;font-weight:600}
.ov .ov-checked{color:var(--ov-text-2);font-size:12px}
.ov .ov-more{margin-top:10px}
.ov .ov-tip{position:absolute;pointer-events:none;background:var(--ov-surface);color:var(--ov-text);border:1px solid var(--ov-grid);
  border-radius:8px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.18);max-width:240px;z-index:5}
.ov .ov-tip b{font-size:14px}
.ov .ov-tip .k{display:inline-block;width:12px;height:2px;margin-right:6px;vertical-align:middle}
@media (max-width:760px){.ov{grid-template-columns:minmax(0,1fr);grid-template-areas:"sum" "legend" "map" "filters" "side" "time" "pay" "list"}
  .ov .ov-row{grid-template-columns:minmax(0,9em) minmax(0,1fr) auto}}
@media (max-width:600px){.ov .ov-checks{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 8px}
  .ov label.ov-c{display:flex;min-height:30px;align-items:flex-start;padding-top:6px}.ov label.ov-c .t{flex:1 1 auto}}
@media (max-width:600px){.ov .ov-sortbar{display:flex}.ov thead{display:none}.ov tr{display:grid;padding:6px 0;border-bottom:1px solid var(--ov-grid)}
  .ov td{border:0;padding:1px 0}.ov td.num{text-align:left}.ov td[data-l]::before{content:attr(data-l) ": ";color:var(--ov-text-2)}}
`;

  const SVGNS = 'http://www.w3.org/2000/svg';
  function h(tag, attrs, ...kids) {
    const e = tag.startsWith('svg:') ? document.createElementNS(SVGNS, tag.slice(4)) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'text') e.textContent = v;
      else if (k === 'class') e.setAttribute('class', v);
      else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) e.append(kid);
    return e;
  }
  const fmt = (n) => Number(n).toLocaleString('en-GB');
  const euro = (n) => '€' + fmt(Math.round(n / 50) * 50);
  const dayLabel = (iso) => (iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '');
  const isHttps = (u) => typeof u === 'string' && u.startsWith('https://');
  const quantile = (xs, q) => {
    const s = [...xs].sort((a, b) => a - b);
    const i = (s.length - 1) * q, lo = Math.floor(i), hi = Math.ceil(i);
    return s[lo] + (s[hi] - s[lo]) * (i - lo);
  };

  function prepare(raw) {
    const fields = raw.fields.map((f, i) => ({ ...f, i, group: groupOf(f) }));
    const col = Object.fromEntries(raw.columns.map((c, i) => [c, i]));
    const places = raw.places.map(([name, lat, lon]) => ({ name, xy: proj(lon, lat) }));
    const jobs = raw.jobs.map((r) => ({
      id: r[col.id], title: r[col.title], source: raw.sources[r[col.source]], field: fields[r[col.field]],
      level: raw.levels[r[col.level]], place: r[col.place] >= 0 ? places[r[col.place]] : null,
      remote: ['', 'hybrid', 'remote'][r[col.remote]] || '', gone: !!r[col.gone], first: r[col.first_seen],
      goneSince: r[col.gone_since], payMin: r[col.pay_month_min], payMax: r[col.pay_month_max], url: r[col.url],
      baseline: !!r[col.baseline], checked: col.checked !== undefined && !!r[col.checked],
      repeat: col.repeat !== undefined && !!r[col.repeat],   // the same ad already counted in another city
    }));
    return { updated: raw.updated, fields, levels: raw.levels, places, jobs, days: raw.timeline ? raw.timeline.days : [],
      credit: raw.places_credit || '' };
  }

  function mount(root, raw, opts = {}) {
    if (!document.getElementById('ov-style')) document.head.append(h('style', { id: 'ov-style', text: CSS }));
    const D = prepare(raw);
    const key = opts.storageKey || 'jr-overview';
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(key) || '{}'); } catch (e) { /* no storage: start fresh */ }
    // the filters are kept as what he switched off, so a field or level added later shows up on its own
    const off = (all, hidden) => new Set(all.filter((id) => !(saved.v === 2 && (hidden || []).includes(id))));
    const S = {
      fields: off(D.fields.map((f) => f.id), saved.hiddenFields),
      levels: off(D.levels.map((l) => l.id), saved.hiddenLevels),
      gone: !!saved.gone,
      sort: saved.sort && SORT_KEYS.includes(saved.sort.key) ? saved.sort : { key: 'date', dir: 'desc' },
      place: null,
      shown: 50,
    };
    const remember = () => {
      try {
        localStorage.setItem(key, JSON.stringify({ v: 2, hiddenFields: D.fields.map((f) => f.id).filter((id) => !S.fields.has(id)),
          hiddenLevels: D.levels.map((l) => l.id).filter((id) => !S.levels.has(id)), gone: S.gone, sort: S.sort }));
      } catch (e) { /* fine */ }
    };
    const colorOf = (g) => `var(--ov-s${GROUPS.find((x) => x.id === g).slot})`;

    root.textContent = '';
    root.classList.add('ov');
    const tip = h('div', { class: 'ov-tip', hidden: true, role: 'status' });
    const sum = h('p', { class: 'ov-sum' });
    const filters = h('div', { class: 'ov-filters' });
    const legend = h('div', { class: 'ov-legend', 'aria-label': 'Colours' },
      GROUPS.map((g) => h('span', {}, h('i', { class: 'ov-key', style: `background:${colorOf(g.id)}` }), g.label)));
    const mapCard = h('div', { class: 'ov-card ov-map' });
    const fieldCard = h('div', { class: 'ov-card' });
    const levelCard = h('div', { class: 'ov-card' });
    const payCard = h('div', { class: 'ov-card' });
    const timeCard = h('div', { class: 'ov-card ov-time' });
    const listCard = h('div', { class: 'ov-card' });
    payCard.classList.add('ov-pay');
    listCard.classList.add('ov-list');
    root.append(sum, filters, legend, mapCard, h('div', { class: 'ov-side' }, fieldCard, levelCard), timeCard, payCard, listCard, tip);

    // the shared tooltip: values first, labels after; text only, never markup
    const showTip = (ev, lines) => {
      tip.textContent = '';
      lines.forEach((ln, i) => {
        const row = h('div', {});
        if (ln.color) row.append(h('i', { class: 'k', style: `background:${ln.color}` }));
        if (i === 0) row.append(h('b', { text: ln.text })); else row.append(ln.text);
        tip.append(row);
      });
      tip.hidden = false;
      const box = root.getBoundingClientRect();
      const x = (ev.clientX ?? box.left) - box.left, y = (ev.clientY ?? box.top) - box.top;
      tip.style.left = Math.min(x + 14, box.width - tip.offsetWidth - 4) + 'px';
      tip.style.top = Math.max(0, y - tip.offsetHeight - 10) + 'px';
    };
    const hideTip = () => { tip.hidden = true; };

    // --- filters: fields grouped by colour, levels, open or gone
    const fieldBoxes = new Map(), levelBoxes = new Map(), fieldCounts = new Map(), levelCounts = new Map();
    const fset = h('fieldset', {}, h('legend', { text: 'Fields' }));
    for (const g of GROUPS) {
      const members = D.fields.filter((f) => f.group === g.id);
      if (!members.length) continue;
      const head = h('div', { class: 'ov-group-head' }, h('i', { class: 'ov-key', style: `background:${colorOf(g.id)}` }), g.label);
      const onlyBtn = h('button', { type: 'button', class: 'ov-btn', text: 'Only these', onclick: () => {
        S.fields = new Set(members.map((f) => f.id)); syncBoxes(); update(); } });
      head.append(onlyBtn);
      const checks = h('div', { class: 'ov-checks' });
      for (const f of members) {
        const box = h('input', { type: 'checkbox', onchange: () => { box.checked ? S.fields.add(f.id) : S.fields.delete(f.id); update(); } });
        const n = h('span', { class: 'n' });
        fieldBoxes.set(f.id, box); fieldCounts.set(f.id, n);
        checks.append(h('label', { class: 'ov-c' }, box, h('span', { class: 't', text: f.label }), n));
      }
      fset.append(h('div', { class: 'ov-group' }, head, checks));
    }
    fset.append(h('div', { class: 'ov-checks' },
      h('button', { type: 'button', class: 'ov-btn', text: 'All fields', onclick: () => { S.fields = new Set(D.fields.map((f) => f.id)); syncBoxes(); update(); } }),
      h('button', { type: 'button', class: 'ov-btn', text: 'None', onclick: () => { S.fields.clear(); syncBoxes(); update(); } })));
    const lset = h('fieldset', { style: 'flex:0 1 260px' }, h('legend', { text: 'Level' }));
    const lchecks = h('div', { class: 'ov-checks', style: 'flex-direction:column' });
    for (const l of D.levels) {
      const box = h('input', { type: 'checkbox', onchange: () => { box.checked ? S.levels.add(l.id) : S.levels.delete(l.id); update(); } });
      const n = h('span', { class: 'n' });
      levelBoxes.set(l.id, box); levelCounts.set(l.id, n);
      lchecks.append(h('label', { class: 'ov-c' }, box, h('span', { class: 't', text: l.label }), n));
    }
    const openBtn = h('button', { type: 'button', class: 'ov-btn', text: 'Open jobs', onclick: () => { S.gone = false; update(); } });
    const goneBtn = h('button', { type: 'button', class: 'ov-btn', text: 'Gone (last 60 days)', onclick: () => { S.gone = true; update(); } });
    lset.append(lchecks, h('div', { class: 'ov-checks', style: 'margin-top:6px' }, openBtn, goneBtn));
    filters.append(fset, lset);
    function syncBoxes() {
      for (const [id, b] of fieldBoxes) b.checked = S.fields.has(id);
      for (const [id, b] of levelBoxes) b.checked = S.levels.has(id);
    }

    // --- the map
    const svg = h('svg:svg', { viewBox: '-6 -4 268 312', role: 'img', 'aria-label': 'Map of the Netherlands with the matching jobs' });
    const ringsG = h('svg:g', {});
    for (const km of [25, 50, 100]) {
      ringsG.append(h('svg:circle', { cx: ZWOLLE[0], cy: ZWOLLE[1], r: km * KM, fill: 'none', stroke: 'var(--ov-text-2)',
        'stroke-width': 0.6, 'stroke-opacity': 0.45 }));
      ringsG.append(h('svg:text', { x: ZWOLLE[0] + 2, y: ZWOLLE[1] - km * KM - 1.5, 'font-size': 6.5, fill: 'var(--ov-text-2)', text: `${km} km` }));
    }
    const bubblesG = h('svg:g', {});
    const labelsG = h('svg:g', {});
    svg.append(
      h('svg:path', { d: NL_PATH, fill: 'var(--ov-land)', stroke: 'var(--ov-land-edge)', 'stroke-width': 0.8, 'stroke-linejoin': 'round' }),
      ringsG,
      h('svg:circle', { cx: ZWOLLE[0], cy: ZWOLLE[1], r: 1.6, fill: 'var(--ov-text)' }),
      h('svg:text', { x: ZWOLLE[0] + 3, y: ZWOLLE[1] + 2.5, 'font-size': 7.5, 'font-weight': 700, fill: 'var(--ov-text)', text: 'Zwolle' }),
      bubblesG, labelsG);
    const mapNote = h('p', { class: 'ov-note' });
    const placeChip = h('div', {});
    mapCard.append(h('h3', { text: 'Where the jobs are' }), placeChip, svg, mapNote,
      h('p', { class: 'ov-note', text: `Bubble size = number of jobs; tap one to list its jobs below. Rings: distance from Zwolle. ${D.credit}` }));

    function drawMap(jobs) {
      bubblesG.textContent = '';
      labelsG.textContent = '';
      // per place, per colour group
      const at = new Map();
      let noPlace = 0;
      for (const j of jobs) {
        let spot = j.place;
        if (!spot) {
          if (!j.remote) { noPlace++; continue; }
          spot = { name: 'Remote / hybrid, no place given', xy: REMOTE_AT, remote: true };
        }
        const k = spot.name;
        if (!at.has(k)) at.set(k, { spot, total: 0, by: { dev: 0, stepup: 0, trainee: 0 } });
        const e = at.get(k);
        e.total++; e.by[j.field.group]++;
      }
      const max = Math.max(1, ...[...at.values()].map((e) => e.total));
      const rOf = (n) => 2.2 + 13 * Math.sqrt(n / max);
      const entries = [...at.values()].sort((a, b) => b.total - a.total);
      // big places first, so small ones stay on top and clickable
      for (const e of entries) {
        const [x, y] = e.spot.xy;
        const g = h('svg:g', { class: 'ov-bub', tabindex: 0, role: 'button', 'aria-label': `${e.spot.name}: ${e.total} jobs` });
        // each colour as its own circle, largest underneath; the 2px surface ring keeps them apart
        const parts = GROUPS.map((gr) => ({ gr, n: e.by[gr.id] })).filter((p) => p.n).sort((a, b) => b.n - a.n);
        let cum = e.total;
        for (const p of parts) {
          g.append(h('svg:circle', { cx: x, cy: y, r: rOf(cum), fill: colorOf(p.gr.id), 'fill-opacity': 0.85,
            stroke: 'var(--ov-surface)', 'stroke-width': 1 }));
          cum -= p.n;
        }
        g.append(h('svg:circle', { cx: x, cy: y, r: Math.max(rOf(e.total), 6), fill: 'transparent' }));
        const lines = () => [{ text: `${fmt(e.total)} job${e.total === 1 ? '' : 's'}` }, { text: e.spot.name },
          ...parts.map((p) => ({ text: `${fmt(p.n)} ${p.gr.label.toLowerCase()}`, color: colorOf(p.gr.id) }))];
        g.addEventListener('pointermove', (ev) => showTip(ev, lines()));
        g.addEventListener('pointerleave', hideTip);
        g.addEventListener('focus', () => { const b = g.getBoundingClientRect(); showTip({ clientX: b.right, clientY: b.top }, lines()); });
        g.addEventListener('blur', hideTip);
        const pick = () => { S.place = S.place === e.spot.name ? null : e.spot.name; S.shown = 50; update(); listCard.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
        g.addEventListener('click', pick);
        g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } });
        bubblesG.append(g);
      }
      // names on the biggest few, skipping any that would collide
      const boxes = [];
      for (const e of entries.slice(0, 10)) {
        if (e.total < max * 0.08 || e.spot.remote) continue;
        const [x, y] = e.spot.xy;
        const r = rOf(e.total);
        const w = e.spot.name.length * 4.1 + 14, left = x + r + 2 + w > 258;
        const bx = left ? x - r - 2 - w : x + r + 2, by = y - 4;
        if (boxes.some((b) => bx < b[0] + b[2] && bx + w > b[0] && by < b[1] + 9 && by + 9 > b[1])) continue;
        boxes.push([bx, by, w]);
        labelsG.append(h('svg:text', { x: left ? x - r - 2 : bx, y: y + 2.5, 'font-size': 7, 'text-anchor': left ? 'end' : 'start',
          fill: 'var(--ov-text)', stroke: 'var(--ov-surface)', 'stroke-width': 2.2, 'paint-order': 'stroke', text: `${e.spot.name} ${fmt(e.total)}` }));
      }
      const remote = at.get('Remote / hybrid, no place given');
      if (remote) {
        labelsG.append(h('svg:text', { x: REMOTE_AT[0], y: REMOTE_AT[1] + rOf(remote.total) + 8, 'font-size': 7, 'text-anchor': 'middle',
          fill: 'var(--ov-text)', text: 'Remote' }));
      }
      mapNote.textContent = noPlace ? `${fmt(noPlace)} of these job${noPlace === 1 ? ' has' : 's have'} no place in the ad, so they're only in the list below.` : '';
    }

    // --- bars: per field and per level (counts in the labels; tooltips repeat them)
    function barRows(card, title, rows, note) {
      card.textContent = '';
      card.append(h('h3', { text: title }));
      const max = Math.max(1, ...rows.map((r) => r.n));
      const list = h('div', { class: 'ov-rows' });
      for (const r of rows) {
        const bar = h('div', { class: 'ov-bar', style: `width:${(100 * r.n) / max}%;background:${r.color}` });
        const row = h('div', { class: 'ov-row' }, h('span', { class: 'lab', title: r.label, text: r.label }),
          h('div', { class: 'ov-track' }, r.n ? bar : null), h('span', { class: 'val', text: fmt(r.n) }));
        row.addEventListener('pointermove', (ev) => showTip(ev, [{ text: fmt(r.n) + ' jobs' }, { text: r.label, color: r.color }]));
        row.addEventListener('pointerleave', hideTip);
        list.append(row);
      }
      card.append(list);
      if (note) card.append(h('p', { class: 'ov-note', text: note }));
    }

    // --- pay: middle half and median of the monthly gross pay that ads state
    function drawPay(jobs) {
      payCard.textContent = '';
      payCard.append(h('h3', { text: 'Pay where the ad states it (gross per month)' }));
      const rows = [];
      for (const f of D.fields) {
        const pays = jobs.filter((j) => j.field.id === f.id && j.payMin && !j.repeat).map((j) => (j.payMin + (j.payMax || j.payMin)) / 2);
        if (pays.length >= 3) rows.push({ f, n: pays.length, q1: quantile(pays, 0.25), med: quantile(pays, 0.5), q3: quantile(pays, 0.75) });
      }
      if (!rows.length) { payCard.append(h('p', { class: 'ov-note', text: 'Not enough ads with a salary in this selection.' })); return; }
      const lo = Math.min(...rows.map((r) => r.q1)) * 0.9, hi = Math.max(...rows.map((r) => r.q3)) * 1.05;
      const pct = (v) => ((v - lo) / (hi - lo)) * 100;
      const list = h('div', { class: 'ov-rows' });
      for (const r of rows.sort((a, b) => b.med - a.med)) {
        const c = colorOf(r.f.group);
        const row = h('div', { class: 'ov-row' }, h('span', { class: 'lab', title: r.f.label, text: r.f.label }),
          h('div', { class: 'ov-track' },
            h('div', { class: 'ov-range', style: `left:${pct(r.q1)}%;width:${Math.max(1, pct(r.q3) - pct(r.q1))}%;background:${c}` }),
            h('div', { class: 'ov-mid', style: `left:${pct(r.med)}%;background:${c}` })),
          h('span', { class: 'val', text: euro(r.med) }));
        row.addEventListener('pointermove', (ev) => showTip(ev, [{ text: `${euro(r.med)} median` },
          { text: `${euro(r.q1)} - ${euro(r.q3)} middle half`, color: c }, { text: `${r.f.label}, ${r.n} ads with pay` }]));
        row.addEventListener('pointerleave', hideTip);
        list.append(row);
      }
      payCard.append(list, h('p', { class: 'ov-note', text: `Bar: the middle half of the stated salaries; mark: the median. An ad listed in several cities counts once. Range ${euro(lo)} - ${euro(hi)}.` }));
    }

    // --- appeared (up) and disappeared (down) per day, stacked by colour group
    function drawTime(sel) {
      timeCard.textContent = '';
      timeCard.append(h('h3', { text: 'Jobs appearing and disappearing per day' }));
      const days = D.days.length ? D.days : [];
      if (!days.length) return;
      const idx = new Map(days.map((d, i) => [d, i]));
      const up = days.map(() => ({ dev: 0, stepup: 0, trainee: 0 })), down = days.map(() => ({ dev: 0, stepup: 0, trainee: 0 }));
      for (const j of sel.all) {
        if (!j.baseline && idx.has(j.first)) up[idx.get(j.first)][j.field.group]++;
        if (j.gone && idx.has(j.goneSince)) down[idx.get(j.goneSince)][j.field.group]++;
      }
      const tot = (o) => o.dev + o.stepup + o.trainee;
      const maxUp = Math.max(1, ...up.map(tot)), maxDown = Math.max(1, ...down.map(tot));
      const W = Math.max(280, (timeCard.clientWidth || 626) - 26), H = 190, top = 10, bottom = 22;
      const mid = top + ((H - top - bottom) * maxUp) / (maxUp + maxDown);
      const scale = (H - top - bottom) / (maxUp + maxDown);
      const step = W / days.length, bw = Math.min(24, Math.max(2, step - 2));
      const s = h('svg:svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img',
        'aria-label': 'Jobs that appeared and disappeared per day' });
      s.append(h('svg:line', { x1: 0, x2: W, y1: mid, y2: mid, stroke: 'var(--ov-grid)', 'stroke-width': 1 }));
      days.forEach((d, i) => {
        const x = i * step + (step - bw) / 2;
        let yUp = mid, yDown = mid;
        for (const g of GROUPS) {
          const nu = up[i][g.id], nd = down[i][g.id];
          if (nu) { const hgt = nu * scale; yUp -= hgt; s.append(h('svg:rect', { x, y: yUp + 1, width: bw, height: Math.max(0.5, hgt - 1), fill: colorOf(g.id) })); }
          if (nd) { const hgt = nd * scale; s.append(h('svg:rect', { x, y: yDown, width: bw, height: Math.max(0.5, hgt - 1), fill: colorOf(g.id), 'fill-opacity': 0.55 })); yDown += hgt; }
        }
        const hit = h('svg:rect', { x: i * step, y: 0, width: step, height: H, fill: 'transparent' });
        hit.addEventListener('pointermove', (ev) => showTip(ev, [{ text: dayLabel(d) },
          { text: `${fmt(tot(up[i]))} appeared` }, { text: `${fmt(tot(down[i]))} disappeared` },
          ...GROUPS.filter((g) => up[i][g.id] || down[i][g.id]).map((g) => ({ text: `${g.label}: +${up[i][g.id]} / -${down[i][g.id]}`, color: colorOf(g.id) }))]));
        hit.addEventListener('pointerleave', hideTip);
        s.append(hit);
        if (days.length <= 14 || i % Math.ceil(days.length / 8) === 0 || i === days.length - 1) {
          s.append(h('svg:text', { x: i * step + step / 2, y: H - 6, 'font-size': 11, 'text-anchor': 'middle', fill: 'var(--ov-text-2)', text: dayLabel(d) }));
        }
      });
      s.append(h('svg:text', { x: 2, y: top + 2, 'font-size': 11, fill: 'var(--ov-text-2)', 'dominant-baseline': 'hanging', text: '↑ appeared' }));
      s.append(h('svg:text', { x: 2, y: H - bottom - 4, 'font-size': 11, fill: 'var(--ov-text-2)', text: '↓ disappeared' }));
      timeCard.append(s, h('p', { class: 'ov-note', text: 'Follows the field and level filters. Jobs found on a site\'s first read count as already there, not as appearing.' }));
    }

    // --- the matching jobs (the table view of everything above)
    function drawList(jobs) {
      listCard.textContent = '';
      const dateOf = (j) => (S.gone ? j.goneSince : j.first) || '';
      const cols = {
        title: { label: 'Job', dir: 'asc', val: (j) => (j.title || '').toLowerCase() },
        field: { label: 'Field', dir: 'asc', val: (j) => j.field.label.toLowerCase() },
        level: { label: 'Level', dir: 'asc', val: (j) => LEVEL_RANK[j.level.id] ?? 9, none: (j) => !(j.level.id in LEVEL_RANK) },
        where: { label: 'Where', dir: 'asc', val: (j) => (j.place ? j.place.name : j.remote).toLowerCase(), none: (j) => !j.place && !j.remote },
        source: { label: 'Source', dir: 'asc', val: (j) => j.source.name.toLowerCase() },
        date: { label: S.gone ? 'Gone since' : 'Found', dir: 'desc', val: dateOf },
        pay: { label: 'Pay / month', dir: 'desc', val: (j) => j.payMax || j.payMin || 0, none: (j) => !j.payMin, num: true },
      };
      const col = cols[S.sort.key] || cols.date;
      const sign = S.sort.dir === 'asc' ? 1 : -1;
      const cmp = (a, b) => {
        const na = col.none ? col.none(a) : false, nb = col.none ? col.none(b) : false;
        if (na !== nb) return na ? 1 : -1;
        const va = col.val(a), vb = col.val(b);
        const d = typeof va === 'number' ? va - vb : String(va).localeCompare(String(vb));
        // ties: newest first
        return d * sign || dateOf(b).localeCompare(dateOf(a));
      };
      const sorted = [...jobs].sort(cmp);
      const sortBy = (k) => {
        S.sort = S.sort.key === k ? { key: k, dir: S.sort.dir === 'asc' ? 'desc' : 'asc' } : { key: k, dir: cols[k].dir };
        remember();
        drawList(jobs);
      };
      listCard.append(h('h3', { text: `${S.gone ? 'Gone' : 'Open'} jobs in this selection: ${fmt(sorted.length)}` }));
      // phones: the table has no header row there, so the order is picked from a menu
      const pickSort = h('select', { 'aria-label': 'Sort the jobs by', onchange: () => {
        const [k, d] = pickSort.value.split(':'); S.sort = { key: k, dir: d }; remember(); drawList(jobs); } });
      for (const k of SORT_KEYS) {
        for (const d of (cols[k].dir === 'asc' ? ['asc', 'desc'] : ['desc', 'asc'])) {
          const word = k === 'date' ? (d === 'desc' ? 'newest first' : 'oldest first') : k === 'pay' ? (d === 'desc' ? 'highest first' : 'lowest first')
            : k === 'level' ? (d === 'asc' ? 'internship first' : 'senior first') : (d === 'asc' ? 'A-Z' : 'Z-A');
          pickSort.append(h('option', { value: `${k}:${d}`, text: `${cols[k].label}, ${word}` }));
        }
      }
      pickSort.value = `${S.sort.key}:${S.sort.dir}`;
      listCard.append(h('label', { class: 'ov-sortbar' }, 'Sort by', pickSort));
      const head = SORT_KEYS.map((k) => {
        const on = S.sort.key === k;
        const th = h('th', { 'aria-sort': on ? (S.sort.dir === 'asc' ? 'ascending' : 'descending') : 'none', class: cols[k].num ? 'num' : '' },
          h('button', { type: 'button', class: 'ov-sort', onclick: () => sortBy(k) }, cols[k].label,
            h('span', { class: 'ov-arrow', 'aria-hidden': 'true', text: on ? (S.sort.dir === 'asc' ? '▲' : '▼') : '' })));
        return th;
      });
      const t = h('table', {}, h('thead', {}, h('tr', {}, head)));
      const tb = h('tbody', {});
      for (const j of sorted.slice(0, S.shown)) {
        const link = isHttps(j.url) ? h('a', { href: j.url, target: '_blank', rel: 'noopener', text: j.title || j.url }) : h('span', { text: j.title });
        const title = j.checked ? h('span', {}, link, h('span', { class: 'ov-checked', title: 'Claude read the ad: level, place and pay come from it', text: ' ✓' })) : link;
        const where = j.place ? j.place.name + (j.remote ? ` (${j.remote})` : '') : j.remote || '-';
        const pay = j.payMin ? (j.payMax && j.payMax !== j.payMin ? `${euro(j.payMin)}-${euro(j.payMax).slice(1)}` : euro(j.payMin)) : '';
        tb.append(h('tr', {}, h('td', {}, title), h('td', { 'data-l': 'Field' }, h('i', { class: 'ov-key', style: `background:${colorOf(j.field.group)};margin-right:6px` }), j.field.label),
          h('td', { 'data-l': 'Level', text: j.level.label }), h('td', { 'data-l': 'Where', text: where }),
          h('td', { 'data-l': 'Source', text: j.source.name }), h('td', { 'data-l': S.gone ? 'Gone since' : 'Found', text: dayLabel(S.gone ? j.goneSince : j.first) }),
          h('td', { class: 'num', 'data-l': 'Pay', text: pay })));
      }
      t.append(tb);
      listCard.append(t);
      if (sorted.length > S.shown) {
        listCard.append(h('button', { type: 'button', class: 'ov-btn ov-more', text: `Show ${Math.min(50, sorted.length - S.shown)} more`,
          onclick: () => { S.shown += 50; drawList(jobs); } }));
      }
    }

    function update() {
      remember();
      hideTip();
      openBtn.setAttribute('aria-pressed', String(!S.gone));
      goneBtn.setAttribute('aria-pressed', String(S.gone));
      const byStatus = D.jobs.filter((j) => j.gone === S.gone);
      // counts beside each box: what that field/level has under the other filters
      for (const f of D.fields) fieldCounts.get(f.id).textContent = fmt(byStatus.filter((j) => j.field.id === f.id && S.levels.has(j.level.id)).length);
      for (const l of D.levels) levelCounts.get(l.id).textContent = fmt(byStatus.filter((j) => j.level.id === l.id && S.fields.has(j.field.id)).length);
      const matching = byStatus.filter((j) => S.fields.has(j.field.id) && S.levels.has(j.level.id));
      const here = S.place ? matching.filter((j) => (j.place ? j.place.name : j.remote ? 'Remote / hybrid, no place given' : '') === S.place) : matching;
      sum.textContent = '';
      sum.append(h('b', { text: fmt(matching.length) }), ` ${S.gone ? 'gone' : 'open'} job${matching.length === 1 ? '' : 's'} match, of ${fmt(byStatus.length)}`,
        D.updated ? ` · updated ${new Date(D.updated).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}` : '');
      placeChip.textContent = '';
      if (S.place) {
        placeChip.append(h('span', { class: 'ov-chip' }, `Showing ${S.place}`,
          h('button', { type: 'button', class: 'ov-btn', text: 'Show all places', onclick: () => { S.place = null; update(); } })));
      }
      drawMap(matching);
      barRows(fieldCard, 'Jobs per field', D.fields.filter((f) => S.fields.has(f.id))
        .map((f) => ({ label: f.label, n: here.filter((j) => j.field.id === f.id).length, color: colorOf(f.group) }))
        .sort((a, b) => b.n - a.n));
      barRows(levelCard, 'Jobs per level', D.levels.filter((l) => S.levels.has(l.id))
        .map((l) => ({ label: l.label, n: here.filter((j) => j.level.id === l.id).length, color: 'var(--ov-text-2)' })),
        'Level is read from the job title, or from the years of experience an ad asks for.');
      drawTime({ all: D.jobs.filter((j) => S.fields.has(j.field.id) && S.levels.has(j.level.id)) });
      drawPay(here.filter((j) => !j.gone));
      drawList(here);
    }

    syncBoxes();
    update();
    let lastW = timeCard.clientWidth, timer = 0;
    const ro = new ResizeObserver(() => {
      if (Math.abs(timeCard.clientWidth - lastW) < 24) return;
      lastW = timeCard.clientWidth;
      clearTimeout(timer);
      timer = setTimeout(() => drawTime({ all: D.jobs.filter((j) => S.fields.has(j.field.id) && S.levels.has(j.level.id)) }), 150);
    });
    ro.observe(root);
    return { refresh: (raw2) => { ro.disconnect(); return mount(root, raw2, opts); } };
  }

  window.JobOverview = { mount };
})();
