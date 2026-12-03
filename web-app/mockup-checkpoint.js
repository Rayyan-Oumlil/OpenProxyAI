import './src/index.css';
import './src/design.css';
import { gsap } from 'gsap';
import { MotionPathPlugin } from 'gsap/MotionPathPlugin';
gsap.registerPlugin(MotionPathPlugin);

const $ = id => document.getElementById(id);
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const stage = $('stage'), wires = $('wires'), packet = $('packet');
const SOURCES = ['people', 'apps', 'agents'], DESTS = ['models', 'tools', 'else'];
let paths = {}, ambient, run, count = 0;

function box(el) {
  const a = el.getBoundingClientRect(), s = stage.getBoundingClientRect();
  return { l: a.left - s.left, r: a.right - s.left, cx: a.left - s.left + a.width / 2, cy: a.top - s.top + a.height / 2 };
}
function layout() {
  const g = box($('gate'));
  const curve = (x1, y1, x2, y2) => `M${x1} ${y1} C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}`;
  paths = {};
  SOURCES.forEach(id => { const b = box($(id)); paths[id] = curve(b.r, b.cy, g.cx, g.cy); });
  DESTS.forEach(id => { const b = box($(id)); paths[id] = curve(g.cx, g.cy, b.l, b.cy); });
  wires.innerHTML = Object.entries(paths).map(([id, d]) => `<path class="${id === 'else' ? 'no' : ''}" d="${d}"/>`).join('');
  if (still) return;
  ambient?.revert();
  ambient = gsap.context(() => {
    gsap.to('#wires path', { strokeDashoffset: -20, duration: 1.5, ease: 'none', repeat: -1 });
    document.querySelectorAll('.dot').forEach(d => d.remove());
    SOURCES.forEach((id, i) => {
      const dot = stage.appendChild(Object.assign(document.createElement('span'), { className: 'dot' }));
      const to = ['models', 'tools'][i % 2];
      const opts = d => ({ path: d });
      gsap.timeline({ repeat: -1, repeatDelay: 1.1, delay: i * 0.9 })
        .set(dot, { xPercent: -50, yPercent: -50, backgroundColor: '#1c1b18' })
        .to(dot, { opacity: 1, duration: 0.2 })
        .to(dot, { motionPath: opts(paths[id]), duration: 1.3, ease: 'power1.in' }, '<')
        .set(dot, { backgroundColor: '#1f7a54' })
        .to(dot, { motionPath: opts(paths[to]), duration: 1.2, ease: 'power1.out' })
        .to(dot, { opacity: 0, duration: 0.2 }, '-=0.2');
    });
  }, stage);
}

function luhn(d) { return [...d].reverse().reduce((t, c, i) => { const v = +c * (i % 2 ? 2 : 1); return t + (v > 9 ? v - 9 : v); }, 0) % 10 === 0; }
function scan(raw) {
  const text = raw.normalize('NFKC').replace(/\p{Cf}/gu, '');
  const hits = [];
  const add = (kind, m) => hits.push({ kind, start: m.index, end: m.index + m[0].length });
  for (const m of text.matchAll(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g)) add('Email address', m);
  for (const m of text.matchAll(/(?<!\d)(\d{3})([-. ])(\d{2})\2(\d{4})(?!\d)/g))
    if (m[1] >= '001' && m[1] <= '899' && m[1] !== '666' && m[3] !== '00' && m[4] !== '0000') add('Social Security number', m);
  for (const m of text.matchAll(/(?<!\d)\d(?:[ -]?\d)*(?!\d)/g)) {
    const d = m[0].replace(/\D/g, '');
    if (d.length >= 13 && d.length <= 19 && luhn(d)) add('Payment card number', m);
  }
  return { text, hits: hits.sort((a, b) => a.start - b.start) };
}
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
}
function writeRecord({ text, hits }, id) {
  const bad = hits.length > 0;
  const head = el('div', 'head');
  head.append(el('span', `badge ${bad ? 'stop' : 'ok'}`, bad ? 'Stopped' : 'Allowed'), el('span', 'muted', id));
  const body = el('div', 'body');
  let cursor = 0;
  for (const h of hits) {
    if (h.start < cursor) continue;
    body.append(text.slice(cursor, h.start), el('span', 'redact', 'REDACTED'));
    cursor = h.end;
  }
  body.append(text.slice(cursor));
  const meta = el('div', 'meta');
  [['found', bad ? [...new Set(hits.map(h => h.kind))].join(', ') : 'nothing sensitive'], ['reached the model', bad ? 'no' : 'yes']].forEach(([k, v]) => {
    const item = el('span', 'muted', `${k} `);
    item.append(el('b', '', v));
    meta.append(item);
  });
  $('receipt').replaceChildren(head, body, meta);
  if (still) return;
  gsap.from('#receipt > *', { opacity: 0, y: 8, stagger: 0.09, duration: 0.4, ease: 'power3.out' });
  gsap.from('#receipt .badge', { scale: 1.9, rotate: -8, duration: 0.45, ease: 'back.out(2.4)' });
  gsap.from('#receipt .redact', { clipPath: 'inset(0 100% 0 0)', duration: 0.5, delay: 0.2, ease: 'power2.inOut' });
}

function send(text) {
  if (!text.trim()) return;
  const result = scan(text), found = result.hits.map(h => h.kind), bad = found.length > 0, dest = bad ? 'else' : 'models';
  run?.progress(1).kill();
  gsap.set(['#models', '#else', '#people'], { clearProps: 'transform' });
  packet.textContent = 'request';
  document.querySelectorAll('[data-s]').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.s === text)));
  $('receipt').replaceChildren(el('div', 'head'));
  $('receipt').firstChild.append(el('span', 'badge wait', 'Checking'));
  const record = () => {
    count += 1;
    writeRecord(result, 'Sample ' + String(count).padStart(4, '0'));
  };
  if (!still) gsap.fromTo('#beam', { xPercent: -100, opacity: 1 }, { xPercent: 260, duration: 0.9, ease: 'power1.inOut', onComplete: () => gsap.set('#beam', { opacity: 0 }) });
  if (still) { record(); return; }
  run = gsap.timeline()
    .set(packet, { xPercent: -50, yPercent: -50, backgroundColor: '#1c1b18', scale: 1 })
    .fromTo('#people', { scale: 1 }, { scale: 1.1, duration: 0.18, yoyo: true, repeat: 1 })
    .to(packet, { opacity: 1, duration: 0.15 }, '<')
    .to(packet, { motionPath: { path: paths.people }, duration: 0.9, ease: 'power2.inOut' }, '<')
    .to('#gate', { scale: 0.9, duration: 0.18, yoyo: true, repeat: 1 })
    .add(() => { packet.textContent = bad ? found[0] : 'clean'; record(); })
    .to(packet, { backgroundColor: bad ? '#b3361f' : '#1f7a54', duration: 0.2 });
  if (bad) {
    run.to('#tile', { fill: '#b3361f', duration: 0.12 }, '<')
      .fromTo('#shock', { scale: 1, opacity: 0.9 }, { scale: 2.8, opacity: 0, duration: 0.7, ease: 'power2.out' }, '<')
      .fromTo('#gate', { x: -7 }, { x: 0, duration: 0.5, ease: 'elastic.out(1.4, 0.25)' }, '<');
  }
  run.to(packet, { motionPath: { path: paths[dest] }, duration: 0.8, ease: 'power2.out' }, '+=0.35')
    .fromTo('#' + dest, { scale: 1 }, { scale: 1.14, duration: 0.2, yoyo: true, repeat: 1 }, '-=0.15')
    .to(packet, { opacity: 0, scale: 0.6, duration: 0.3 }, '-=0.2')
    .to('#tile', { fill: '#1c1b18', duration: 0.3 }, '<');
}

$('f').addEventListener('submit', e => { e.preventDefault(); send($('q').value); });
document.querySelectorAll('[data-s]').forEach(b => b.addEventListener('click', () => { $('q').value = b.dataset.s; send(b.dataset.s); }));

await document.fonts.ready;
requestAnimationFrame(() => {
  layout();
  let t, w = stage.clientWidth;
  new ResizeObserver(() => { if (stage.clientWidth === w) return; w = stage.clientWidth; clearTimeout(t); t = setTimeout(() => { run?.progress(1).kill(); layout(); }, 100); }).observe(stage);
  if (!still) {
    gsap.from('.col .chip', { opacity: 0, y: 14, filter: 'blur(8px)', stagger: 0.08, duration: 0.7, ease: 'power3.out', clearProps: 'all', onComplete: layout });
    setTimeout(() => send('Policyholder 123-45-6789'), 1800);
  }
});
