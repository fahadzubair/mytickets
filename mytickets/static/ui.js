// Small helpers shared by every screen.
export const $ = (s) => document.querySelector(s);

// Text is always added as text, never as HTML, so nothing a fan, a web page or an agent writes can run here.
export function el(tag, text, cls, ...children) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  node.append(...children.filter((c) => c != null));
  return node;
}

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `/static/icons.svg#${name}`);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

export function button(label, act, { cls = 'second', pic } = {}) {
  const b = el('button', null, cls, pic && icon(pic), el('span', label));
  b.type = 'button';
  b.onclick = act;
  return b;
}

// Runs a slow action with the button switched off, so it can't be pressed twice.
export async function busy(b, work) {
  b.disabled = true;
  b.setAttribute('aria-busy', 'true');
  try { return await work(); } finally { b.disabled = false; b.removeAttribute('aria-busy'); }
}

export const count = (n, one, many = one + 's') => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;

export function avatar(name, pic) {
  const initials = name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  const a = el('span', pic ? null : initials, 'avatar', pic && icon(pic));
  a.setAttribute('aria-hidden', 'true');
  return a;
}

export function tag(text, tone = '', pic) { return el('span', null, `tag ${tone}`, pic && icon(pic), el('span', text)); }

let hide;
export function toast(message) {
  const t = $('#toast');
  t.textContent = message;
  t.classList.add('on');
  clearTimeout(hide);
  hide = setTimeout(() => t.classList.remove('on'), 4000);
}

// Buttons that act as a filter. `options` is [value, label, count].
export function filters(label, options, chosen, choose) {
  const group = el('div', null, 'chips');
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', label);
  group.append(...options.map(([value, text, n]) => {
    const b = el('button', null, 'chip', el('span', text), n == null ? null : el('b', n));
    b.type = 'button';
    b.dataset.value = value;
    b.setAttribute('aria-pressed', String(value === chosen));
    b.onclick = () => {
      group.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      choose(value);
    };
    return b;
  }));
  return group;
}

export function empty(pic, title, text, ...actions) {
  return el('div', null, 'empty', icon(pic), el('h2', title), el('p', text, 'quiet'), el('div', null, 'actions', ...actions));
}

// A panel that slides in. The browser's own dialog keeps the keyboard inside it and closes it with Escape.
export function openSheet(title, ...children) {
  const sheet = $('#sheet'), opener = document.activeElement;
  const close = el('button', null, 'icon', icon('x'));
  close.type = 'button';
  close.setAttribute('aria-label', 'Close');
  close.onclick = () => sheet.close();
  const h = el('h2', title);
  h.id = 'sheet-title';
  sheet.replaceChildren(el('div', null, 'sheet-head', h, close), el('div', null, 'sheet-body', ...children));
  sheet.onclick = (e) => { if (e.target === sheet) sheet.close(); };
  sheet.onclose = () => { if (opener?.isConnected) opener.focus(); };
  if (!sheet.open) sheet.showModal();
}

export const session = { expired: () => {} };

export async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  let r;
  try {
    r = await fetch('/api/' + path, body === undefined ? {} : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch { throw new Error('Could not reach the app. Check it is running, then try again.'); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== 'login') session.expired();
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.');
  return data;
}
