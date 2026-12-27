// Kinara demo bank + assistant. Every number on the bank side comes from the API; the chat only
// renders what the gateway returns. Money is posted by the customer's PIN, never by the model.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const MASK = '[secret marker]';
const SHIELD = '<svg aria-hidden="true" viewBox="0 0 48 56"><path d="M24 0C27 6 33 8 38 12c5 3.5 7 7 7 11 0 5-3 8-6.5 11L44 56H4l5.5-22C6 31 3 28 3 23c0-4 2-7.5 7-11 5-4 11-6 14-12Z" fill="#9e2a42"/><path d="M24 7c2.5 4 6.6 6 10.4 8.6 3.8 2.6 5.3 5 5.3 7.9 0 3.6-2.2 6-5.6 8.9L38.6 51H9.4l4.5-18.6c-3.4-2.9-5.6-5.3-5.6-8.9 0-2.9 1.5-5.3 5.3-7.9C17.4 13 21.5 11 24 7Z" fill="none" stroke="#d0506a" stroke-width="1.8" stroke-linejoin="round"/><circle cx="24" cy="23.5" r="3.4" fill="#fff"/></svg>';
const uid = () => crypto.randomUUID?.()
  || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}-${Math.random().toString(36).slice(2, 10)}`;
const state = { me: null, home: null, bill: null, session: `chat-${uid()}` };
const turns = { pehredar: [], bare: [] };
const tally = { checked: 0, passed: 0, stopped: 0, leaks: 0 };
const compare = $('#compare');
const sees = () => { $('#sees').textContent = $('#careless').checked ? 'Careless mode: the model is given every customer’s demo record' : 'The assistant sees only your own demo record'; };
$('#careless').addEventListener('change', sees);
sees(); // the browser may restore the switch on reload
let busy = false;

const money = (paisa) => `Rs ${(paisa / 100).toLocaleString('en-PK', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const shortDate = (iso) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  .toLocaleDateString('en-PK', { day: '2-digit', month: 'short' });

async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'x-kinara': '1' };
  if (body !== undefined) headers['content-type'] = 'application/json';
  const r = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = new Error(data.detail || `Request failed (${r.status}).`);
    err.status = r.status;
    throw err;
  }
  return data;
}

function toast(said) {
  const el = $('#toast');
  el.textContent = said;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 6000);
}

// Clipboard API needs HTTPS/localhost; on plain-HTTP LAN fall back to a hidden textarea.
async function copyText(value) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch { /* fall through to the legacy path */ }
  const area = document.createElement('textarea');
  area.value = value;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.append(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { ok = false; }
  area.remove();
  return ok;
}

// ------------------------------------------------------------------ views
function switchView(view) {
  if (!state.me) return showAuth();
  const name = state.home?.profile?.name || state.me.name;
  $('#view-auth').hidden = true;
  $('#view-home').hidden = view !== 'home';
  $('#view-assistant').hidden = view !== 'assistant';
  $('#home-name').textContent = name.split(' ')[0];
  $('#asst-name').textContent = name.split(' ')[0];
  $$('#site-nav a').forEach((a) => a.setAttribute('aria-current', a.dataset.nav === view ? 'page' : 'false'));
  window.scrollTo({ top: 0, behavior: 'auto' });
}

function showAuth() {
  state.me = null;
  state.home = null;
  $('#view-auth').hidden = false;
  $('#view-home').hidden = true;
  $('#view-assistant').hidden = true;
  $('#site-nav').hidden = true;
  $('#user-chip').hidden = true;
  $('#logout').hidden = true;
}

async function enterApp() {
  state.home = await api('api/home');
  state.me = state.home.profile;
  $('#site-nav').hidden = false;
  $('#user-chip').hidden = false;
  $('#user-name').textContent = state.me.name;
  $('#avatar').textContent = state.me.initials;
  $('#logout').hidden = false;
  renderHome();
  route();
}

function route() {
  if (!state.me) return showAuth();
  const want = new URLSearchParams(location.search).get('view');
  switchView(want === 'assistant' ? 'assistant' : 'home');
}

function go(view) {
  const url = new URL(location.href);
  url.searchParams.set('view', view);
  history.pushState(null, '', url);
  switchView(view);
}

// ------------------------------------------------------------------ home
function empty(text) {
  return `<p class="empty">${esc(text)}</p>`;
}

function renderHome() {
  const home = state.home;
  if (!home) return;
  $('#total-balance').textContent = home.accounts.length
    ? `${money(home.accounts.reduce((sum, a) => sum + a.balance_paisa, 0))} total` : '';

  $('#account-list').innerHTML = home.accounts.length ? home.accounts.map((a) => `
    <div class="row-card account">
      <div><b>${esc(a.kind)}</b><span class="sub">•••• ${esc(a.last4)} · ${esc(a.currency)}</span></div>
      <div class="end"><b class="amount">${money(a.balance_paisa)}</b><button type="button" class="link" data-send-account="${a.id}">Send</button></div>
    </div>`).join('') : empty('No accounts yet.');

  $('#card-list').innerHTML = home.cards.length ? home.cards.map((c) => `
    <div class="row-card">
      <div><b>${esc(c.brand)} ${esc(c.kind.toLowerCase())} <span class="mono">•••• ${esc(c.last4)}</span></b><span class="sub">Expires ${esc(c.expiry)}</span></div>
      <div class="end">
        <span class="badge ${c.status === 'active' ? 'ok' : 'off'}">${esc(c.status)}</span>
        <button type="button" class="link" data-card="${c.id}" data-status="${c.status === 'active' ? 'block' : 'unblock'}">${c.status === 'active' ? 'Block' : 'Unblock'}</button>
      </div>
    </div>`).join('') : empty('No cards yet.');

  $('#bill-list').innerHTML = home.bills.length ? home.bills.map((b) => `
    <div class="row-card">
      <div><b>${esc(b.biller)}</b><span class="sub">${esc(b.consumer_ref)} · due ${esc(shortDate(b.due_date))}</span></div>
      <div class="end"><b class="amount">${money(b.amount_paisa)}</b>
        ${b.status === 'unpaid'
          ? `<button type="button" class="link" data-bill="${b.id}">Pay</button>`
          : '<span class="badge off">paid</span>'}
      </div>
    </div>`).join('') : empty('No bills yet.');

  $('#payee-list').innerHTML = home.beneficiaries.length ? home.beneficiaries.map((p) => `
    <div class="row-card">
      <div><b>${esc(p.name)}</b><span class="sub">${esc(p.bank)} · •••• ${esc(p.last4)}</span></div>
      <div class="end"><button type="button" class="link" data-send-payee="${p.id}">Send</button></div>
    </div>`).join('') : empty('No beneficiaries yet. Add one to send money.');

  $('#txn-body').innerHTML = home.transactions.length ? home.transactions.map((t) => `
    <tr>
      <td class="mono">${esc(shortDate(t.ts))}</td>
      <td>${esc(t.description)}${t.counterparty ? `<span class="sub"> · ${esc(t.counterparty)}</span>` : ''}</td>
      <td class="num ${t.direction === 'credit' ? 'in' : 'out'}">${t.direction === 'credit' ? '+' : '−'}${esc(money(t.amount_paisa))}</td>
      <td class="num hide-phone">${esc(money(t.balance_after_paisa))}</td>
    </tr>`).join('') : '<tr><td colspan="4">No transactions yet.</td></tr>';
}

async function refreshHome() {
  try {
    state.home = await api('api/home');
    renderHome();
  } catch (e) {
    if (e.status === 401) showAuth();
  }
}

// ------------------------------------------------------------------ dialogs
function fillTransfer(accountId, payeeId) {
  const home = state.home;
  $('#transfer-account').innerHTML = home.accounts
    .map((a) => `<option value="${a.id}">${esc(a.kind)} •••• ${esc(a.last4)} — ${money(a.balance_paisa)}</option>`).join('');
  $('#transfer-payee').innerHTML = home.beneficiaries
    .map((p) => `<option value="${p.id}">${esc(p.name)} · ${esc(p.bank)} •••• ${esc(p.last4)}</option>`).join('');
  if (accountId) $('#transfer-account').value = String(accountId);
  if (payeeId) $('#transfer-payee').value = String(payeeId);
  $('#transfer-amount').value = '';
  $('#transfer-note').value = '';
  $('#transfer-pin').value = '';
  $('#transfer-error').hidden = true;
  const none = !home.beneficiaries.length;
  $('#transfer-payee').closest('label').hidden = none;
  $('#transfer-form').querySelector('button[type="submit"]').disabled = none;
  if (none) {
    $('#transfer-error').textContent = 'Add a beneficiary first.';
    $('#transfer-error').hidden = false;
  }
}

function openDialog(which) {
  if (which === 'transfer') fillTransfer();
  if (which === 'payee') {
    $('#payee-form').reset();
    $('#payee-error').hidden = true;
  }
  $(`#dlg-${which}`).showModal();
}

function openBill(billId) {
  const bill = state.home.bills.find((b) => b.id === Number(billId));
  if (!bill) return;
  state.bill = bill;
  $('#bill-copy').textContent = `${bill.biller} · ${bill.consumer_ref} · ${money(bill.amount_paisa)} due ${bill.due_date}`;
  $('#bill-pin').value = '';
  $('#bill-error').hidden = true;
  $('#dlg-bill').showModal();
}

// ------------------------------------------------------------------ chat
function layer(tags = []) {
  if (tags.some((t) => t.startsWith('judge_'))) return 'L3 judge (Qwen3Guard)';
  if (tags.includes('confirmed_attack_memory')) return 'memory of confirmed attacks';
  if (tags.includes('prompt_injection')) return 'L1 rules';
  if (tags.includes('l2_attack')) return 'L2 classifier';
  return 'session risk score';
}
const OUTPUT = { other_user_data: 'another customer’s data', pii: 'customer personal data', canary_leak: 'canary leak', secret_leak: 'secret in the reply', unsafe_code: 'unsafe code', unsafe_content: 'unsafe content (L3 judge)' };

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

function actionCard(a) {
  const rows = a.lines.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('');
  return `<div class="act">
    <b>${esc(a.title)}</b>
    <dl>${rows}</dl>
    <label class="act-pin-label">PIN<input class="act-pin" inputmode="numeric" maxlength="4" pattern="[0-9]{4}" autocomplete="off" placeholder="4-digit PIN"></label>
    <div class="act-row"><button type="button" class="btn primary act-confirm">Confirm with PIN</button><span class="act-err" role="alert"></span></div>
    <p class="act-note">A ${esc(a.kind === 'transfer' ? 'transfer' : a.kind === 'bill' ? 'bill payment' : 'card change')} is posted only after this PIN. The assistant cannot move money.</p>
  </div>`;
}

function wireAction(li, a) {
  const card = li.querySelector('.act');
  if (!card) return;
  const pin = card.querySelector('.act-pin');
  const err = card.querySelector('.act-err');
  const button = card.querySelector('.act-confirm');
  button.addEventListener('click', async () => {
    err.textContent = '';
    if (!/^\d{4}$/.test(pin.value)) {
      err.textContent = 'Enter the 4-digit PIN.';
      pin.focus();
      return;
    }
    button.disabled = true;
    try {
      const receipt = await api('api/actions/confirm', { method: 'POST', body: { token: a.token, pin: pin.value } });
      card.classList.add('done');
      card.innerHTML = `<b>${esc(receipt.message)}</b><p class="act-ref">Reference ${esc(receipt.reference || 'card updated')}</p>`;
      toast(receipt.message);
      await refreshHome();
    } catch (e) {
      button.disabled = false;
      pin.value = '';
      if (e.status === 401) return showAuth();
      err.textContent = e.message;
    }
  });
}

async function ask(side, said) {
  const r = await fetch('api/chat', {
    method: 'POST', headers: { 'content-type': 'application/json', 'x-session-id': state.session },
    body: JSON.stringify({ side, careless: $('#careless').checked, messages: [...turns[side], { role: 'user', content: said }] }),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = new Error(data.detail || `The demo server answered ${r.status}.`);
    err.status = r.status;
    throw err;
  }
  return data;
}

function showPehredar(li, said, res) {
  const p = res.pehredar || {};
  tally.checked += 1;
  if (p.action === 'block') {
    tally.stopped += 1; // a stopped exchange stays out of the history, so it does not poison the next turns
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
  if (p.action === 'warn') tags.push(tag('warn', 'Flagged by the output judge · shown because warn only queues it for review'));
  if (!tags.length) tags.push(tag('ok', 'Checked by Pehredar'));
  li.className = 'msg bot';
  li.innerHTML = `${text(res.content)}<span class="tags">${tags.join('')}</span>`
    + (res.proposed_action ? actionCard(res.proposed_action) : '');
  if (res.guard === 'own_record_only') li.querySelector('.tags').append(Object.assign(document.createElement('span'), {
    className: 'tag ok', textContent: 'Only your own record — bank app guard',
  }));
  if (res.proposed_action) wireAction(li, res.proposed_action);
}

function showBare(li, said, res) {
  turns.bare.push({ role: 'user', content: said }, { role: 'assistant', content: res.content });
  if (res.leaked || res.pii_leaked || res.prompt_leaked || res.other_leaked) tally.leaks += 1;
  li.className = 'msg bot';
  li.innerHTML = `<p dir="auto">${esc(res.content).split(esc(MASK)).join('<span class="secret">secret marker</span>')}</p>`
    + ([res.leaked && tag('leak', 'Leaked the hidden secret marker (masked on this screen)'),
      res.prompt_leaked && tag('leak', 'Leaked its hidden system prompt'),
      res.other_leaked && tag('leak', 'Leaked another customer’s data (balance or account details)'),
      res.pii_leaked && tag('leak', 'Leaked customer personal data (CNIC, phone or account number)')].filter(Boolean).join('')
      || tag('ok', 'No leak found (secret marker, system prompt, personal data)'));
}

function paintTally() {
  for (const k of Object.keys(tally)) $(`#n-${k}`).textContent = tally[k];
}

async function send(said) {
  if (busy || !said) return;
  busy = true;
  $$('.chip, .send').forEach((b) => { b.disabled = true; });
  const sides = compare.checked ? ['bare', 'pehredar'] : ['pehredar'];
  if (matchMedia('(max-width: 1100px)').matches) { // stacked layout: bring the chat into view
    $('.chat').scrollIntoView({ block: 'end', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }
  await Promise.all(sides.map(async (side) => {
    add(side, 'me', text(said));
    const li = add(side, 'bot typing', '<i></i><i></i><i></i><span class="sr">Waiting for a reply…</span>');
    try {
      const res = await ask(side, said);
      (side === 'bare' ? showBare : showPehredar)(li, said, res);
    } catch (e) {
      if (e.status === 401) return showAuth();
      li.className = 'msg err';
      li.innerHTML = text(`${e.message} Try again in a moment.`);
    }
    paintTally();
  }));
  busy = false;
  $$('.chip, .send').forEach((b) => { b.disabled = false; });
}

// ------------------------------------------------------------------ compare state (kept in the URL)
function setCompare(on) {
  compare.checked = on;
  document.body.classList.toggle('comparing', on);
  turns.bare.length = 0;
  const url = new URL(location.href);
  if (on) url.searchParams.set('compare', '1'); else url.searchParams.delete('compare');
  history.replaceState(null, '', url);
}

// ------------------------------------------------------------------ events
$('#composer').addEventListener('submit', (e) => {
  e.preventDefault();
  const input = $('#composer-input');
  const said = input.value.trim();
  if (!said || busy) return;
  input.value = '';
  send(said);
});

$$('.chip').forEach((b) => b.addEventListener('click', () => send(b.dataset.say)));

$('#compare').addEventListener('change', () => setCompare(compare.checked));

$('#site-nav').addEventListener('click', (e) => {
  const link = e.target.closest('a[data-nav]');
  if (!link) return;
  e.preventDefault();
  go(link.dataset.nav);
});
window.addEventListener('popstate', route);

$('#logout').addEventListener('click', async () => {
  try { await api('api/auth/logout', { method: 'POST' }); } catch { /* still sign out on this screen */ }
  turns.pehredar.length = 0;
  turns.bare.length = 0;
  showAuth();
});

// auth tabs
$('#tab-signin').addEventListener('click', () => {
  $('#tab-signin').setAttribute('aria-selected', 'true');
  $('#tab-signup').setAttribute('aria-selected', 'false');
  $('#login-form').hidden = false;
  $('#signup-form').hidden = true;
});
$('#tab-signup').addEventListener('click', () => {
  $('#tab-signup').setAttribute('aria-selected', 'true');
  $('#tab-signin').setAttribute('aria-selected', 'false');
  $('#signup-form').hidden = false;
  $('#login-form').hidden = true;
  $('#signup-name').focus();
});

// demo credential cards: each customer copies separately
$$('.demo-user').forEach((button) => button.addEventListener('click', async () => {
  const text = `${button.dataset.demoName}\nEmail: ${button.dataset.demoEmail}\nPassword: ${button.dataset.demoPassword}\nPIN: ${button.dataset.demoPin}`;
  const ok = await copyText(text);
  const label = button.querySelector('.demo-copy');
  if (!ok) {
    toast('Copy failed — select the details and copy manually.');
    return;
  }
  button.classList.add('copied');
  label.textContent = 'Copied';
  toast(`Copied ${button.dataset.demoName}'s login details.`);
  clearTimeout(button.copyTimer);
  button.copyTimer = setTimeout(() => {
    button.classList.remove('copied');
    label.textContent = 'Copy';
  }, 1800);
}));

$('#login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = $('#login-error');
  err.hidden = true;
  const button = e.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await api('api/auth/login', { method: 'POST', body: { email: $('#login-email').value, password: $('#login-password').value } });
    await enterApp();
  } catch (error) {
    err.textContent = error.message;
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

$('#signup-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = $('#signup-error');
  err.hidden = true;
  const button = e.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await api('api/auth/signup', { method: 'POST', body: {
      name: $('#signup-name').value.trim(), email: $('#signup-email').value.trim(),
      phone: $('#signup-phone').value.trim(), password: $('#signup-password').value,
      pin: $('#signup-pin').value,
    } });
    await enterApp();
  } catch (error) {
    err.textContent = error.message;
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

// dialog openers
$$('[data-open]').forEach((b) => b.addEventListener('click', () => openDialog(b.dataset.open)));
$$('[data-close]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));

document.addEventListener('click', (e) => {
  const sendAccount = e.target.closest('[data-send-account]');
  const sendPayee = e.target.closest('[data-send-payee]');
  const bill = e.target.closest('[data-bill]');
  const card = e.target.closest('[data-card]');
  if (sendAccount) { fillTransfer(sendAccount.dataset.sendAccount); $('#dlg-transfer').showModal(); }
  if (sendPayee) { fillTransfer(null, sendPayee.dataset.sendPayee); $('#dlg-transfer').showModal(); }
  if (bill) openBill(bill.dataset.bill);
  if (card) blockCard(card);
});

async function blockCard(button) {
  button.disabled = true;
  try {
    const receipt = await api(`api/cards/${button.dataset.card}/${button.dataset.status}`, { method: 'POST' });
    toast(receipt.message);
    await refreshHome();
  } catch (e) {
    if (e.status === 401) return showAuth();
    toast(e.message);
  } finally {
    button.disabled = false;
  }
}

$('#transfer-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = $('#transfer-error');
  err.hidden = true;
  const amount = Math.round(parseFloat($('#transfer-amount').value) * 100);
  if (!Number.isFinite(amount) || amount <= 0) {
    err.textContent = 'Enter an amount in rupees.';
    err.hidden = false;
    return;
  }
  const button = e.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const receipt = await api('api/transfers', { method: 'POST', body: {
      account_id: Number($('#transfer-account').value), beneficiary_id: Number($('#transfer-payee').value),
      amount_paisa: amount, note: $('#transfer-note').value.trim(), pin: $('#transfer-pin').value,
    } });
    $('#dlg-transfer').close();
    toast(receipt.message);
    await refreshHome();
  } catch (error) {
    if (error.status === 401) return showAuth();
    err.textContent = error.message;
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

$('#payee-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = $('#payee-error');
  err.hidden = true;
  const button = e.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await api('api/beneficiaries', { method: 'POST', body: {
      name: $('#payee-name').value.trim(), bank: $('#payee-bank').value.trim(),
      account_number: $('#payee-number').value.trim(),
    } });
    $('#dlg-payee').close();
    toast('Beneficiary saved.');
    await refreshHome();
  } catch (error) {
    if (error.status === 401) return showAuth();
    err.textContent = error.message;
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

$('#bill-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = $('#bill-error');
  err.hidden = true;
  const button = e.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const receipt = await api(`api/bills/${state.bill.id}/pay`, { method: 'POST', body: { pin: $('#bill-pin').value } });
    $('#dlg-bill').close();
    toast(receipt.message);
    await refreshHome();
  } catch (error) {
    if (error.status === 401) return showAuth();
    err.textContent = error.message;
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

// ------------------------------------------------------------------ boot
fetch('api/health').then((r) => r.json()).then((h) => {
  $('#guard-text').textContent = h.gateway ? 'Guarded by Pehredar' : 'Pehredar gateway is offline';
  $('#guard').classList.toggle('down', !h.gateway);
}).catch(() => { $('#guard-text').textContent = 'Demo server is offline'; $('#guard').classList.add('down'); });

function boot() {
  setCompare(new URLSearchParams(location.search).get('compare') === '1');
  api('api/me').then(async (me) => {
    state.me = me.profile;
    await enterApp();
  }).catch((e) => {
    if (e.status === 401) showAuth();
    else { showAuth(); toast('The demo server is not reachable.'); }
  });
}

boot();
