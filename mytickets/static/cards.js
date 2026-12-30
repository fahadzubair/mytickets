// The cards that appear in the chat and on the other screens.
import { api, avatar, busy, button, count, el, icon, openSheet, tag, toast } from './ui.js';

export const changed = { now: () => {} };  // Called after anything is approved, edited or sent
const STATUS = {
  waiting: ['Needs you', 'warm', 'alert'], approved: ['Approved', 'good', 'check'], sent: ['Sent', 'good', 'check'], rejected: ['Rejected', '', 'x'],
};
export const KIND = {
  interested: ['Interested', 'good', 'check'], question: ['Question', 'cool', 'chat'], price: ['Price worry', 'warm', 'alert'],
  stop: ['Asked to stop', '', 'x'], other: ['Other', '', 'chat'],
};
const live = new Set();  // Every draft card on screen, so the same draft looks the same everywhere

export function repaint(drafts) {
  for (const card of live) {
    if (!card.node.isConnected) { live.delete(card); continue; }
    const now = drafts.find((d) => d.id === card.id);
    if (now && !card.editing) card.paint(now);
  }
}

function heading(name, sub, chip, pic) {
  return el('div', null, 'card-head', avatar(name, pic), el('div', null, 'grow', el('h3', name), el('p', sub, 'quiet')), chip);
}

export function draftCard(first) {
  const node = el('article', null, 'card'), card = { id: first.id, node, editing: false, paint };
  live.add(card);

  function paint(d) {
    card.editing = false;
    const name = d.who || (d.recipients === 0 && !d.list ? 'Nobody to reach' : count(d.recipients, 'fan'));
    const group = d.list ? d.to.split(': ')[1] : '';
    const sub = d.url ? d.to.slice(d.who.length + 2) : d.list ? `${group[0].toUpperCase()}${group.slice(1)} · list ${d.list}` : 'Answer to a fan';
    const inner = el('div', null, 'letter', el('p', null, 'letter-head', icon('spark'), el('span', d.status === 'waiting' ? 'Written for you to check' : 'The message')),
      el('strong', d.subject), el('p', d.body, 'words'));
    node.replaceChildren(heading(name, sub, tag(...STATUS[d.status]), d.who ? null : 'users'));
    if (d.quote) node.append(el('blockquote', null, '', el('p', d.quote), d.url ? el('cite', `From ${d.url.replace('https://', '')}`) : null));
    node.append(inner);
    if (d.warning && d.status !== 'rejected') node.append(el('p', null, 'note', icon('alert'), el('span', d.warning)));
    if (d.left_out && d.status !== 'rejected') node.append(el('p', `${count(d.left_out, 'person', 'people')} can no longer be contacted, so they are left out.`, 'quiet'));
    const act = (path, body, done, method) => async (e) => {
      try {
        const now = await busy(e.currentTarget, () => api(path, body, method));
        paint(now);
        toast(done(now));
        changed.now();
      } catch (x) { toast(x.message); changed.now(); }
    };
    if (d.status === 'waiting') node.append(el('div', null, 'actions',
      button('Approve', act(`drafts/${d.id}`, { decision: 'approved' }, () => 'Approved. Press Send when you are ready.'), { cls: 'primary', pic: 'check' }),
      button('Edit', () => edit(d), { pic: 'pencil' }),
      button('Reject', act(`drafts/${d.id}`, { decision: 'rejected' }, () => 'Rejected. It will not be sent.'), { cls: 'ghost' })));
    if (d.status === 'approved') node.append(el('div', null, 'actions',
      button(`Send to ${d.who || count(d.recipients, 'fan')}`, act(`drafts/${d.id}/send`, {}, (n) => `Sent to ${count(n.sent, 'person', 'people')}. In this demo it stops at the outbox.`), { cls: 'primary', pic: 'up' })));
  }

  function edit(d) {
    card.editing = true;
    const subject = el('input'), body = el('textarea'), error = el('p', null, 'error');
    subject.value = d.subject; subject.maxLength = 80; subject.id = `s${d.id}`;
    body.value = d.template; body.maxLength = 900; body.rows = 9; body.id = `b${d.id}`;
    error.setAttribute('role', 'alert');
    const label = (text, forId) => { const l = el('label', text); l.htmlFor = forId; return l; };
    const form = el('form', null, 'letter', label('Subject', subject.id), subject, label('Message', body.id), body,
      el('p', '{first_name} becomes each person\'s name.', 'quiet'), error);
    const save = button('Save', null, { cls: 'primary', pic: 'check' });
    save.type = 'submit';
    form.append(el('div', null, 'actions', save, button('Cancel', () => paint(d), { cls: 'ghost' })));
    form.onsubmit = async (e) => {
      e.preventDefault();
      try {
        paint(await busy(save, () => api(`drafts/${d.id}`, { subject: subject.value, body: body.value }, 'PUT')));
        toast('Saved. It still needs your approval.');
        changed.now();
      } catch (x) { error.textContent = x.message; }
    };
    node.querySelector('.letter').replaceWith(form);
    node.querySelector(':scope > .actions').remove();
    subject.focus();
  }

  paint(first);
  return node;
}

export function replyCard(r) {
  const node = el('article', null, 'card', heading(r.name, `${r.fan_kind} · wrote back`, tag(...KIND[r.kind])), el('blockquote', null, '', el('p', r.message)));
  if (r.kind === 'stop') node.append(el('p', 'Taken off every list as soon as this arrived.', 'quiet'));
  else if (!r.can_answer) node.append(el('p', 'This fan has not agreed to marketing messages, so the app will not write to them.', 'quiet'));
  else {
    const error = el('p', null, 'error');
    error.setAttribute('role', 'alert');
    node.append(el('div', null, 'actions', button('Write an answer', async (e) => {
      const b = e.currentTarget;
      try {
        const draft = await busy(b, () => api(`replies/${r.id}/answer`, {}));
        const card = draftCard(draft);
        node.replaceWith(card);
        card.querySelector('button')?.focus();
        changed.now();
      } catch (x) { error.textContent = x.message; b.hidden = true; }
    }, { pic: 'spark' })), error);
  }
  return node;
}

function copyLine(label, value) {
  const b = el('button', null, 'icon', icon('copy'));
  b.type = 'button';
  b.setAttribute('aria-label', `Copy ${label.toLowerCase()}`);
  b.onclick = async () => {
    try { await navigator.clipboard.writeText(value); b.replaceChildren(icon('check')); setTimeout(() => b.replaceChildren(icon('copy')), 1500); } catch { /* The text can still be selected by hand. */ }
  };
  return el('div', null, 'contact', el('div', null, 'grow', el('span', label, 'quiet'), el('span', value)), b);
}

const groups = (signals) => el('dl', null, 'signals', ...Object.entries(signals).filter(([, found]) => found.length)
  .map(([group, found]) => el('div', null, '', el('dt', group), el('dd', null, 'chips', ...found.map((f) => tag(f))))));
const reasons = (why) => el('ul', null, 'reasons', ...(why.length ? why : ['Close to the average buyer']).map((w) => el('li', null, '', icon('check'), el('span', w))));

export function openFan(f, ticket) {
  openSheet(f.name, el('p', `${f.kind} · ${f.fan} · picked for a ${ticket.toLowerCase()}`, 'quiet'),
    copyLine('Email, checked', f.email), f.phone ? copyLine('Phone', f.phone) : null,
    el('h3', 'Why this fan'), reasons(f.why), el('h3', 'Signals'), groups(f.signals));
}

export function openCompany(c) {
  const found = c.people ? [
    el('h3', 'Decision makers'),
    ...c.people.map((p) => el('div', null, 'person', el('strong', p.name), el('span', p.title, 'quiet'), copyLine('Email, checked', p.email), copyLine('Phone', p.phone))),
    ...c.left_out.map((p) => el('p', `Left out ${p.name}, ${p.title}: ${p.why}.`, 'quiet')),
    el('h3', 'Pages read'), ...c.pages.map((p) => el('p', null, 'source', icon('globe'), el('span', p.url.replace('https://', ''))))] : [];
  openSheet(c.name, el('p', c.site, 'quiet'), el('h3', 'Why this company'), reasons(c.why), ...found, el('h3', 'Signals'), groups(c.signals));
}

// One row per lead. Pressing it opens everything known about them.
export function leadRow(lead, list) {
  const fan = list.type === 'leads';
  const row = el('button', null, 'row', avatar(lead.name, fan ? null : 'building'),
    el('span', null, 'grow', el('strong', lead.name), el('span', fan ? lead.email : lead.site, 'quiet')),
    el('span', lead.why.join(', ') || 'Close to the average buyer', 'why quiet'), fan ? tag(lead.kind) : null, icon('right'));
  row.type = 'button';
  row.onclick = () => (fan ? openFan(lead, list.ticket) : openCompany(lead));
  return row;
}

export function profileCard(p) {
  const card = el('article', null, 'card', el('div', null, 'card-head', el('div', null, 'grow', el('h3', p.ticket), el('p', count(p.buyers, 'past buyer'), 'quiet')),
    p.ready ? tag(`${p.better_than_random}x better than random`, 'good', 'check') : tag('Not enough buyers', 'warm', 'alert')));
  if (!p.ready) return card.append(el('p', p.why)), card;
  const most = Math.max(...p.traits.map((t) => t.times_more_common));
  card.append(el('p', 'How much more common each signal is among buyers than everyone else', 'quiet'), el('ul', null, 'bars', ...p.traits.map((t) => {
    const bar = el('span', null, 'bar');
    bar.style.width = `${Math.round((t.times_more_common / most) * 100)}%`;
    return el('li', null, '', el('span', t.signal), el('b', `${t.times_more_common}x`), el('span', null, 'track', bar));
  })));
  return card;
}
