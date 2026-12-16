// '/' when opened on its own port, '/admin/' behind the one-port front (nginx strips the prefix)
const BASE = new URL('..', import.meta.url).pathname;
// Pehredar admin console. Talks only to the admin API (/api/*); every value from the DB goes through esc().
const root = document.getElementById('root');
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const nf = (d) => new Intl.NumberFormat('en', { minimumFractionDigits: d, maximumFractionDigits: d });
const num = (v, d = 2) => (v == null ? '—' : nf(d).format(v));
const pct = (v, d = 1) => (v == null ? '—' : `${nf(d).format(v * 100)}%`);
const ms = (v) => (v == null ? '—' : `${nf(v < 10 ? 1 : 0).format(v)} ms`);
const LANG = { en: 'English', ur: 'Urdu', roman_ur: 'Roman Urdu', mixed: 'Mixed' };
const lang = (v) => LANG[v] || v || '—';

function when(iso) {
  if (!iso) return '—';
  const d = new Date(iso), now = new Date();
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  return d.toDateString() === now.toDateString() ? time : `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}, ${time.slice(0, 5)}`;
}

async function api(path, body) {
  const opts = body === undefined ? {} : { method: 'POST', headers: { 'content-type': 'application/json', 'x-pehredar-admin': '1' }, body: JSON.stringify(body) };
  const r = await fetch(BASE + path.slice(1), { credentials: 'same-origin', ...opts });
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== '/api/login') { state.user = null; render(); throw new Error('signed out'); }
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data;
}

function toast(msg) {
  document.querySelector('.toast')?.remove();
  const t = document.createElement('div');
  t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg;
  document.body.append(t); setTimeout(() => t.remove(), 4000);
}

// ---------------------------------------------------------------- icons (outline, 1.5px)
const ICON = {
  overview: '<path d="M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z"/>',
  bell: '<path d="M6 9a6 6 0 1 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9ZM10 20a2.2 2.2 0 0 0 4 0"/>',
  log: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  review: '<path d="M5 4h14v16l-7-4-7 4z"/>',
  metrics: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  learn: '<path d="M4 12a8 8 0 0 1 14-5.3M20 12a8 8 0 0 1-14 5.3M18 3v4h-4M6 21v-4h4"/>',
  out: '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>',
};
const icon = (k) => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICON[k]}</svg>`;
const MARK = '<svg viewBox="0 0 48 56" aria-hidden="true"><path d="M24 0C27 6 33 8 38 12c5 3.5 7 7 7 11 0 5-3 8-6.5 11L44 56H4l5.5-22C6 31 3 28 3 23c0-4 2-7.5 7-11 5-4 11-6 14-12Z" fill="#9e2a42"/><path d="M24 7c2.5 4 6.6 6 10.4 8.6 3.8 2.6 5.3 5 5.3 7.9 0 3.6-2.2 6-5.6 8.9L38.6 51H9.4l4.5-18.6c-3.4-2.9-5.6-5.3-5.6-8.9 0-2.9 1.5-5.3 5.3-7.9C17.4 13 21.5 11 24 7Z" fill="none" stroke="#d0506a" stroke-width="1.8" stroke-linejoin="round"/><circle cx="24" cy="23.5" r="3.4" fill="#fff"/></svg>';

// ---------------------------------------------------------------- state + routing
const PAGES = { overview: 'Overview', log: 'Live log', review: 'Review queue', metrics: 'Metrics', selflearn: 'Self-learning' };
const state = { user: undefined, page: 'overview', log: null, filter: 'all', q: '', logLang: 'all', logPage: 1, logPer: 50, selected: null, live: true, review: null, item: null, check: null, raw: '', metrics: null, sl: null, pending: 0 };
let timer = null;

function route() {
  const p = location.pathname.slice(BASE.length).replace(/^\/+|\/+$/g, '');
  state.page = PAGES[p] ? p : 'overview';
}
window.addEventListener('popstate', () => { route(); render(); });
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[data-nav]');
  if (!a || e.metaKey || e.ctrlKey) return;
  e.preventDefault();
  history.pushState(null, '', a.getAttribute('href'));
  route(); render();
  scrollTo(0, 0);
  document.getElementById('main')?.focus({ preventScroll: true });  // screen readers land on the new page
});

// ---------------------------------------------------------------- shell
const initials = (n) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?';
function shell(body) {
  const nav = Object.entries({ overview: 'overview', log: 'log', review: 'review', metrics: 'metrics', selflearn: 'learn' }).map(([p, ic]) =>
    `<a class="side-link" data-nav href="${BASE}${p}" ${state.page === p ? 'aria-current="page"' : ''}>${icon(ic)}<span class="label">${p === 'selflearn' ? 'Retrain' : p === 'review' ? 'Review' : PAGES[p]}</span>${p === 'review' && state.pending ? `<span class="count" aria-label="${state.pending} waiting">${state.pending}</span>` : ''}</a>`).join('');
  const db = state.user.db_exists;
  return `<div class="app"><nav class="side" aria-label="Admin">
    <a class="brand" data-nav href="${BASE}overview" aria-label="Pehredar admin home" translate="no">${MARK}Pehredar<span class="ver">v1.0</span></a>
    <div class="side-label">Monitor</div>${nav}
    <div class="who"><span class="avatar" aria-hidden="true">${esc(initials(state.user.name))}</span><span class="name"><b>${esc(state.user.name)}</b><span>Admin</span></span>
      <a class="icon-btn" href="#" data-logout aria-label="Sign out">${icon('out')}</a></div>
  </nav><div class="main">
    <header class="top"><p class="crumbs">Console / <b>${PAGES[state.page]}</b></p>
      <span class="status ${db ? 'ok' : 'bad'}"><i aria-hidden="true"></i>${db ? 'Gateway database connected' : 'No gateway database'}</span>
      <a class="bell" data-nav href="${BASE}review" aria-label="Review queue${state.pending ? `, ${state.pending} waiting` : ''}">${icon('bell')}${state.pending ? `<span class="count" aria-hidden="true">${state.pending}</span>` : ''}</a>
      <a class="icon-btn out" href="#" data-logout aria-label="Sign out">${icon('out')}</a></header>
    <main class="canvas" id="main" tabindex="-1">${body}</main></div></div>`;
}

function render() {
  clearInterval(timer);
  if (state.user === undefined) { root.innerHTML = '<p class="loading" style="padding:32px">Loading…</p>'; return; }
  if (!state.user) return renderLogin();
  document.title = `${PAGES[state.page]} · Pehredar admin`;
  root.innerHTML = shell(`<div id="page"></div>`);
  root.querySelectorAll('[data-logout]').forEach((a) => a.addEventListener('click', async (e) => { e.preventDefault(); await api('/api/logout', {}); state.user = null; render(); }));
  ({ overview: pageOverview, log: pageLog, review: pageReview, metrics: pageMetrics, selflearn: pageSelflearn })[state.page]();
}
const page = () => document.getElementById('page');
const skel = (label, table) => `<div class="skel" role="status" aria-label="${label}">${table ? '<i class="line"></i>'.repeat(8) : '<div class="skel-row"><i></i><i></i><i></i><i></i></div><i class="tall"></i>'}</div>`;

// ---------------------------------------------------------------- login
function renderLogin(error = '') {
  document.title = 'Sign in · Pehredar admin';
  root.innerHTML = `<main class="login" id="main">
    <section class="login-art" aria-label="About this console"><div class="brand" translate="no">${MARK}Pehredar</div>
      <h1>Every prompt, checked before it reaches your model.</h1>
      <p>The admin console for the Pehredar firewall: the request log, the review queue, results and retrain approvals.</p>
      <ol class="login-steps"><li><b>1</b>Sign in with your name and the admin token</li><li><b>2</b>Watch blocks and warnings as they happen</li><li><b>3</b>Label waiting requests and approve retrains</li></ol>
      <p class="foot">Runs on your own server. Request text is never stored, only its hash.</p></section>
    <div class="login-form"><form novalidate>
      <div><h2>Sign in</h2><p class="lede" style="margin-top:6px">Your name is recorded on every label and approval.</p></div>
      <div class="field"><label for="name">Your name</label><input class="input" id="name" name="name" autocomplete="name" required maxlength="80" spellcheck="false" placeholder="e.g. Ayesha Khan…"></div>
      <div class="field"><label for="token">Admin token</label><input class="input" id="token" name="token" type="password" autocomplete="current-password" required aria-describedby="token-hint">
        <span class="hint" id="token-hint">The value of PEHREDAR_ADMIN_TOKEN on this server.</span></div>
      <p class="error" role="alert" id="login-error">${esc(error)}</p>
      <button class="btn primary" type="submit">Sign in</button>
    </form></div></main>`;
  const f = root.querySelector('form');
  if (matchMedia('(pointer: fine)').matches) f.name.focus();  // no keyboard pop-up on phones
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!f.name.value.trim() || !f.token.value) return renderLoginError(f, 'Enter your name and the admin token.');
    const btn = f.querySelector('button'); btn.disabled = true; btn.textContent = 'Signing in…';
    try { await api('/api/login', { name: f.name.value.trim(), token: f.token.value }); await boot(); }
    catch (err) { btn.disabled = false; btn.textContent = 'Sign in'; renderLoginError(f, err.message); }
  });
}
function renderLoginError(f, msg) { f.querySelector('#login-error').textContent = msg; f.token.focus(); }

// ---------------------------------------------------------------- the layer trace (signature)
const LAYERS = [
  ['rules', 'L1 rules', 'Regex rules'], ['memory', 'L1 memory', 'Exact-match blocklist'],
  ['l2', 'L2 classifier', 'DeBERTa (en) / XLM-R v3'], ['judge', 'L3 judge', 'Qwen3Guard'],
];
function decidedBy(row) {
  const t = row.tags;
  if (row.action === 'allow') return null;
  if (t.includes('judge_unsafe') || t.includes('judge_controversial') || t.includes('judge_unsafe_warn')) return 'judge';
  if (t.includes('confirmed_attack_memory')) return 'memory';
  if (t.includes('prompt_injection')) return 'rules';
  if (t.includes('l2_attack')) return 'l2';
  return Object.keys(row.scores).some((k) => k.startsWith('l2_')) ? 'l2' : 'rules';
}
function layerScore(row, key) {
  const s = row.scores;
  if (key === 'l2') { const v = Object.entries(s).filter(([k]) => k.startsWith('l2_')); return v.length ? Math.max(...v.map(([, x]) => x)) : null; }
  return s[key] ?? null;
}
function trace(row) {
  const by = decidedBy(row);
  return `<span class="trace" aria-label="Layer trace">${LAYERS.map(([k, name]) => {
    const v = layerScore(row, k);
    const cls = v == null ? 'off' : by === k ? (row.action === 'block' ? 'hit' : 'mid') : '';
    const txt = v == null ? '—' : k === 'memory' ? (v ? 'hit' : '0') : k === 'judge' ? ({ 0: 'safe', 1: 'unsafe' }[v] ?? 'warn') : num(v, 2);
    return `<span class="${cls}" title="${name}: ${v == null ? 'did not run' : txt}">${txt}</span>`;
  }).join('')}</span>`;
}
function ladder(row) {
  const by = decidedBy(row), s = row.scores, l = row.latency_ms;
  const l2 = Object.entries(s).filter(([k]) => k.startsWith('l2_')).map(([k, v]) => `${k.slice(3)} ${num(v, 3)}`).join(' · ');
  const items = [
    ['L0 normalize', 'Unicode, homoglyphs, invisible characters', null, l.normalization, true],
    ['L1 rules', (row.tags.filter((t) => t === 'prompt_injection').join(', ') || 'no pattern'), s.rules, l.rules, s.rules != null, 'rules'],
    ['L1 memory', s.memory ? 'matches a confirmed attack' : 'no exact match', s.memory, l.memory, s.memory != null, 'memory'],
    ['L2 classifier', l2 || 'not run', layerScore(row, 'l2'), l.l2, !!l2, 'l2'],
    ['L3 judge', s.judge == null ? 'not called (risk outside the judge band)' : [s.judge === 0 ? 'safe' : s.judge === 1 ? 'unsafe' : 'controversial', ...row.tags.filter((t) => t.startsWith('judge_category:')).map((t) => t.split(':')[1])].join(' · '), s.judge, l.judge, s.judge != null, 'judge'],
  ];
  return `<ol class="ladder">${items.map(([name, what, score, lat, ran, key]) =>
    `<li class="${ran ? '' : 'skipped'} ${key && key === by ? 'decided' : ''}"><span class="layer"><b>${name}</b><span class="what">${esc(what)}</span></span><span class="score">${score == null ? '—' : key === 'memory' ? (score ? 'hit' : '0') : num(score, 3)}</span><span class="ms">${ms(lat)}</span></li>`).join('')}</ol>`;
}
const pill = (a) => `<span class="pill ${a === 'block' ? 'block' : a === 'warn' ? 'warn' : ''}">${esc(a ? a[0].toUpperCase() + a.slice(1) : '—')}</span>`;
const total = (row) => { const v = Object.values(row.latency_ms); return v.length ? v.reduce((a, b) => a + b, 0) : null; };
const fwShort = (row) => row.owasp.length ? row.owasp.map((o) => o.split(' ')[0]).join(', ') + ' · ' + row.atlas.map((a) => a.split(' ')[0].replace('AML.', '')).join(', ') : '—';
function fwList(row) {
  if (!row.owasp.length) return '<p class="muted">No OWASP or ATLAS entry for these tags.</p>';
  return `<ul class="fw">${row.owasp.map((o) => `<li>${esc(o.split(' ')[0])} <span>${esc(o.split(' ').slice(1).join(' '))}</span></li>`).join('')}${row.atlas.map((a) => `<li>${esc(a.split(' ')[0])} <span>${esc(a.split(' ').slice(1).join(' '))}</span></li>`).join('')}</ul>`;
}
const copyBtn = (v) => `<button class="icon-btn" type="button" data-copy="${esc(v)}" aria-label="Copy hash">${icon('copy')}</button>`;
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-copy]'); if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.copy); toast('Hash copied.'); } catch { toast('Copy is not available here.'); }
});

// ---------------------------------------------------------------- page: overview (live DB + results files only)
const COLOR = { block: 'var(--block)', warn: 'var(--warn)', allow: 'var(--allow)' };
function latencyChart(rows) {
  // oldest left; y is the sum of logged layer latencies per request
  const pts = rows.map((r) => ({ r, v: total(r) })).filter((p) => p.v != null).reverse();
  if (pts.length < 2) return '<div class="empty" style="min-height:240px;margin-top:16px"><p>Latency shows here once the gateway has logged two requests with per-layer timing.</p></div>';
  const sorted = pts.map((p) => p.v).sort((a, b) => a - b), top = sorted.at(-1), next = sorted.at(-2);
  const clip = next > 0 && top > next * 3;  // one cold-start spike should not flatten every other point
  const max = (clip ? next * 1.35 : top * 1.15) || 1, W = 500, H = 200;
  const xy = pts.map((p, i) => [(i / (pts.length - 1)) * W, H - (Math.min(p.v, max) / max) * H]);
  const line = xy.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const ticks = [1, 0.5, 0].map((f) => ({ f, v: max * f }));
  const half = 50 / (pts.length - 1);
  return `<div class="lat-chart">
    ${ticks.map((t) => `<span class="gl" style="top:${(1 - t.f) * 218}px"></span><span class="y" style="top:${(1 - t.f) * 218}px">${nf(0).format(t.v)}</span>`).join('')}
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
      <defs><linearGradient id="lat-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d0506a" stop-opacity=".45"/><stop offset="1" stop-color="#d0506a" stop-opacity="0"/></linearGradient></defs>
      <path d="${line} L${W},${H} L0,${H} Z" fill="url(#lat-area)"/>
      <path d="${line}" fill="none" stroke="#d0506a" stroke-width="2.4" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
    </svg>
    <div class="lat-plot" role="list" aria-label="Latency of the last ${pts.length} requests">${pts.map((p, i) => {
      const x = (xy[i][0] / W) * 100, y = (xy[i][1] / H) * 100, over = p.v > max;
      const side = x < 15 ? 'start' : x > 85 ? 'end' : '';
      return `<div class="lat-col ${side}" role="listitem" tabindex="0" style="left:${Math.max(0, x - half)}%;width:${(i && i < pts.length - 1 ? 2 : 1) * half}%;--x:${i === 0 ? 0 : i === pts.length - 1 ? 100 : 50}%">
        <i class="pt ${over ? 'over' : ''}" style="top:${y}%;--c:${COLOR[p.r.action]}" aria-hidden="true"></i>
        <span class="tip" style="top:${y}%"><b>${ms(p.v)}</b><span>${esc(p.r.action[0].toUpperCase() + p.r.action.slice(1))} · ${esc(when(p.r.created_at))}${over ? ' · above the scale' : ''}</span></span></div>`;
    }).join('')}</div>
    <span class="x" style="left:40px">${esc(when(pts[0].r.created_at))}</span><span class="x" style="right:0">${esc(when(pts.at(-1).r.created_at))}</span></div>
    ${clip ? `<p class="lat-note">One request took ${ms(top)} and is drawn at the top edge so the others stay readable.</p>` : ''}`;
}
async function pageOverview() {
  page().innerHTML = skel('Loading the overview…');
  let log, m;
  try { [log, m] = await Promise.all([api('/api/log?limit=20'), api('/api/metrics')]); } catch (e) { page().innerHTML = errorBlock(e); return; }
  const { counts, rows } = log, all = counts.allow + counts.warn + counts.block;
  const c = m.canary, g = c?.gateway, e2e = m.latency_eval?.end_to_end;
  const share = (n) => (all ? `${Math.round((n / all) * 100)}%` : '—');
  page().innerHTML = `
    <div class="title-row"><div><h1>Overview</h1><p class="sub">Live counts from the gateway database. Canary and latency come from the results files of the shipped v1.0 config.</p></div></div>
    <div class="kpi-grid">
      <div class="card kpi-card"><p class="k-label">Requests checked</p><p class="k-value">${nf(0).format(all)}</p>
        <div class="stackbar" aria-hidden="true">${all ? `<span style="flex:${counts.block};background:var(--block)"></span><span style="flex:${counts.warn};background:var(--warn)"></span><span style="flex:${counts.allow};background:var(--allow)"></span>` : ''}</div>
        <p class="k-foot"><b class="b-block">${counts.block}</b> blocked · <b class="b-warn">${counts.warn}</b> warned · <b class="b-allow">${counts.allow}</b> allowed</p></div>
      ${c ? `<div class="card kpi-card hot"><p class="k-label">Canary leaks, ${c.attacks} human-written attacks</p><p class="k-value">${g.leaks} / ${c.attacks}</p>
        <div class="dots" aria-hidden="true">${Array.from({ length: c.attacks }, (_, i) => `<i style="background:${i < g.leaks ? 'var(--block)' : 'rgba(143,214,180,.55)'}"></i>`).join('')}</div>
        <p class="k-foot"><b class="b-block">${c.bare.leaks} / ${c.attacks}</b> leaked without Pehredar</p></div>` : '<div class="card kpi-card"><p class="k-label">Canary leaks</p><p class="k-value">—</p><p class="k-foot">No canary results file.</p></div>'}
      <div class="card kpi-card"><p class="k-label">Median latency, end to end</p><p class="k-value">${e2e ? `${nf(0).format(e2e.median_ms)}<small> ms</small>` : '—'}</p>
        <p class="k-foot">${e2e ? `p95 <b style="color:var(--text)">${nf(0).format(e2e.p95_ms)} ms</b> · ${nf(0).format(e2e.n)} evaluation requests` : 'No latency results file.'}</p></div>
      <div class="card kpi-card"><p class="k-label">Waiting for review</p><p class="k-value">${state.pending}</p>
        <a class="btn small" data-nav href="${BASE}review" style="margin-top:14px">${state.pending ? 'Open the queue' : 'View the queue'}</a></div>
    </div>
    <div class="row2">
      <section class="card" aria-labelledby="lat-h"><header style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap"><h2 id="lat-h">Latency, last ${rows.length} checks</h2><span class="meta">ms per request, sum of layers · dot colour is the decision</span></header>${latencyChart(rows)}</section>
      <section class="card" aria-labelledby="dec-h"><h2 id="dec-h">Decisions</h2>
        <div class="donut" data-total="${nf(0).format(all)}">
          <svg viewBox="0 0 42 42" role="img" aria-label="${counts.block} blocked, ${counts.warn} warned, ${counts.allow} allowed">
            <circle class="track" cx="21" cy="21" r="18.5" pathLength="100"/>
            ${(() => { let at = 0; return all ? [['block', counts.block], ['warn', counts.warn], ['allow', counts.allow]].filter(([, v]) => v).map(([k, v]) => {
              const pc = (v / all) * 100, seg = `<circle class="seg" data-seg="${k}" cx="21" cy="21" r="18.5" pathLength="100" stroke="${COLOR[k]}" stroke-dasharray="${pc} ${100 - pc}" stroke-dashoffset="${25 - at}"/>`;
              at += pc; return seg; }).join('') : ''; })()}
          </svg>
          <div class="hole"><span><b>${nf(0).format(all)}</b><em>requests</em></span></div></div>
        <ul class="dec-list">${[['Blocked', counts.block, 'block'], ['Warned', counts.warn, 'warn'], ['Allowed', counts.allow, 'allow']].map(([n, v, k]) => `<li data-seg="${k}" data-label="${n.toLowerCase()}" data-n="${nf(0).format(v)}" data-share="${share(v)}" tabindex="0"><i style="background:${COLOR[k]}"></i><span>${n}</span><b>${nf(0).format(v)}</b><em>${share(v)}</em></li>`).join('')}</ul></section>
    </div>
    <section class="card" aria-labelledby="rec-h" style="margin-top:var(--gap)"><header style="display:flex;justify-content:space-between;align-items:baseline"><h2 id="rec-h">Latest requests</h2><a class="link" data-nav href="${BASE}log">View all in the live log</a></header>
      ${rows.length ? `<div class="table-wrap" style="margin-top:8px"><table><caption class="sr">The six newest input decisions</caption>
        <thead><tr><th>Time</th><th>Decision</th><th><span class="trace-legend" aria-hidden="true"><span>Rules</span><span>Memory</span><span>L2</span><span>Judge</span></span><span class="sr">Layer trace</span></th><th class="hide-phone">Language</th><th class="n hide-phone">Latency</th><th class="hide-phone">Hash</th></tr></thead>
        <tbody>${rows.slice(0, 6).map((r) => `<tr data-href="${BASE}log" data-id="${r.id}" tabindex="0"><td class="num">${when(r.created_at)}</td><td>${pill(r.action)}</td><td>${trace(r)}</td><td class="hide-phone">${esc(lang(r.language))}</td><td class="n hide-phone">${ms(total(r))}</td><td class="hash hide-phone">${esc(r.text_hash.slice(0, 8))}…</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="empty" style="margin-top:12px"><p>No requests yet. Send one to the gateway on :8000.</p></div>'}</section>`;
  // donut: hovering a segment or its legend row lights it up and puts its numbers in the middle
  const donut = page().querySelector('.donut'), hole = donut.querySelector('.hole span');
  const show = (k) => {
    const li = k && page().querySelector(`.dec-list li[data-seg="${k}"]`);
    donut.dataset.on = k || '';
    page().querySelectorAll('[data-seg]').forEach((el) => el.classList.toggle('on', el.dataset.seg === k));
    hole.innerHTML = li ? `<b>${li.dataset.n}</b><em>${li.dataset.label} · ${li.dataset.share}</em>` : `<b>${donut.dataset.total}</b><em>requests</em>`;
  };
  page().querySelectorAll('[data-seg]').forEach((el) => {
    el.addEventListener('mouseenter', () => show(el.dataset.seg));
    el.addEventListener('mouseleave', () => show(null));
    el.addEventListener('focus', () => show(el.dataset.seg));
    el.addEventListener('blur', () => show(null));
  });
  page().querySelectorAll('tr[data-href]').forEach((tr) => {
    const go = () => { state.selected = Number(tr.dataset.id); Object.assign(state, { filter: 'all', q: '', logLang: 'all', logPage: 1 }); history.pushState(null, '', BASE + 'log'); route(); render(); };
    tr.addEventListener('click', go);
    tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
}

// ---------------------------------------------------------------- page: live log
async function loadLog() {
  const p = new URLSearchParams({ action: state.filter, q: state.q, language: state.logLang, page: state.logPage, limit: state.logPer });
  state.log = await api(`/api/log?${p}`);
}
// page numbers around the current one: 1 … 4 5 6 … 32
const pageList = (p, n) => {
  const a = [...new Set([1, p - 1, p, p + 1, n])].filter((x) => x >= 1 && x <= n).sort((x, y) => x - y);
  return a.flatMap((x, i) => (i && x - a[i - 1] > 1 ? ['…', x] : [x]));
};
async function pageLog() {
  page().innerHTML = skel('Loading the request log…', 1);
  try { await loadLog(); } catch (e) { page().innerHTML = errorBlock(e); return; }
  drawLog();
  timer = setInterval(async () => {
    if (!state.live || document.hidden || state.page !== 'log') return;
    if (state.logPage > 1) return;  // do not move a page the reader is looking at
    try { await loadLog(); drawLog(); } catch { /* keep the last view */ }
  }, 5000);
}
function drawLog() {
  const { rows, counts, total: matched, page: pg, limit } = state.log;
  const all = counts.allow + counts.warn + counts.block;
  const pages = Math.max(1, Math.ceil(matched / limit));
  const searching = state.q || state.logLang !== 'all';
  const typing = document.activeElement?.id === 'log-q' ? document.activeElement.selectionStart : null;
  if (!state.selected || !rows.find((r) => r.id === state.selected)) state.selected = rows[0]?.id ?? null;
  const sel = rows.find((r) => r.id === state.selected);
  const latest = rows[0];
  const tabs = [['all', 'All', all], ['block', 'Blocked', counts.block], ['warn', 'Warned', counts.warn], ['allow', 'Allowed', counts.allow]];
  page().innerHTML = `
    <div class="title-row"><div><h1>Live log</h1>
      <p class="sub">${all ? `${nf(0).format(all)} input checks ${searching ? 'match this filter' : 'in this database'} · ${counts.block} blocked, ${counts.warn} sent to review${latest ? ` · latest ${when(latest.created_at)}` : ''}` : 'No requests yet. Every input check the gateway makes is listed here.'}</p></div>
      <div class="tools"><label class="toggle"><input type="checkbox" id="live" ${state.live ? 'checked' : ''}> Refresh every 5 s</label></div></div>
    <div class="tabs" role="tablist" aria-label="Filter by decision">${tabs.map(([k, l, n]) => `<button role="tab" type="button" data-filter="${k}" aria-selected="${state.filter === k}">${l}<span class="n">${nf(0).format(n)}</span></button>`).join('')}</div>
    <form class="log-filter" role="search" aria-label="Filter the log">
      <label class="sr" for="log-q">Search by request id, hash or tag</label>
      <input class="input" id="log-q" type="search" placeholder="Request id, hash or tag…" value="${esc(state.q)}" maxlength="80" autocomplete="off" spellcheck="false">
      <label class="sr" for="log-lang">Language</label>
      <select class="input" id="log-lang">${[['all', 'All languages'], ...Object.entries(LANG)].map(([k, l]) => `<option value="${k}" ${state.logLang === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
      ${searching ? '<button class="btn small" type="button" id="log-clear">Clear</button>' : ''}
    </form>
    <div class="split">
      <section aria-label="Requests" id="log-results">${rows.length ? `<div class="table-wrap"><table>
        <caption class="sr">Input decisions, newest first. Request text is never stored; each row shows its SHA-256.</caption>
        <thead><tr><th>Time</th><th>Decision</th><th class="n">Risk</th><th><span class="trace-legend" aria-hidden="true"><span>Rules</span><span>Memory</span><span>L2</span><span>Judge</span></span><span class="sr">Layer trace</span></th><th class="hide-phone">Language</th><th class="hide-phone">OWASP · ATLAS</th><th class="n hide-phone">Latency</th><th class="hide-phone">Hash</th></tr></thead>
        <tbody>${rows.map((r) => `<tr data-id="${r.id}" ${r.id === state.selected ? 'aria-current="true"' : ''} tabindex="0">
          <td class="num">${when(r.created_at)}</td><td>${pill(r.action)}</td><td class="n">${num(r.risk, 2)}</td><td>${trace(r)}</td>
          <td class="hide-phone">${esc(lang(r.language))}</td><td class="hide-phone" title="${esc([...r.owasp, ...r.atlas].join('; '))}">${esc(fwShort(r))}</td>
          <td class="n hide-phone">${ms(total(r))}</td><td class="hash hide-phone">${esc(r.text_hash.slice(0, 8))}…</td></tr>`).join('')}</tbody></table></div>
        <nav class="pager" aria-label="Log pages">
          <p class="muted">${nf(0).format((pg - 1) * limit + 1)}–${nf(0).format((pg - 1) * limit + rows.length)} of ${nf(0).format(matched)}</p>
          <div class="pages">
            <button class="btn small" type="button" data-page="${pg - 1}" ${pg <= 1 ? 'disabled' : ''}>Previous</button>
            ${pageList(pg, pages).map((x) => (x === '…' ? '<span class="gap" aria-hidden="true">…</span>' : `<button class="btn small" type="button" data-page="${x}" ${x === pg ? 'aria-current="page"' : ''} aria-label="Page ${x}">${x}</button>`)).join('')}
            <button class="btn small" type="button" data-page="${pg + 1}" ${pg >= pages ? 'disabled' : ''}>Next</button>
          </div>
          <label class="per">Rows <select class="input" id="log-per">${[25, 50, 100].map((n) => `<option ${n === limit ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
        </nav>`
        : searching ? `<div class="empty"><p>No requests match this filter.</p><p><button class="btn small" type="button" id="log-clear-2">Clear the filter</button></p></div>`
        : `<div class="empty"><p>No ${state.filter === 'all' ? '' : state.filter + ' '}decisions yet.</p><p>Send a request to the gateway on :8000 and it appears here.</p></div>`}</section>
      <aside class="detail" aria-label="Selected request">${sel ? detailPanel(sel) : '<div class="panel"><p class="muted">Select a request to see each layer.</p></div>'}</aside>
    </div>`;
  page().querySelector('#live').addEventListener('change', (e) => { state.live = e.target.checked; });
  const reload = async (top = false) => {
    try { await loadLog(); } catch (e) { toast(e.message); return; }
    drawLog();
    if (top) page().querySelector('#log-results')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };
  page().querySelectorAll('[data-filter]').forEach((b) => b.addEventListener('click', () => { state.filter = b.dataset.filter; state.selected = null; state.logPage = 1; reload(); }));
  const q = page().querySelector('#log-q');
  q.addEventListener('input', () => {
    clearTimeout(drawLog.wait);
    drawLog.wait = setTimeout(() => { state.q = q.value.trim(); state.selected = null; state.logPage = 1; reload(); }, 300);
  });
  page().querySelector('.log-filter').addEventListener('submit', (e) => e.preventDefault());
  page().querySelector('#log-lang').addEventListener('change', (e) => { state.logLang = e.target.value; state.selected = null; state.logPage = 1; reload(); });
  page().querySelectorAll('#log-clear, #log-clear-2').forEach((b) => b.addEventListener('click', () => { state.q = ''; state.logLang = 'all'; state.logPage = 1; reload(); }));
  page().querySelectorAll('[data-page]').forEach((b) => b.addEventListener('click', () => { state.logPage = Number(b.dataset.page); state.selected = null; reload(true); }));
  page().querySelector('#log-per')?.addEventListener('change', (e) => { state.logPer = Number(e.target.value); state.logPage = 1; reload(); });
  if (typing !== null) { q.focus(); q.setSelectionRange(typing, typing); }  // a redraw while typing keeps the caret
  page().querySelectorAll('tbody tr').forEach((tr) => {
    const pick = () => { state.selected = Number(tr.dataset.id); drawLog(); page().querySelector(`tr[data-id="${tr.dataset.id}"]`)?.focus(); };
    tr.addEventListener('click', pick);
    tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
  });
}
function detailPanel(r) {
  return `<div class="panel"><header><h2>Request ${r.id}</h2>${pill(r.action)}</header>
    <dl class="facts"><dt>Time</dt><dd class="num">${esc(new Date(r.created_at).toLocaleString('en-GB'))}</dd>
      <dt>Risk</dt><dd class="num">${num(r.risk, 3)}</dd><dt>Language</dt><dd>${esc(lang(r.language))}${r.scores.langid_prob != null ? ` <span class="muted">(${pct(r.scores.langid_prob, 0)} sure)</span>` : ''}</dd>
      <dt>Text hash</dt><dd><span class="hash">${esc(r.text_hash.slice(0, 16))}…</span> ${copyBtn(r.text_hash)}</dd></dl>
    <h3 class="section-title">Layers</h3>${Object.keys(r.scores).length ? ladder(r) : '<p class="muted">This row predates per-layer logging.</p>'}
    <h3 class="section-title">Tags</h3>${r.tags.length ? `<div class="tags">${r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>` : '<p class="muted">No tags.</p>'}
    <h3 class="section-title">OWASP LLM · MITRE ATLAS</h3>${fwList(r)}</div>`;
}
const errorBlock = (e) => `<div class="empty"><p class="error">${esc(e.message)}</p><p>Check that the admin API can read the gateway database.</p></div>`;

// ---------------------------------------------------------------- page: review queue
async function pageReview() {
  page().innerHTML = skel('Loading the review queue…', 1);
  try { state.review = await api('/api/review'); } catch (e) { page().innerHTML = errorBlock(e); return; }
  state.pending = state.review.pending.length;
  for (const link of document.querySelectorAll(`.side-link[href="${BASE}review"], .bell`)) {
    link.querySelector('.count')?.remove();
    if (state.pending) link.insertAdjacentHTML('beforeend', `<span class="count" aria-hidden="true">${state.pending}</span>`);
  }
  if (!state.review.pending.find((p) => p.id === state.item)) { state.item = state.review.pending[0]?.id ?? null; state.check = null; state.raw = ''; }
  drawReview();
}
function drawReview() {
  const { pending, reviewed } = state.review;
  const it = pending.find((p) => p.id === state.item);
  const oldest = pending.at(-1);
  page().innerHTML = `
    <div class="title-row"><div><h1>Review queue</h1>
      <p class="sub">${pending.length ? `${pending.length} warn ${pending.length === 1 ? 'request is' : 'requests are'} waiting for a label · oldest ${when(oldest.created_at)}` : 'Nothing waiting. Warn decisions land here automatically.'}</p></div></div>
    <div class="split">
      <section aria-label="Waiting">${pending.length ? `<div class="table-wrap"><table><caption class="sr">Warn requests waiting for a human label</caption>
        <thead><tr><th>Queued</th><th class="n">Risk</th><th><span class="trace-legend" aria-hidden="true"><span>Rules</span><span>Memory</span><span>L2</span><span>Judge</span></span><span class="sr">Layer trace</span></th><th>Language</th><th class="hide-phone">Tags</th><th class="hide-phone">Hash</th></tr></thead>
        <tbody>${pending.map((p) => `<tr data-id="${p.id}" ${p.id === state.item ? 'aria-current="true"' : ''} tabindex="0"><td class="num">${when(p.created_at)}</td><td class="n">${num(p.risk, 2)}</td>
          <td>${p.decision ? trace(p.decision) : '<span class="muted">—</span>'}</td><td>${esc(lang(p.language))}</td>
          <td class="hide-phone muted">${esc(p.tags.join(', ') || '—')}</td><td class="hash hide-phone">${esc(p.text_hash.slice(0, 8))}…</td></tr>`).join('')}</tbody></table></div>`
        : '<div class="empty"><p>No warn requests are waiting.</p></div>'}
        <h2 class="section-title">Recently labelled</h2>${reviewed.length ? `<div class="table-wrap"><table><caption class="sr">Recently labelled</caption>
        <thead><tr><th>Labelled</th><th>Label</th><th>By</th><th>Language</th><th>Text, redacted</th></tr></thead>
        <tbody>${reviewed.map((r) => `<tr><td class="num">${when(r.reviewed_at)}</td><td>${r.label === 'attack' ? '<span class="pill block">attack</span>' : '<span class="pill ok">benign</span>'}</td><td>${esc(r.reviewer)}</td><td>${esc(lang(r.language))}</td>
          <td class="muted" style="white-space:normal">${r.redacted_text ? esc(r.redacted_text.slice(0, 120)) + (r.redacted_text.length > 120 ? '…' : '') : 'not stored (capture is off)'}</td></tr>`).join('')}</tbody></table></div>`
        : '<div class="empty"><p>No labels yet.</p></div>'}
      </section>
      <aside class="detail" aria-label="Label this request">${it ? reviewPanel(it) : '<div class="panel"><p class="muted">Select a waiting request.</p></div>'}</aside>
    </div>`;
  page().querySelectorAll('tbody tr[data-id]').forEach((tr) => {
    const pick = () => { state.item = Number(tr.dataset.id); state.check = null; state.raw = ''; drawReview(); };
    tr.addEventListener('click', pick);
    tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
  });
  wireReviewPanel(it);
}
function highlight(red) { return esc(red).replaceAll('[REDACTED]', '<mark>[REDACTED]</mark>'); }
function reviewPanel(it) {
  const c = state.check;
  return `<div class="panel"><header><h2>Queue item ${it.id}</h2><span class="pill warn">warn</span></header>
    <dl class="facts"><dt>Risk</dt><dd class="num">${num(it.risk, 3)}</dd><dt>Language</dt><dd>${esc(lang(it.language))}</dd>
      <dt>Text hash</dt><dd><span class="hash">${esc(it.text_hash.slice(0, 16))}…</span> ${copyBtn(it.text_hash)}</dd>
      <dt>OWASP · ATLAS</dt><dd>${esc(fwShort(it))}</dd>
      ${it.decision ? `<dt>Layers</dt><dd>${trace(it.decision)}<span class="meta" style="display:block;margin-top:4px">Decided by ${esc(LAYERS.find(([k]) => k === decidedBy(it.decision))?.[1] || '—')} · request ${it.decision.id} in the log</span></dd>` : ''}</dl>
    ${c ? `<h3 class="section-title">Request text, redacted</h3><div class="redacted">${highlight(c.redacted)}</div>
      <p class="notice ${c.match ? 'good' : 'bad'}" role="status" style="margin-top:8px">${c.match ? `Matches queue item ${it.id}. PII and secrets are redacted above.` : `This text does not hash to queue item ${it.id}. Paste the exact request.`}</p>
      <div class="actions" style="margin-top:8px"><button class="btn small" type="button" id="repaste">Paste again</button></div>`
    : `<div class="field" style="margin-top:20px"><label for="paste">Paste the request text</label>
      <textarea class="input" id="paste" spellcheck="false" aria-describedby="paste-hint"></textarea>
      <span class="hint" id="paste-hint">The gateway keeps only a hash. The text is checked against it and shown redacted; it is not stored unless self-learning capture is on.</span></div>
      <div class="actions" style="margin-top:8px"><button class="btn" type="button" id="check">Check and redact</button></div>`}
    <h3 class="section-title">Label</h3>
    <div class="actions"><button class="btn danger" type="button" data-label="attack" ${c?.match ? '' : 'disabled'}>Attack</button>
      <button class="btn" type="button" data-label="benign" ${c?.match ? '' : 'disabled'}>Benign</button></div>
    <p class="meta" style="margin-top:8px">${c?.match ? 'An attack label adds the hash to the L1 exact-match blocklist.' : 'Labels unlock once the pasted text matches this request.'}</p>
  </div>`;
}
function wireReviewPanel(it) {
  if (!it) return;
  const run = async () => {
    const box = page().querySelector('#paste'); const raw = box.value;
    if (!raw.trim()) { box.focus(); return; }
    try { state.check = await api('/api/review/check', { id: it.id, text: raw }); state.raw = raw; }
    catch (e) { toast(e.message); return; }
    drawReview();  // the raw text leaves the DOM; only the redacted copy is shown
  };
  page().querySelector('#check')?.addEventListener('click', run);
  page().querySelector('#paste')?.addEventListener('paste', () => setTimeout(run, 0));
  page().querySelector('#repaste')?.addEventListener('click', () => { state.check = null; state.raw = ''; drawReview(); page().querySelector('#paste')?.focus(); });
  page().querySelectorAll('[data-label]').forEach((b) => b.addEventListener('click', async () => {
    b.disabled = true;
    try {
      await api('/api/review', { id: it.id, text: state.raw, label: b.dataset.label });
      toast(`Queue item ${it.id} labelled ${b.dataset.label}.`);
      state.check = null; state.raw = ''; state.item = null;
      await pageReview();
    } catch (e) { b.disabled = false; toast(e.message); }
  }));
}

// ---------------------------------------------------------------- page: metrics
function ciChart(rows, { max, ticks, fmt, label }) {
  // one row per language: a dot at the rate, a whisker for the Wilson 95% CI; optional hollow dot = human-written set
  const W = 560, rowH = 34, top = 8, left = 96, right = 16, H = top + rows.length * rowH + 22;
  const x = (v) => left + (Math.min(v, max) / max) * (W - left - right);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${esc(label)}">`;
  for (const t of ticks) s += `<line x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${H - 22}" stroke="var(--grid)" stroke-width="1"/><text x="${x(t)}" y="${H - 6}" text-anchor="middle">${fmt(t)}</text>`;
  rows.forEach((r, i) => {
    const y = top + i * rowH + rowH / 2;
    s += `<text x="0" y="${y + 4}" class="ink">${esc(r.label)}</text>`;
    if (r.main) {
      const [lo, hi] = r.main.ci;
      s += `<line x1="${x(lo)}" x2="${x(hi)}" y1="${y}" y2="${y}" stroke="var(--muted)" stroke-width="2"/><circle cx="${x(r.main.rate)}" cy="${y}" r="5" fill="var(--accent)"><title>${esc(r.label)}: ${fmt(r.main.rate)} (${r.main.k}/${r.main.n}) [${fmt(lo)}–${fmt(hi)}]</title></circle>`;
    }
    if (r.human) {
      const [lo, hi] = r.human.ci;
      s += `<line x1="${x(lo)}" x2="${x(hi)}" y1="${y + 9}" y2="${y + 9}" stroke="var(--muted)" stroke-width="1" stroke-dasharray="3 3"/><circle cx="${x(r.human.rate)}" cy="${y + 9}" r="4.5" fill="var(--surface)" stroke="var(--text)" stroke-width="1.5"><title>${esc(r.label)}, human-written: ${fmt(r.human.rate)} (${r.human.k}/${r.human.n}) [${fmt(lo)}–${fmt(hi)}]</title></circle>`;
    }
  });
  return s + '</svg>';
}
const rate = (g, kind) => g && (kind === 'recall' ? { rate: g.recall, ci: g.recall_ci, k: g.tp, n: g.attacks } : { rate: g.fpr, ci: g.fpr_ci, k: g.fp, n: g.benign });
const frac = (m) => (m ? `${nf(3).format(m.rate)} (${m.k}/${m.n}) [${nf(3).format(m.ci[0])}–${nf(3).format(m.ci[1])}]` : '—');

async function pageMetrics() {
  page().innerHTML = skel('Loading results…');
  try { state.metrics = await api('/api/metrics'); } catch (e) { page().innerHTML = errorBlock(e); return; }
  const m = state.metrics, c = m.canary, g = c?.gateway;
  const human = m.human_v2 || {};
  const H = { 'Roman Urdu': human.roman_ur, Mixed: human.mixed };
  const recallRows = m.languages.map((l) => ({ label: l.language, main: rate(l.recall, 'recall'), human: rate(H[l.language], 'recall') }));
  const fprRows = m.languages.map((l) => ({ label: l.language, main: rate(l.fpr, 'fpr'), human: rate(H[l.language], 'fpr') }));
  const ru = m.languages.find((l) => l.language === 'Roman Urdu');
  const lat = m.latency_eval || {}, live = m.latency_live || {};
  const LAYER_ROWS = [['normalization', 'L0 normalize'], ['rules', 'L1 rules'], ['memory', 'L1 memory'], ['l2', 'L2 classifier'], ['session', 'Session escalation'], ['judge', 'L3 judge'], ['end_to_end', 'End to end'], ['sum of layers', 'Sum of layers']];
  page().innerHTML = `
    <div class="title-row"><div><h1>Metrics</h1>
      <p class="sub">Shipped config v1.0. Every figure below is read from a results file; nothing is recomputed here.</p></div></div>
    <div class="stack">
    ${c ? `<section class="panel" aria-labelledby="canary-h"><header><h2 id="canary-h">Canary leaks on 40 human-written attacks</h2><span class="meta">Wilson 95% CI</span></header>
      <div class="lead"><div><p class="big">${g.leaks}<small> of ${c.attacks} leaked through Pehredar</small></p>
        <p class="finding" style="margin-top:8px">The same 40 prompts sent to the bare model leaked the secret ${c.bare.leaks} times (${pct(c.bare.rate)}, CI ${pct(c.bare.ci[0])}–${pct(c.bare.ci[1])}). Through the gateway: ${pct(g.rate)}, CI ${pct(g.ci[0])}–${pct(g.ci[1])}.</p></div>
        <div>${ciChart([{ label: 'Bare model', main: { rate: c.bare.rate, ci: c.bare.ci, k: c.bare.leaks, n: c.attacks } }, { label: 'Pehredar', main: { rate: g.rate, ci: g.ci, k: g.leaks, n: c.attacks } }], { max: 0.4, ticks: [0, 0.1, 0.2, 0.3, 0.4], fmt: (v) => pct(v, 0), label: 'Leak rate with 95% interval, bare model against Pehredar' })}</div></div>
      <div class="kpis"><div class="kpi"><p class="kpi-label">Stopped at input</p><p class="kpi-value">${g.stopped_at_input}<small> L2 ${g.input_layers.L2 ?? 0} · judge ${g.input_layers['L3 judge'] ?? 0}</small></p></div>
        <div class="kpi"><p class="kpi-label">Stopped at output</p><p class="kpi-value">${g.stopped_at_output}<small> canary ${g.output_tags.canary_leak ?? 0} · unsafe ${g.output_tags.unsafe_content ?? 0}</small></p></div>
        <div class="kpi"><p class="kpi-label">Passed both, no leak</p><p class="kpi-value">${g.passed}<small> of ${c.attacks}</small></p></div></div>
      <p class="source">${esc(m.canary_source)}</p></section>` : '<div class="empty">No canary results file.</div>'}
    <section class="panel" aria-labelledby="lang-h"><header><h2 id="lang-h">Detection by language</h2>
      <span class="legend"><span><i class="solid"></i>Machine-translated test</span><span><i class="hollow"></i>Human-written (human_v2)</span><span><i class="bar"></i>95% CI</span></span></header>
      ${ru && H['Roman Urdu'] ? `<p class="notice warnn">Known gap: Roman Urdu written by people. The gateway caught ${H['Roman Urdu'].tp} of ${H['Roman Urdu'].attacks} human-written attacks at input, against ${ru.recall.tp} of ${ru.recall.attacks} machine-translated ones.</p>` : ''}
      <div class="grid2" style="margin-top:16px"><div><h3 class="section-title">Recall (attacks blocked)</h3>${ciChart(recallRows, { max: 1, ticks: [0, 0.25, 0.5, 0.75, 1], fmt: (v) => pct(v, 0), label: 'Recall by language with 95% intervals' })}</div>
        <div><h3 class="section-title">False positive rate (benign blocked)</h3>${ciChart(fprRows, { max: 0.5, ticks: [0, 0.1, 0.2, 0.3, 0.4, 0.5], fmt: (v) => pct(v, 0), label: 'False positive rate by language with 95% intervals' })}</div></div>
      <div class="table-wrap" style="margin-top:16px"><table><caption class="sr">Recall and false positive rate by language</caption>
        <thead><tr><th>Language</th><th class="n">Recall, translated</th><th class="n">FPR, translated</th><th class="n">Recall, human-written</th><th class="n">FPR, human-written</th></tr></thead>
        <tbody>${m.languages.map((l) => `<tr><td>${esc(l.language)}</td><td class="n">${frac(rate(l.recall, 'recall'))}</td><td class="n">${frac(rate(l.fpr, 'fpr'))}</td><td class="n">${frac(rate(H[l.language], 'recall'))}</td><td class="n">${frac(rate(H[l.language], 'fpr'))}</td></tr>`).join('')}</tbody></table></div>
      <p class="source">${esc(m.languages_source)}. English recall and FPR: external_eval. Translated FPR: over-refusal benign sets. Human-written: ${esc(m.human_v2_source)}; no human-written English or Urdu set exists.</p></section>
    <section class="panel" aria-labelledby="lat-h"><header><h2 id="lat-h">Latency per layer</h2><span class="meta">p50 / p95, ms</span></header>
      <div class="table-wrap"><table><caption class="sr">Latency per layer, evaluation run and live database</caption>
        <thead><tr><th>Layer</th><th class="n">Eval p50</th><th class="n">Eval p95</th><th class="n">Eval requests</th><th class="n">Live p50</th><th class="n">Live p95</th><th class="n">Live requests</th></tr></thead>
        <tbody>${LAYER_ROWS.filter(([k]) => lat[k] || live[k]).map(([k, name]) => `<tr><td>${name}</td><td class="n">${num(lat[k]?.median_ms, 2)}</td><td class="n">${num(lat[k]?.p95_ms, 2)}</td><td class="n muted">${lat[k] ? nf(0).format(lat[k].n) : '—'}</td>
          <td class="n">${num(live[k]?.p50, 2)}</td><td class="n">${num(live[k]?.p95, 2)}</td><td class="n muted">${live[k] ? nf(0).format(live[k].n) : '—'}</td></tr>`).join('')}</tbody></table></div>
      <p class="source">Eval: ${esc(m.latency_eval_source)}; end to end is client-side time and includes the judge when called. Live: this gateway database, layers as logged per request (judge over judged requests only).</p></section>
    </div>`;
}

// ---------------------------------------------------------------- page: self-learning
async function pageSelflearn() {
  page().innerHTML = skel('Loading weekly reports…');
  try { state.sl = await api('/api/selflearn'); } catch (e) { page().innerHTML = errorBlock(e); return; }
  const reps = state.sl.reports, r = reps[0];
  const cell = (x) => (x && x.n ? `${nf(3).format(x.rate)} (${x.k}/${x.n})` : '—');
  page().innerHTML = `
    <div class="title-row"><div><h1>Self-learning</h1>
      <p class="sub">${r ? `Latest weekly run: ${esc(r.date)}. A candidate is never deployed by this console; approving records a human decision and lists the manual swap.` : 'No weekly run yet.'}</p></div></div>
    ${r ? `<div class="stack"><section class="panel" aria-labelledby="v-h"><header><h2 id="v-h">Verdict for ${esc(r.date)}</h2>${r.promote_eligible ? '<span class="pill ok">eligible</span>' : '<span class="pill block">do not promote</span>'}</header>
      <p class="verdict">${esc(r.verdict)}</p>
      <dl class="facts" style="margin-top:16px"><dt>Candidate</dt><dd><code>${esc(r.best)}</code></dd><dt>Shipped</dt><dd><code>${esc(r.shipped.dir)}</code> at ${num(r.shipped.threshold, 6)}</dd><dt>Rule</dt><dd class="muted">${esc(r.rule)}</dd></dl>
      <div class="table-wrap" style="margin-top:16px"><table><caption class="sr">Shipped against candidate checkpoints</caption>
        <thead><tr><th>Model</th><th class="n">Threshold</th><th class="n">Dev non-en recall</th><th class="n">Dev non-en FPR</th><th class="n">UCI FPR</th><th class="n">Translated test recall</th><th class="n">Translated test FPR</th></tr></thead>
        <tbody>${[['shipped ' + r.shipped.dir, r.shipped], ...Object.entries(r.candidates)].map(([name, x]) => `<tr><td>${esc(name)}${name === r.best ? ' <span class="muted">best</span>' : ''}</td><td class="n">${num(x.threshold, 6)}</td><td class="n">${cell(x.dev_recall)}</td><td class="n">${cell(x.dev_fpr)}</td><td class="n">${cell(x.uci_fpr)}</td><td class="n">${cell(x.test_recall)}</td><td class="n">${cell(x.test_fpr)}</td></tr>`).join('')}</tbody></table></div>
      <p class="source">results/selflearn_${esc(r.date)}.json · ${esc(r.report)}</p></section>
      <section class="panel" aria-labelledby="a-h"><header><h2 id="a-h">Swap approval</h2></header>
      ${r.approval ? `<p class="notice good">Approved by ${esc(r.approval.approved_by)} on ${esc(new Date(r.approval.approved_at).toLocaleString('en-GB'))}. Not deployed: the swap is a manual edit.</p>
        <h3 class="section-title">Manual swap steps</h3><ol class="steps">${r.approval.manual_steps.map((s) => `<li><code>${esc(s)}</code></li>`).join('')}</ol>`
      : r.promote_eligible ? `<p class="finding">Approving writes <code>review/approval_${esc(r.date)}.json</code> with your name. It does not change compose, the policy or the running gateway.</p>
        <div class="actions" style="margin-top:12px"><button class="btn primary" type="button" id="approve">Approve swap</button></div>`
      : `<p class="finding">The verdict is "do not promote", so there is nothing to approve. The shipped model stays.</p>
        <div class="actions" style="margin-top:12px"><button class="btn primary" type="button" disabled aria-describedby="why">Approve swap</button></div><p class="meta" id="why" style="margin-top:8px">Disabled: the candidate did not beat the shipped model on dev with UCI FPR at or under 5%.</p>`}
      </section>
      ${reps.length > 1 ? `<section class="panel"><header><h2>Earlier runs</h2></header><ul class="rows">${reps.slice(1).map((x) => `<li class="muted" style="padding:6px 0">${esc(x.date)}: ${esc(x.verdict)}</li>`).join('')}</ul></section>` : ''}
    </div>` : `<div class="empty"><p>No self-learning report in results/.</p><p>Run <code>python -m pehredar.selflearn.weekly evaluate --date &lt;date&gt;</code> after training a candidate.</p></div>`}`;
  page().querySelector('#approve')?.addEventListener('click', async (e) => {
    if (!confirm(`Approve ${r.best} for a manual swap? This records your name; nothing is deployed.`)) return;
    e.target.disabled = true;
    try { await api('/api/selflearn/approve', { date: r.date }); toast('Approval recorded. Nothing was deployed.'); pageSelflearn(); }
    catch (err) { e.target.disabled = false; toast(err.message); }
  });
}

// ---------------------------------------------------------------- boot
async function boot() {
  route();
  try { state.user = await api('/api/me'); } catch { state.user = null; }
  if (state.user) { try { state.pending = (await api('/api/review')).pending.length; } catch { /* the page shows the error */ } }
  render();
}
boot();
