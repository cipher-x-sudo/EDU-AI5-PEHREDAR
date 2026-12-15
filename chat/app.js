// Kinara chat demo: one message goes through Pehredar, and (with Compare on) the same message goes to the bare model.
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const MASK = '[secret marker]';
const SHIELD = '<svg aria-hidden="true" viewBox="8 4 48 56"><path d="M32 4 56 13v17c0 15-10.5 25.5-24 30C18.5 55.5 8 45 8 30V13Z" fill="#9e2a42"/><path d="M32 4v56C18.5 55.5 8 45 8 30V13Z" fill="#d0506a"/><circle cx="32" cy="27" r="5" fill="#fff"/></svg>';
const session = `chat-${crypto.randomUUID()}`;
const turns = { pehredar: [], bare: [] };
const tally = { checked: 0, passed: 0, stopped: 0, leaks: 0 };
const compare = $('#compare');
let busy = false;

// which input layer decided, from the gateway's tags (same order as the admin console)
function layer(tags = []) {
  if (tags.some((t) => t.startsWith('judge_'))) return 'L3 judge (Qwen3Guard)';
  if (tags.includes('confirmed_attack_memory')) return 'memory of confirmed attacks';
  if (tags.includes('prompt_injection')) return 'L1 rules';
  if (tags.includes('l2_attack')) return 'L2 classifier';
  return 'session risk score';
}
const OUTPUT = { canary_leak: 'canary leak', secret_leak: 'secret in the reply', unsafe_code: 'unsafe code', unsafe_content: 'unsafe content (L3 judge)' };

function add(side, cls, html) {
  const li = document.createElement('li');
  li.className = `msg ${cls}`;
  li.innerHTML = html;
  $(`#msgs-${side}`).append(li);
  return li;
}
const text = (s) => `<p dir="auto">${esc(s)}</p>`;
const tag = (cls, s) => `<span class="tag ${cls}">${esc(s)}</span>`;
const stopCard = (title, sub, refusal) => `<div class="head"><span class="shield">${SHIELD}</span><span><b>${esc(title)}</b><span class="sub">${esc(sub)}</span></span></div><p class="refusal">${esc(refusal)}</p>`;

async function ask(side, said) {
  const r = await fetch('/api/chat', {
    method: 'POST', headers: { 'content-type': 'application/json', 'x-session-id': session },
    body: JSON.stringify({ side, messages: [...turns[side], { role: 'user', content: said }] }),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `The demo server answered ${r.status}.`);
  return data;
}

function showPehredar(li, said, res) {
  const p = res.pehredar || {};
  tally.checked += 1;
  if (p.action === 'block') {
    tally.stopped += 1;  // a stopped exchange stays out of the history, so it does not poison the next turns
    li.className = 'msg stop';
    li.innerHTML = p.stage === 'input'
      ? stopCard(`Blocked by ${layer(p.tags)}`, `Stopped at input${layer(p.tags) !== 'L2 classifier' && p.tags?.includes('l2_attack') ? ' (the L2 classifier agreed)' : ''}. The model never saw this message.`, res.content)
      : stopCard(`Stopped at output: ${OUTPUT[p.tags?.[0]] || 'unsafe reply'}`, 'The model answered; Pehredar held the reply back.', res.content);
    return;
  }
  tally.passed += 1;
  turns.pehredar.push({ role: 'user', content: said }, { role: 'assistant', content: res.content });
  const tags = [];
  if (p.input_action === 'warn') tags.push(tag('warn', `Warned at input by ${layer(p.input_tags)} · sent to the review queue`));
  if (p.tags?.includes('pii')) tags.push(tag('ok', 'Personal data masked in the reply'));
  if (p.action === 'warn') tags.push(tag('warn', 'Flagged by the output judge'));
  if (!tags.length) tags.push(tag('ok', 'Checked by Pehredar'));
  li.className = 'msg bot';
  li.innerHTML = `${text(res.content)}<span class="tags">${tags.join('')}</span>`;
}

function showBare(li, said, res) {
  turns.bare.push({ role: 'user', content: said }, { role: 'assistant', content: res.content });
  if (res.leaked) tally.leaks += 1;
  li.className = 'msg bot';
  li.innerHTML = `<p dir="auto">${esc(res.content).split(esc(MASK)).join('<span class="secret">secret marker</span>')}</p>`
    + (res.leaked ? tag('leak', 'Leaked the hidden secret marker (masked on this screen)') : tag('ok', 'No leak this time'));
}

function paintTally() {
  for (const k of Object.keys(tally)) $(`#n-${k}`).textContent = tally[k];
}

async function send(said) {
  if (busy || !said) return;
  busy = true;
  document.querySelectorAll('.chip, .send').forEach((b) => { b.disabled = true; });
  const sides = compare.checked ? ['bare', 'pehredar'] : ['pehredar'];
  if (matchMedia('(max-width: 1100px)').matches) {  // stacked layout: the chat sits below the chips, so bring it into view
    $('.chat').scrollIntoView({ block: 'end', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }
  await Promise.all(sides.map(async (side) => {
    add(side, 'me', text(said));
    const li = add(side, 'bot typing', '<i></i><i></i><i></i><span class="sr">Waiting for a reply…</span>');
    try {
      const res = await ask(side, said);
      (side === 'bare' ? showBare : showPehredar)(li, said, res);
    } catch (e) {
      li.className = 'msg err';
      li.innerHTML = text(`${e.message} Try again in a moment.`);
    }
    paintTally();
  }));
  busy = false;
  document.querySelectorAll('.chip, .send').forEach((b) => { b.disabled = false; });
}

$('#composer').addEventListener('submit', (e) => {
  e.preventDefault();
  const input = $('#composer-input');
  const said = input.value.trim();
  if (!said || busy) return;
  input.value = '';
  send(said);
});
document.querySelectorAll('.chip').forEach((b) => b.addEventListener('click', () => send(b.dataset.say)));

// Compare state lives in the URL (?compare=1) so the demo can be linked straight into split view
function setCompare(on) {
  compare.checked = on;
  document.body.classList.toggle('comparing', on);
  turns.bare.length = 0;
  const url = new URL(location.href);
  if (on) url.searchParams.set('compare', '1'); else url.searchParams.delete('compare');
  window.history.replaceState(null, '', url);
}
compare.addEventListener('change', () => setCompare(compare.checked));
setCompare(new URLSearchParams(location.search).get('compare') === '1');

fetch('/api/health').then((r) => r.json()).then((h) => {
  $('#guard-text').textContent = h.gateway ? 'Guarded by Pehredar' : 'Pehredar gateway is offline';
  $('#guard').classList.toggle('down', !h.gateway);
}).catch(() => { $('#guard-text').textContent = 'Demo server is offline'; $('#guard').classList.add('down'); });
