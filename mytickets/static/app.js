// The screens, and moving between them.
import { changed, draftCard, KIND, leadRow, profileCard, repaint, replyCard } from './cards.js';
import { $, api, avatar, busy, button, count, el, empty, filters, icon, session, toast } from './ui.js';

const AGENT = { analyst: 'Analyst', scout: 'Scout', researcher: 'Researcher', writer: 'Writer', messenger: 'Messenger' };
const DID = {
  club_overview: 'counted your fans', buyer_profile: 'checked who buys', find_leads: 'found matching fans, and checked their emails',
  read_replies: 'read what fans wrote back', do_not_contact: 'stopped messages to someone', draft_message: 'wrote a message',
  find_companies: 'found matching companies', research_companies: 'searched the web for each company', read_research: 'read the research',
  draft_company_email: 'wrote a personal email', read_list: 'looked at who is on the list', list_drafts: 'checked what is approved', send_draft: 'sent a message',
};
const SCREENS = { assistant: ['Assistant', 'chat'], approvals: ['Approvals', 'approve'], leads: ['Leads', 'users'], replies: ['Replies', 'reply'], insights: ['Insights', 'chart'] };
const ASK = {
  fans: 'Find 15 fans for premium tickets and write them a message', companies: 'Find 5 companies and write to their decision makers',
  who: 'Who buys premium tickets?', replies: 'What did fans write back?', send: 'Send the approved messages',
};
const SHORT = { fans: 'Write to 15 fans', companies: 'Write to 5 companies', who: 'Who buys premium?', replies: 'What did fans say?', send: 'Send what I approved' };
let dash, work, working = false;

const waiting = () => work.drafts.filter((d) => d.status === 'waiting').length;
const go = (screen) => { location.hash = `#/${screen}`; };
const askFor = (text) => { go('assistant'); ask(text); };

// ---- Staying up to date

function badges() {
  $('nav [data-screen=approvals] .badge').textContent = waiting() || '';
  $('nav [data-screen=approvals]').setAttribute('aria-label', waiting() ? `Approvals, ${waiting()} waiting` : 'Approvals');
  document.querySelectorAll('#approvals .chip').forEach((c) => { c.lastChild.textContent = work.drafts.filter((d) => d.status === c.dataset.value).length; });
  if (!working) $('#status').textContent = waiting() ? `Active · ${count(waiting(), 'draft')} for you` : 'Active · nothing waiting';
}

async function refresh() {
  work = await api('work');
  badges();
  repaint(work.drafts);
}
changed.now = () => refresh().catch(() => {});  // The card already told the user what happened.

// ---- Assistant

function bubble(text, cls = '') { return el('p', text, `bubble ${cls}`); }

function steps(trail) {
  const shown = [], team = [];
  for (const s of trail) {
    const last = shown.at(-1);
    if (team.at(-1) !== AGENT[s.agent]) team.push(AGENT[s.agent]);
    if (s.did === 'hand_off') { shown.push({ text: `${AGENT[s.agent]} passed the job to ${AGENT[s.to]}` }); continue; }
    // The same step many times in a row is shown once, with a count.
    if (last?.key === s.agent + s.did) last.times += 1;
    else shown.push({ key: s.agent + s.did, text: `${AGENT[s.agent]} ${DID[s.did]}`, times: 1 });
  }
  if (!shown.length) return null;
  return el('details', null, 'steps', el('summary', null, '', icon('spark'), el('span', `${team.join(', ')} · ${count(shown.length, 'step')}`)),
    el('ol', null, '', ...shown.map((s) => el('li', s.times > 1 ? `${s.text} (${s.times})` : s.text))));
}

function listCard(l) {
  const all = l.fans || l.companies, kind = l.fans ? ['fan'] : ['company', 'companies'];
  return el('article', null, 'card', el('div', null, 'card-head', avatar('', l.fans ? 'users' : 'building'),
    el('div', null, 'grow', el('h3', count(all.length, ...kind)), el('p', `For a ${l.ticket.toLowerCase()} · list ${l.list}`, 'quiet')),
    l.fans ? tagChecked(l.bad_emails) : null),
  el('div', null, 'rows', ...all.slice(0, 3).map((x) => leadRow(x, l))),
  all.length > 3 ? el('div', null, 'actions', button(`See all ${all.length}`, () => go(`leads/${l.list}`))) : null);
}
const tagChecked = (bad) => el('span', bad ? `${count(bad, 'bad email')} replaced` : 'Emails checked', 'tag good');

function cards(all) {
  const drafts = all.filter((c) => c.type === 'draft'), out = [];
  for (const c of all) {
    if (c.type === 'leads' || c.type === 'companies') out.push(listCard(c));
    if (c.type === 'profile') out.push(profileCard(c));
    if (c.type === 'research') {
      const people = c.companies.flatMap((x) => x.people).length, left = c.companies.flatMap((x) => x.left_out).length;
      out.push(bubble(`I read ${count(c.companies.flatMap((x) => x.pages).length, 'web page')} and found ${count(people, 'decision maker')} to write to.${left ? ` I left out ${left} who moved on or whose email failed the check.` : ''}`));
    }
    // Asked only for replies: show them. Otherwise they were just background for the writer.
    if (c.type === 'replies' && !drafts.length) out.push(el('div', null, 'actions', ...Object.entries(c.counts).map(([k, n]) => el('span', `${n} ${KIND[k][0].toLowerCase()}`, `tag ${KIND[k][1]}`)), button('Open replies', () => go('replies'))));
    if (c.type === 'sent') out.push(bubble(`"${c.subject}" went to ${count(c.sent, 'person', 'people')}.${c.left_out ? ` ${c.left_out} left out because they can no longer be contacted.` : ''} In this demo it stops at the outbox.`));
  }
  out.push(...drafts.slice(0, 2).map(draftCard));
  if (drafts.length > 2) out.push(el('div', null, 'actions', button(`Review all ${drafts.length} in Approvals`, () => go('approvals/waiting'), { pic: 'approve' })));
  return out;
}

function ideas(...keys) {
  $('#ideas').replaceChildren(...keys.map((k) => { const b = el('button', SHORT[k], 'chip'); b.type = 'button'; b.onclick = () => ask(ASK[k]); return b; }));
}

function setWorking(on) {
  working = on;
  $('#orb').classList.toggle('busy', on);
  $('#ask button').disabled = on;
  $('#ideas').querySelectorAll('button').forEach((b) => { b.disabled = on; });
  $('#thread').setAttribute('aria-busy', String(on));
  if (on) $('#status').textContent = 'Working on it';
  else badges();
}

async function ask(message) {
  if (working) return;
  const thread = $('#thread'), mine = bubble(message, 'you');
  const wait = el('p', null, 'bubble typing', el('i'), el('i'), el('i'));
  thread.append(mine, wait);
  setWorking(true);
  const settle = () => { $('#talk').scrollTo({ top: mine.offsetTop - 16, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); };
  settle();
  try {
    const r = await api('chat', { message });
    const parts = [steps(r.trail), bubble(r.answer), ...cards(r.cards)].filter(Boolean);
    parts.forEach((p, i) => { p.classList.add('enter'); p.style.animationDelay = `${Math.min(i, 6) * 50}ms`; });
    wait.replaceWith(...parts);
    await refresh();
    const kinds = r.cards.map((c) => c.type);
    ideas(...(kinds.includes('draft') ? ['send', 'who'] : kinds.includes('profile') ? ['fans', 'companies'] : kinds.includes('companies') ? ['send', 'fans'] : ['fans', 'companies', 'who', 'replies']));
  } catch (e) {
    wait.replaceWith(el('div', null, 'bubble', el('p', e.message, 'error'), button('Try again', (x) => { x.currentTarget.closest('.bubble').remove(); mine.remove(); ask(message); })));
  }
  if (!$('#app').hidden) { setWorking(false); settle(); }
}

function welcome() {
  const o = dash.overview, warm = work.replies.filter((r) => r.kind === 'interested' && r.can_answer);
  $('#thread').replaceChildren(el('p', 'Today', 'day'),
    bubble(`Hi. I know ${count(o.fans, 'fan')} and ${count(o.companies, 'company', 'companies')} for ${o.club}. Ask me who buys, or let me find your next buyers and write to them.`));
  if (warm.length) $('#thread').append(bubble(`${count(warm.length, 'fan')} wrote back and ${warm.length === 1 ? 'sounds' : 'sound'} interested. ${warm.length === 1 ? 'This one needs' : 'These need'} you.`), ...warm.slice(0, 2).map(replyCard));
  ideas('fans', 'companies', 'who', 'replies');
}

// ---- The other screens

function page(id, title, text, ...children) {
  const h = el('h1', title);
  h.id = `h-${id}`;
  $(`#${id}`).replaceChildren(el('div', null, 'wide-column', el('header', null, '', h, el('p', text, 'quiet')), ...children.filter(Boolean)));
}

let approvalTab = 'waiting';
function approvals(tab) {
  if ($('#approvals form')) return;  // Someone is in the middle of an edit. Leave it alone.
  const by = (s) => work.drafts.filter((d) => d.status === s), list = el('div', null, 'stack');
  if (tab || !by(approvalTab).length) approvalTab = tab || 'waiting';
  if (!work.drafts.length) {
    return page('approvals', 'Approvals', 'Every message waits here for you before it goes out.', empty('approve', 'Nothing to approve yet', 'Ask the assistant to find buyers and write to them.',
      button('Write to fans', () => askFor(ASK.fans), { cls: 'primary', pic: 'spark' }), button('Write to companies', () => askFor(ASK.companies))));
  }
  const show = (tab) => {
    approvalTab = tab;
    const found = by(tab).reverse();
    list.replaceChildren(...(found.length ? found.map(draftCard) : [el('p', { waiting: 'You are all caught up.', approved: 'Nothing is approved and unsent.', sent: 'Nothing has been sent yet.', rejected: 'Nothing was rejected.' }[tab], 'quiet none')]));
    if (tab === 'approved' && found.length > 1) list.prepend(el('div', null, 'actions', button(`Send all ${found.length}`, (e) => sendAll(e.currentTarget, found), { cls: 'primary', pic: 'up' })));
  };
  page('approvals', 'Approvals', 'Every message waits here for you before it goes out.',
    filters('Show drafts', [['waiting', 'Needs you', by('waiting').length], ['approved', 'Approved', by('approved').length], ['sent', 'Sent', by('sent').length], ['rejected', 'Rejected', by('rejected').length]], approvalTab, show), list);
  show(approvalTab);
}

async function sendAll(b, drafts) {
  await busy(b, async () => {
    let sent = 0, failed = 0;
    for (const d of drafts) { try { sent += (await api(`drafts/${d.id}/send`, {})).sent; } catch { failed += 1; } }
    toast(`Sent to ${count(sent, 'person', 'people')}.${failed ? ` ${count(failed, 'message')} could not be sent.` : ''} In this demo it stops at the outbox.`);
  });
  await refresh();
  approvals();
}

function leads(wanted) {
  const text = 'Everyone the assistant picked, and the reasons why.';
  if (!work.lists.length) {
    return page('leads', 'Leads', text, empty('users', 'No leads yet', 'Ask the assistant to find the people most likely to buy.',
      button('Find 15 fans', () => askFor('Find 15 fans for premium tickets'), { cls: 'primary', pic: 'spark' }), button('Find 5 companies', () => askFor('Find 5 companies'))));
  }
  const l = work.lists.find((x) => x.list === wanted) || work.lists[0], all = l.fans || l.companies;
  const rows = el('div', null, 'card rows'), search = el('input'), found = el('p', null, 'quiet');
  let kind = 'all';
  const draw = () => {
    const words = search.value.trim().toLowerCase();
    const match = all.filter((x) => (kind === 'all' || x.kind === kind) && JSON.stringify([x.name, x.email, x.site, Object.values(x.signals)]).toLowerCase().includes(words));
    rows.replaceChildren(...(match.length ? match.map((x) => leadRow(x, l)) : [el('p', 'Nobody matches. Try another word.', 'quiet none')]));
    found.textContent = `Showing ${match.length} of ${all.length}`;
  };
  search.type = 'search';
  search.placeholder = 'Search a name, interest or industry';
  search.setAttribute('aria-label', 'Search this list');
  search.oninput = draw;
  found.setAttribute('role', 'status');
  const kinds = l.fans ? [...new Set(all.map((f) => f.kind))] : [];
  page('leads', 'Leads', text,
    filters('Choose a list', work.lists.map((x) => [x.list, `${x.list} ${x.ticket}`, (x.fans || x.companies).length]), l.list, (x) => go(`leads/${x}`)),
    el('div', null, 'toolbar', el('div', null, 'field search', icon('search'), search),
      button('Write to this list', () => askFor(l.fans ? `Write a message for list ${l.list}` : `Write to the decision makers on company list ${l.list}`), { cls: 'primary', pic: 'spark' })),
    kinds.length > 1 ? filters('Kind of fan', [['all', 'Everyone'], ...kinds.map((k) => [k, k])], 'all', (k) => { kind = k; draw(); }) : null, found, rows);
  draw();
}

function replies() {
  const list = el('div', null, 'stack'), n = (k) => work.replies.filter((r) => r.kind === k).length;
  const order = ['interested', 'price', 'question', 'other', 'stop'], sorted = work.replies.toSorted((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind));
  const show = (kind) => list.replaceChildren(...sorted.filter((r) => kind === 'all' || r.kind === kind).map(replyCard));
  page('replies', 'Replies', 'What fans wrote back, sorted so you can start with the ones who want to buy.',
    filters('Show replies', [['all', 'All', work.replies.length], ...Object.keys(KIND).filter(n).map((k) => [k, KIND[k][0], n(k)])], 'all', show), list);
  show('all');
}

function insights() {
  const o = dash.overview, stat = (n, label) => el('div', null, 'stat', el('b', n.toLocaleString('en-US')), el('span', label));
  const rows = dash.files.reduce((sum, f) => sum + f.rows, 0);
  page('insights', 'Insights', 'Who buys what, learned from past buyers.',
    el('div', null, 'stats', stat(o.fans, 'fans'), stat(o.can_be_contacted, 'can be contacted'), stat(o.season_ticket_buyers, 'season ticket buyers'),
      stat(o.premium_buyers, 'premium buyers'), stat(o.companies, 'companies'), stat(o.hospitality_buyers, 'hospitality buyers')),
    el('div', null, 'grid', ...dash.profiles.map(profileCard)),
    el('details', null, 'card files', el('summary', `Where this comes from: ${count(rows, 'row')} in ${count(dash.files.length, 'file')}`),
      el('ul', null, '', ...dash.files.map((f) => el('li', null, '', el('strong', f.file), el('p', `${count(f.rows, 'row')}, ${count(f.repeats, 'repeat')} ignored. ${f.problems.length ? `Skipped: ${f.problems.join('; ')}.` : 'No problems.'}`, 'quiet'))))));
}

const DRAW = { approvals, leads, replies, insights };

function route() {
  if ($('#app').hidden) return;
  const [, name, extra] = location.hash.split('/'), screen = SCREENS[name] ? name : 'assistant';
  for (const id of Object.keys(SCREENS)) {
    $(`#${id}`).hidden = id !== screen;
    const link = $(`nav [data-screen=${id}]`);
    if (id === screen) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  }
  document.title = `${SCREENS[screen][0]} · MyTickets`;
  DRAW[screen]?.(extra);
}

// ---- Signing in and out

function inside(yes) {
  $('#login').hidden = yes;
  $('#app').hidden = !yes;
  if (!yes) {
    working = false;
    if ($('#sheet').open) $('#sheet').close();
    $('#thread').replaceChildren();
    Object.keys(DRAW).forEach((id) => $(`#${id}`).replaceChildren());
    document.title = 'MyTickets';
  }
}
session.expired = () => inside(false);

async function start() {
  try { [dash, work] = await Promise.all([api('dashboard'), api('work')]); } catch (e) { inside(false); return e; }
  $('#club').textContent = dash.overview.club;
  $('#brain').textContent = dash.brain === 'Claude' ? 'Answers come from Claude, so check them.' : 'Running offline with a scripted assistant.';
  approvalTab = 'waiting';
  inside(true);
  setWorking(false);
  welcome();
  route();
}

$('nav').append(...Object.entries(SCREENS).map(([id, [label, pic]]) => {
  const a = el('a', null, '', icon(pic), el('span', label), id === 'approvals' ? el('b', null, 'badge') : null);
  a.href = `#/${id}`;
  a.dataset.screen = id;
  return a;
}));
$('#logout').append(icon('out'), el('span', 'Sign out'));
$('#logout').onclick = async () => { await api('logout', {}).catch(() => {}); inside(false); history.replaceState(null, '', '/'); $('#password').focus(); };
$('#ask button').append(icon('up'));
$('#ask').onsubmit = (e) => { e.preventDefault(); const m = e.target.message.value.trim(); if (m && !working) { e.target.reset(); ask(m); } };
$('#peek').append(icon('eye'));
$('#peek').onclick = () => {
  const show = $('#password').type === 'password';
  $('#password').type = show ? 'text' : 'password';
  $('#peek').setAttribute('aria-pressed', String(show));
};
$('#login-form').onsubmit = async (e) => {
  e.preventDefault();
  $('#login-error').textContent = '';
  try {
    await busy(e.submitter || $('#login-form .primary'), () => api('login', Object.fromEntries(new FormData(e.target))));
    e.target.reset();
    const failed = await start();
    if (failed) $('#login-error').textContent = failed.message;
  } catch (x) { $('#login-error').textContent = x.message; $('#password').select(); }
};
$('.skip').onclick = (e) => { e.preventDefault(); $('#view').focus(); };
addEventListener('hashchange', route);
start();
