const $ = (s) => document.querySelector(s);
const AGENT = { analyst: 'Analyst', scout: 'Scout', researcher: 'Researcher', writer: 'Writer', messenger: 'Messenger' };
const DID = {
  club_overview: 'counted your fans', buyer_profile: 'checked who buys', find_leads: 'found matching fans',
  read_replies: 'read the replies', do_not_contact: 'stopped messages to someone', draft_message: 'wrote a draft',
  find_companies: 'found matching companies', research_companies: 'searched the web', read_research: 'read the research',
  draft_company_email: 'wrote a personal email', read_list: 'read the list', list_drafts: 'checked the drafts', send_draft: 'sent a message',
};
const IDEAS = ['Who buys premium tickets?', 'Find 15 fans for premium tickets and write them a message',
  'Find 5 companies and write to their decision makers', 'What did fans write back?', 'Send the approved messages'];

// Text is always added as text, never as HTML, so nothing a fan or an agent writes can run in the page.
function el(tag, text, cls, ...children) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  node.append(...children);
  return node;
}

async function api(path, body) {
  const r = await fetch('/api/' + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== 'login') show(false);
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.');
  return data;
}

function table(head, rows) {
  const t = el('table');
  if (head) t.append(el('tr', null, '', ...head.map((h) => el('th', h))));
  for (const row of rows) t.append(el('tr', null, '', ...row.map((c) => (c instanceof Node ? c : el('td', c)))));
  return t;
}

function signals(groups) {
  const cell = el('td', null, 'signals');
  for (const [group, found] of Object.entries(groups)) cell.append(el('div', null, '', el('b', group), el('span', found.join(', '))));
  return cell.childElementCount ? cell : el('td', 'Not known', 'quiet');
}

const CARDS = {
  profile(p) {
    const card = el('div', null, 'card', el('h3', p.ticket));
    if (!p.ready) return card.append(el('p', p.why, 'note warn')), card;
    card.append(el('p', `How much more common each signal is among the ${p.buyers} buyers than everyone else`, 'quiet'));
    card.append(table(null, p.traits.map((t) => [t.signal, el('td', `${t.times_more_common}x`, 'right')])));
    card.append(el('p', `Finds ${p.better_than_random}x more buyers than picking at random`, 'note'));
    return card;
  },
  leads(l) {
    const rows = l.fans.map((f) => [
      el('td', null, '', el('div', f.name), el('div', f.email, 'quiet'), el('div', f.phone, 'quiet'), el('span', f.kind, 'tag')),
      signals(f.signals), f.why.join(', ') || 'Close to the average buyer']);
    return el('div', null, 'card', el('h3', `List ${l.list}: ${l.fans.length} fans for a ${l.ticket.toLowerCase()}`),
      el('p', `Every address was checked. ${l.bad_emails} failed and were replaced by the next best fan.`, 'quiet'),
      el('div', null, 'scroll', table(['Fan', 'Signals', 'Why this fan'], rows)));
  },
  companies(l) {
    const rows = l.companies.map((c) => [el('td', null, '', el('div', c.name), el('div', c.site, 'quiet')), signals(c.signals), c.why.join(', ') || 'Close to the average buyer']);
    return el('div', null, 'card', el('h3', `List ${l.list}: ${l.companies.length} companies for a hospitality box`),
      el('div', null, 'scroll', table(['Company', 'Signals', 'Why this company'], rows)));
  },
  research(r) {
    const person = (p) => el('div', null, '', el('div', `${p.name}, ${p.title}`), el('div', `${p.email} ${p.phone}`, 'quiet'));
    const rows = r.companies.map((c) => [c.name,
      el('td', null, '', ...c.people.map(person), ...c.left_out.map((p) => el('div', `Left out ${p.name}: ${p.why}`, 'quiet'))),
      el('td', null, 'quiet', ...c.pages.map((p) => el('div', p.url)))]);
    return el('div', null, 'card', el('h3', 'Decision makers found'), el('div', null, 'scroll', table(['Company', 'Who to write to', 'Pages read'], rows)));
  },
  replies(r) {
    return el('div', null, 'card', el('h3', 'What fans wrote back'),
      el('div', null, 'scroll', table(['Kind', 'Message'], r.replies.map((x) => [x.kind, x.message]))));
  },
  draft(d) {
    const card = el('div', null, 'card', el('h3', d.subject), el('p', `Draft D${d.id}. To ${d.to}.`, 'quiet'), el('div', d.body, 'letter'));
    if (d.quote) card.append(el('p', `Built on: "${d.quote}" (${d.url})`, 'note'));
    if (d.warning) card.append(el('p', d.warning, 'note warn'));
    const actions = el('div', null, 'actions');
    const decide = (label, decision, cls) => {
      const b = el('button', label, cls);
      b.onclick = async () => {
        actions.querySelectorAll('button').forEach((x) => { x.disabled = true; });
        try {
          const now = await api('drafts/' + d.id, { decision });
          const left = now.left_out ? ` ${now.left_out} asked us to stop since, so they were left out.` : '';
          actions.replaceChildren(el('strong', decision === 'approved' ? `Approved for ${now.recipients}.${left} Ask me to send the approved messages when you are ready.` : 'Rejected.'));
        } catch (e) { actions.replaceChildren(el('span', e.message, 'error')); }
      };
      return b;
    };
    actions.append(decide('Approve', 'approved'), decide('Reject', 'rejected', 'second'), el('span', 'Nothing is sent until you approve it.', 'quiet'));
    card.append(actions);
    return card;
  },
  sent(s) {
    return el('div', null, 'card', el('h3', `${s.draft} sent to ${s.sent}: ${s.subject}`),
      el('p', `${s.left_out ? s.left_out + ' left out because they asked us to stop. ' : ''}In this demo messages stop at an outbox. Nothing leaves this computer.`, 'quiet'));
  },
};

function trail(steps) {
  // The same step many times in a row is shown once, with a count.
  const shown = [];
  for (const s of steps) {
    const last = shown.at(-1);
    if (last && last.agent === s.agent && last.did === s.did && s.did !== 'hand_off') last.times += 1;
    else shown.push({ ...s, times: 1 });
  }
  return el('ul', null, 'trail', ...shown.map((s) => el('li', s.did === 'hand_off' ? `${AGENT[s.agent]} → ${AGENT[s.to]}` : `${AGENT[s.agent]} ${DID[s.did]}${s.times > 1 ? ` ×${s.times}` : ''}`)));
}

async function ask(message) {
  const talk = $('#talk'), button = $('#ask button');
  if (button.disabled) return;
  button.disabled = true;
  const mine = el('p', message, 'you'), wait = el('p', 'Working on it...', 'quiet');
  talk.append(mine, wait);
  talk.scrollTop = mine.offsetTop - talk.offsetTop;
  try {
    const r = await api('chat', { message });
    wait.replaceWith(trail(r.trail), el('p', r.answer, 'reply'), ...r.cards.map((c) => CARDS[c.type](c)));
  } catch (e) { wait.replaceWith(el('p', e.message, 'reply error')); }
  talk.scrollTop = mine.offsetTop - talk.offsetTop;
  button.disabled = false;
}

function show(inside) {
  $('#login').hidden = inside;
  $('#app').hidden = $('#logout').hidden = !inside;
  if (!inside) { $('#club').textContent = ''; $('#talk').replaceChildren(); }
}

async function load() {
  let d;
  try { d = await api('dashboard'); } catch { return show(false); }
  const o = d.overview;
  $('#club').textContent = o.club;
  $('#numbers').replaceChildren(...[[o.fans, 'fans'], [o.can_be_contacted, 'can be contacted'], [o.season_ticket_buyers, 'season buyers'], [o.premium_buyers, 'premium buyers'],
    [o.companies, 'companies'], [o.hospitality_buyers, 'hospitality buyers']]
    .map(([n, label]) => el('div', null, '', el('b', n.toLocaleString('en-US')), label)));
  $('#profiles').replaceChildren(...d.profiles.map(CARDS.profile));
  const rows = d.files.reduce((n, f) => n + f.rows, 0);
  $('#files summary').textContent = `${rows.toLocaleString('en-US')} rows from ${d.files.length} files`;
  $('#files ul').replaceChildren(...d.files.map((f) => el('li', `${f.file}: ${f.rows.toLocaleString('en-US')} rows, ${f.repeats} repeats ignored. ${f.problems.length ? 'Skipped: ' + f.problems.join('; ') : 'No problems.'}`)));
  $('#brain').textContent = d.brain === 'Claude' ? 'Answers come from Claude. Please check them.' : 'Running offline with a scripted assistant.';
  $('#ideas').replaceChildren(...IDEAS.map((i) => { const b = el('button', i, 'second'); b.onclick = () => ask(i); return b; }));
  show(true);
}

$('#login-form').onsubmit = async (e) => {
  e.preventDefault();
  const error = $('#login-form .error');
  error.textContent = '';
  try { await api('login', Object.fromEntries(new FormData(e.target))); e.target.reset(); await load(); } catch (x) { error.textContent = x.message; }
};
$('#logout').onclick = async () => { await api('logout', {}).catch(() => {}); show(false); };
$('#ask').onsubmit = (e) => { e.preventDefault(); const m = e.target.message.value.trim(); if (m) { e.target.reset(); ask(m); } };
load();
