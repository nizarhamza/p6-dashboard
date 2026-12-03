/* p6-dashboard front end: one dataset (window.P6DASH, built by p6_dashboard.extract), filters, six views.
   Plain JavaScript and SVG, no dependency. Every figure is recomputed from the activities in scope. */
'use strict';
const D = window.P6DASH;
const X = {}; D.fields.forEach((f, i) => { X[f] = i; });
const A = D.acts, N = D.months.length, P = D.project, W = D.wbs;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const STATUS = ['Not started', 'In progress', 'Completed'];
const CRIT = ['Critical', 'Near critical', 'Non critical', 'Completed'];
const TYPE = ['Task', 'Start milestone', 'Finish milestone', 'Level of effort', 'WBS summary', 'Resource dependent'];
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fmt = (v, d = 1) => (Number.isFinite(v) ? v : 0).toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
const pct = (v, d = 1) => fmt(v, d) + '%';
const qty = v => Math.round(v).toLocaleString('en-US');
const sgn = v => (v > 0 ? '+' : '') + fmt(v, v % 1 ? 1 : 0);
function dstr(d) { if (d == null) return '-'; const t = new Date(Math.floor(d) * 864e5); return String(t.getUTCDate()).padStart(2, '0') + '-' + MON[t.getUTCMonth()] + '-' + String(t.getUTCFullYear()).slice(2); }
function mstr(d) { const t = new Date(d * 864e5); return MON[t.getUTCMonth()] + ' ' + String(t.getUTCFullYear()).slice(2); }
const label = a => a[X.id] + ' - ' + a[X.name];
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const isMs = a => a[X.type] === 1 || a[X.type] === 2;
// chart widths in CSS pixels, so SVG text keeps its 12px size: the columns of .cols (2fr 1fr) and .cols.even, gap 36px
function colW(kind) {
  const w = Math.max(320, $('view').clientWidth), one = w < 1000;
  return Math.floor(one || kind === 'full' ? w : kind === 'big' ? (w - 36) * 2 / 3 : (w - 36) / 2);
}

// ---------------------------------------------------------------- dimensions (filters and breakdowns)
function ancestor(i, depth) { const chain = []; while (i >= 0) { chain.push(i); i = W[i][3]; } chain.reverse(); return chain[depth] ?? -1; }
function levelDim(depth, name) {
  const nodes = [], idx = new Map(), of = new Int32Array(A.length);
  A.forEach((a, k) => {
    const n = ancestor(a[X.wbs], depth);
    if (!idx.has(n)) { idx.set(n, nodes.length); nodes.push(n < 0 ? (depth === 1 ? '(Project level)' : '(Above this level)') : W[n][1]); }
    of[k] = idx.get(n);
  });
  return {key: 'wbs' + depth, name, values: nodes, of: k => of[k]};
}
const DIMS = [levelDim(1, 'WBS level 1'), levelDim(2, 'WBS level 2')];
D.codes.forEach((c, j) => DIMS.push({key: 'code' + j, name: c.name, values: c.values, of: k => A[k][X.codes][j]}));
DIMS.push({key: 'status', name: 'Status', values: STATUS, of: k => A[k][X.status]});
DIMS.push({key: 'crit', name: 'Criticality', values: CRIT, of: k => A[k][X.crit]});
const DIM = Object.fromEntries(DIMS.map(d => [d.key, d]));

// ---------------------------------------------------------------- state
const S = {view: 'overview', f: {}, q: '', group: D.codes.length ? 'code0' : 'wbs1', open: new Set([0]),
  acts: {mode: 'all', sort: 'fvar', dir: -1, limit: 100}};
DIMS.forEach(d => { S.f[d.key] = new Set(); });
let IN = A.map((_, k) => k);  // activities in scope (indexes)

function matches(k, skip) {
  for (const d of DIMS) { if (d.key !== skip && S.f[d.key].size && !S.f[d.key].has(d.of(k))) return false; }
  if (S.q) { const t = (A[k][X.id] + ' ' + A[k][X.name]).toLowerCase(); if (!t.includes(S.q)) return false; }
  return true;
}
function refilter() { IN = A.map((_, k) => k).filter(k => matches(k)); }
const anyFilter = () => !!S.q || DIMS.some(d => S.f[d.key].size);

// ---------------------------------------------------------------- figures
function agg(ks) {
  const r = {n: 0, w: 0, blw: 0, ev: 0, pv: 0, done: 0, active: 0, todo: 0, crit: 0, near: 0, neg: 0, late: 0, withBl: 0, slipSum: 0,
    bf: null, cf: null, last: null, worst: null};
  for (const k of ks) {
    const a = A[k]; r.n++; r.w += a[X.w]; r.blw += a[X.blw]; r.ev += a[X.ev]; r.pv += a[X.pv];
    const st = a[X.status]; if (st === 2) r.done++; else if (st === 1) r.active++; else r.todo++;
    if (a[X.crit] === 0) r.crit++; else if (a[X.crit] === 1) r.near++;
    if (a[X.tf] != null && a[X.tf] < 0) r.neg++;
    const fv = a[X.fvar];
    if (fv != null) { r.withBl++; r.slipSum += fv; if (fv > 5 && st !== 2) r.late++; if (st !== 2 && (r.worst == null || fv > r.worst)) r.worst = fv; }
    if (a[X.bf] != null && (r.bf == null || a[X.bf] > r.bf)) r.bf = a[X.bf];
    if (a[X.cf] != null && (r.cf == null || a[X.cf] > r.cf)) { r.cf = a[X.cf]; r.last = a; }
  }
  r.planned = r.blw ? 100 * r.pv / r.blw : 0;
  r.earned = r.w ? 100 * r.ev / r.w : 0;
  r.spi = r.pv ? r.ev / r.pv : null;
  r.slip = r.last ? r.last[X.fvar] : null;  // finish variance of the activity that finishes last, working days
  return r;
}
function total() { const r = agg(IN); if (!anyFilter()) { r.cf = P.finish; r.bf = P.bl_finish; r.slip = P.slip_wd; } return r; }
function curves(ks) {
  const pl = new Float64Array(N), ev = new Float64Array(N), fc = new Float64Array(N);
  const add = (s, out) => { if (s) for (let i = 1; i < s.length; i++) out[s[0] + i - 1] += s[i]; };
  for (const k of ks) { const c = D.curves[k]; add(c[0], pl); add(c[1], ev); add(c[2], fc); }
  for (let i = 1; i < N; i++) { pl[i] += pl[i - 1]; ev[i] += ev[i - 1]; fc[i] += fc[i - 1]; }
  return {pl, ev, fc};
}
const spiTone = s => s == null ? '' : s >= 1 ? 'var(--good)' : s >= .9 ? 'var(--warn)' : 'var(--bad)';
const varTone = v => v == null ? 'none' : v > 5 ? 'bad' : v > 0 ? 'warn' : 'good';
const pill = v => v == null ? '<span class="pill none">n/a</span>' : `<span class="pill ${varTone(v)}">${sgn(v)}d</span>`;

// ---------------------------------------------------------------- tooltip
const TIP = $('tip');
function tip(e, html) { TIP.innerHTML = html; TIP.classList.add('show'); const x = Math.min(e.clientX + 14, innerWidth - TIP.offsetWidth - 8); TIP.style.left = x + 'px'; TIP.style.top = (e.clientY + 14) + 'px'; }
function untip() { TIP.classList.remove('show'); }
const tipRows = (title, rows) => `<b>${esc(title)}</b>` + rows.map(([k, v]) => `<div class="r"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join('');
function bindTips(root) { root.querySelectorAll('[data-tip]').forEach(el => { el.addEventListener('mousemove', e => tip(e, el.dataset.tip)); el.addEventListener('mouseleave', untip); }); }

// ---------------------------------------------------------------- filter bar
let POP = null;
function closePop() { if (POP) { POP.remove(); POP = null; document.querySelectorAll('.fbtn[aria-expanded=true]').forEach(b => b.setAttribute('aria-expanded', 'false')); } }
function renderFilters() {
  const shown = DIMS.filter(d => d.values.length > 1);
  $('fbar').innerHTML = `<span class="kicker">Filter</span>` + shown.map(d => {
    const n = S.f[d.key].size;
    const txt = n === 0 ? 'All' : n === 1 ? d.values[[...S.f[d.key]][0]] : n + ' selected';
    return `<button class="fbtn ${n ? 'on' : ''}" type="button" data-dim="${d.key}" aria-haspopup="true" aria-expanded="false">${esc(d.name)}: ${esc(txt.length > 28 ? txt.slice(0, 27) + '…' : txt)} <span class="caret" aria-hidden="true">&#9662;</span></button>`;
  }).join('') + `<input class="search" id="q" type="search" placeholder="Search Activity ID or name" value="${esc(S.q)}" aria-label="Search activities">`
    + (anyFilter() ? `<button class="clear" type="button" id="clear">Clear all</button>` : '')
    + `<span class="scope">${IN.length.toLocaleString('en-US')} of ${A.length.toLocaleString('en-US')} activities</span>`;
  $('fbar').querySelectorAll('.fbtn').forEach(b => b.onclick = e => { e.stopPropagation(); openPop(b); });
  const q = $('q');
  q.oninput = () => { S.q = q.value.trim().toLowerCase(); const pos = q.selectionStart; update(); const q2 = $('q'); q2.focus(); q2.setSelectionRange(pos, pos); };
  if ($('clear')) $('clear').onclick = () => { DIMS.forEach(d => S.f[d.key].clear()); S.q = ''; update(); };
}
function openPop(btn) {
  const key = btn.dataset.dim, was = POP && POP.dataset.dim === key;
  closePop(); if (was) return;
  const d = DIM[key], counts = new Map();
  A.forEach((_, k) => { if (matches(k, key)) { const v = d.of(k); counts.set(v, (counts.get(v) || 0) + 1); } });
  const order = d.values.map((_, i) => i).sort((p, q) => key.startsWith('code') || key.startsWith('wbs') ? (counts.get(q) || 0) - (counts.get(p) || 0) : p - q);
  POP = document.createElement('div'); POP.className = 'pop'; POP.dataset.dim = key; POP.setAttribute('role', 'dialog'); POP.setAttribute('aria-label', d.name);
  POP.innerHTML = `<div class="ptools">${d.values.length > 10 ? `<input class="search" type="search" placeholder="Find a value" aria-label="Find a value">` : '<span class="kicker">' + esc(d.name) + '</span>'}
    <button class="clear" type="button" data-act="none">Clear</button></div>
    <ul>${order.map(i => `<li class="${counts.get(i) ? '' : 'zero'}" data-txt="${esc(d.values[i].toLowerCase())}"><label><input type="checkbox" value="${i}" ${S.f[key].has(i) ? 'checked' : ''}><span>${esc(d.values[i])}</span><span class="n">${counts.get(i) || 0}</span></label></li>`).join('')}</ul>`;
  document.body.appendChild(POP);
  const r = btn.getBoundingClientRect();
  POP.style.left = Math.max(8, Math.min(r.left + scrollX, scrollX + innerWidth - POP.offsetWidth - 8)) + 'px';
  POP.style.top = (r.bottom + scrollY + 4) + 'px';
  btn.setAttribute('aria-expanded', 'true');
  POP.addEventListener('click', e => e.stopPropagation());
  POP.querySelectorAll('input[type=checkbox]').forEach(cb => cb.onchange = () => {
    const v = +cb.value; if (cb.checked) S.f[key].add(v); else S.f[key].delete(v); update(true);
  });
  POP.querySelector('[data-act=none]').onclick = () => { S.f[key].clear(); POP.querySelectorAll('input[type=checkbox]').forEach(cb => { cb.checked = false; }); update(true); };
  const find = POP.querySelector('input[type=search]');
  if (find) { find.focus(); find.oninput = () => { const t = find.value.toLowerCase(); POP.querySelectorAll('li').forEach(li => { li.hidden = !li.dataset.txt.includes(t); }); }; }
  else POP.querySelector('input[type=checkbox]')?.focus();
}
document.addEventListener('click', closePop);
document.addEventListener('keydown', e => { if (e.key === 'Escape') { closePop(); closeDrawer(); } });

// ---------------------------------------------------------------- shared blocks
function kpis(T) {
  const k = (name, v, s, color, cls = '') => `<div class="kpi"><div class="k">${name}</div><div class="v ${cls}" style="${color ? 'color:' + color : ''}">${v}</div><div class="s">${s}</div></div>`;
  return `<section class="kpis" aria-label="Key figures">
    ${k('Planned', pct(T.planned), 'baseline at the data date', 'var(--pv)')}
    ${k('Earned', pct(T.earned), 'performance % complete', 'var(--accent)')}
    ${k('SPI', T.spi == null ? '-' : fmt(T.spi, 2), 'earned / planned', spiTone(T.spi))}
    ${k('Forecast finish', dstr(T.cf), 'baseline ' + dstr(T.bf), '', 'date')}
    ${k('Finish variance', T.slip == null ? '-' : sgn(T.slip) + '<small>wd</small>', 'working days vs baseline', T.slip > 0 ? 'var(--bad)' : 'var(--good)')}
    ${k('Critical open', T.crit.toLocaleString('en-US'), `${T.neg} with negative float`, T.crit ? 'var(--bad)' : '')}
  </section>`;
}
function groupRows(dimKey, ks) {
  const d = DIM[dimKey], g = new Map();
  for (const k of ks) { const v = d.of(k); if (!g.has(v)) g.set(v, []); g.get(v).push(k); }
  return [...g.entries()].map(([v, list]) => ({v, name: d.values[v], ...agg(list)}))
    .sort((p, q) => (p.name.startsWith('(') - q.name.startsWith('(')) || q.w - p.w || q.n - p.n);
}
function groupBars(dimKey, ks, limit) {
  let rows = groupRows(dimKey, ks); const more = limit && rows.length > limit ? rows.length - limit : 0;
  if (more) rows = rows.slice(0, limit);
  if (!rows.length) return '<p class="empty">No activity in scope.</p>';
  return `<div class="grp head" role="presentation"><span>${esc(DIM[dimKey].name)}</span><span class="track" style="background:none"></span><span class="n">Earned</span><span class="n pvn">Planned</span><span class="n">SPI</span></div>`
    + rows.map(r => `<button type="button" class="grp ${S.f[dimKey].has(r.v) ? 'sel' : ''}" data-dim="${dimKey}" data-v="${r.v}" aria-pressed="${S.f[dimKey].has(r.v)}"
      data-tip="${esc(tipRows(r.name, [['Activities', r.n], ['Weight', pct(100 * r.w / (D.totals.budget || 1), 2) + ' of project'], ['Planned', pct(r.planned)], ['Earned', pct(r.earned)], ['SPI', r.spi == null ? '-' : fmt(r.spi, 2)], ['Critical open', r.crit]]))}">
      <span class="lbl">${esc(r.name)}</span><span class="track"><span class="ev" style="width:${Math.min(100, r.earned)}%"></span><span class="pv" style="left:calc(${Math.min(100, r.planned)}% - 1px)"></span></span>
      <span class="n" style="color:var(--accent)">${pct(r.earned, 0)}</span><span class="n pvn" style="color:var(--pv)">${pct(r.planned, 0)}</span><span class="n" style="color:${spiTone(r.spi)}">${r.spi == null ? '-' : fmt(r.spi, 2)}</span></button>`).join('')
    + (more ? `<p class="note">${more} more in the Breakdown view.</p>` : '');
}
function bindGroups(root) { root.querySelectorAll('.grp[data-dim]').forEach(b => b.onclick = () => { const s = S.f[b.dataset.dim], v = +b.dataset.v; if (s.has(v)) s.delete(v); else s.add(v); update(); }); }

function sCurve(ks, T, height = 330, Wd = colW('full')) {
  const C = curves(ks), M = D.months, dd = P.dd;
  const blw = T.blw || 1, w = T.w || 1, evDD = 100 * T.ev / w, pvDD = 100 * T.pv / blw;
  const H = height, L = 46, R = 14, Tp = 12, B = 30, x0 = M[0], x1 = M[N - 1];
  const xs = t => L + (t - x0) / (x1 - x0) * (Wd - L - R), ys = v => Tp + (1 - Math.max(0, Math.min(105, v)) / 105) * (H - Tp - B);
  const pl = [...M.keys()].map(i => [M[i], 100 * C.pl[i] / blw]);
  const ev = [...M.keys()].filter(i => M[i] <= dd).map(i => [M[i], 100 * C.ev[i] / w]).concat([[dd, evDD]]);
  const fc = [[dd, evDD]].concat([...M.keys()].filter(i => M[i] > dd).map(i => [M[i], 100 * (T.ev + C.fc[i]) / w]));
  const path = p => p.map((q, i) => (i ? 'L' : 'M') + xs(q[0]).toFixed(1) + ',' + ys(q[1]).toFixed(1)).join('');
  let g = '';
  for (let v = 0; v <= 100; v += 25) g += `<line class="grid" x1="${L}" x2="${Wd - R}" y1="${ys(v)}" y2="${ys(v)}"/><text x="${L - 8}" y="${ys(v) + 4}" text-anchor="end">${v}%</text>`;
  const step = Math.max(1, Math.ceil((N - 1) / 10));
  for (let i = 0; i < N - 1; i += step) g += `<text x="${xs((M[i] + M[i + 1]) / 2)}" y="${H - 8}" text-anchor="middle">${mstr(M[i])}</text>`;
  const ddx = xs(dd);
  let hits = '';
  for (let i = 1; i < N; i++) {
    const t = M[i], rows = [['Planned', pct(100 * C.pl[i] / blw)]];
    if (t <= dd) rows.push(['Earned', pct(100 * C.ev[i] / w)], ['SPI', C.pl[i] > 1e-9 ? fmt(C.ev[i] / C.pl[i], 2) : '-']);
    else rows.push(['Forecast', pct(100 * (T.ev + C.fc[i]) / w)]);
    hits += `<rect x="${xs(M[i - 1])}" y="${Tp}" width="${Math.max(1, xs(t) - xs(M[i - 1]))}" height="${H - Tp - B}" fill="transparent" data-tip="${esc(tipRows('End of ' + mstr(M[i - 1]), rows))}"/>`;
  }
  return `<svg class="chart" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Cumulative progress: baseline, earned and forecast, percent of the weight in scope">${g}
    <line class="axis" x1="${L}" x2="${Wd - R}" y1="${ys(0)}" y2="${ys(0)}"/>
    ${T.bf != null ? `<line x1="${xs(T.bf)}" x2="${xs(T.bf)}" y1="${Tp}" y2="${ys(0)}" stroke="var(--pv)" stroke-width="1" stroke-dasharray="2 3"/><text x="${xs(T.bf) - 4}" y="${ys(0) - 22}" text-anchor="end" style="fill:var(--pv)">Baseline finish</text>` : ''}
    ${T.cf != null ? `<line x1="${xs(T.cf)}" x2="${xs(T.cf)}" y1="${Tp}" y2="${ys(0)}" stroke="var(--fc)" stroke-width="1" stroke-dasharray="2 3"/><text x="${xs(T.cf) - 4}" y="${ys(0) - 8}" text-anchor="end" style="fill:var(--fc)">Forecast finish</text>` : ''}
    <path d="${path(pl)}" fill="none" stroke="var(--pv)" stroke-width="1.8" stroke-dasharray="6 4"/>
    <path d="${path(fc)}" fill="none" stroke="var(--fc)" stroke-width="1.8" stroke-dasharray="1.5 3.5" stroke-linecap="round"/>
    <path d="${path(ev)}" fill="none" stroke="var(--accent)" stroke-width="2.4"/>
    <line x1="${ddx}" x2="${ddx}" y1="${Tp}" y2="${ys(0)}" stroke="var(--bad)" stroke-width="1" stroke-dasharray="3 3"/>
    <text x="${ddx + 6}" y="${Tp + 12}" style="fill:var(--bad)">Data date ${dstr(dd)}</text>
    <circle cx="${ddx}" cy="${ys(pvDD)}" r="4" fill="var(--pv)"/><circle cx="${ddx}" cy="${ys(evDD)}" r="4.5" fill="var(--accent)"/>
    ${hits}</svg>`;
}
const curveLegend = () => `<div class="legend"><span><i class="dash" style="border-color:var(--pv)"></i>Baseline${D.baseline ? ' (' + esc(D.baseline.id) + ')' : ''}</span><span><i style="border-color:var(--accent)"></i>Earned</span><span><i class="dot" style="border-color:var(--fc)"></i>Forecast</span></div>`;

function delays(ks, n) {
  const rows = ks.map(k => A[k]).filter(a => a[X.status] !== 2 && a[X.fvar] != null && a[X.fvar] > 0).sort((p, q) => q[X.fvar] - p[X.fvar] || p[X.cf] - q[X.cf]).slice(0, n);
  if (!rows.length) return '<p class="empty">No open activity finishes later than its baseline.</p>';
  return `<table><thead><tr><th>Activity</th><th class="r">Finish</th><th class="r">Variance</th><th class="r">Float</th></tr></thead><tbody>
    ${rows.map(a => `<tr class="click" data-act="${esc(a[X.id])}" tabindex="0"><td><span class="aid">${esc(a[X.id])}</span> - ${esc(a[X.name])}</td><td class="r">${dstr(a[X.cf])}</td><td class="r">${pill(a[X.fvar])}</td><td class="r">${a[X.tf] == null ? '-' : fmt(a[X.tf], a[X.tf] % 1 ? 1 : 0) + 'd'}</td></tr>`).join('')}</tbody></table>`;
}
function msDates(a) { const start = a[X.type] === 1; return {b: start ? a[X.bs] : a[X.bf], c: start ? a[X.cs] : a[X.cf], v: start ? a[X.svar] : a[X.fvar], done: start ? a[X.as] : a[X.af]}; }
function msList(ks, n) {
  let rows = ks.map(k => A[k]).filter(isMs).sort((p, q) => (msDates(p).c ?? 1e9) - (msDates(q).c ?? 1e9));
  const open = rows.filter(a => !msDates(a).done);
  rows = (open.length ? open : rows).slice(0, n);
  if (!rows.length) return '<p class="empty">No milestone in scope.</p>';
  return rows.map(a => { const m = msDates(a), c = m.done ? 'var(--good)' : m.v > 0 ? 'var(--bad)' : 'var(--accent)';
    return `<div class="ms" data-act="${esc(a[X.id])}" tabindex="0" role="button"><span class="dot" style="background:${c}"></span><span><span class="aid">${esc(a[X.id])}</span> - ${esc(a[X.name])}<br><span class="when">baseline ${dstr(m.b)} → ${dstr(m.c)}${m.done ? ' A' : ''}</span></span>${m.done ? '<span class="pill good">done</span>' : pill(m.v)}</div>`; }).join('');
}
function bindActs(root) {
  root.querySelectorAll('[data-act]').forEach(el => { el.onclick = () => openDrawer(el.dataset.act); el.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDrawer(el.dataset.act); } }; });
}

// ---------------------------------------------------------------- views
function vOverview() {
  const T = total();
  const open = IN.filter(k => A[k][X.status] !== 2);
  const lede = IN.length ? `At the data date, the ${anyFilter() ? 'activities in scope have' : 'project has'} earned <strong>${pct(T.earned)}</strong> of ${anyFilter() ? 'their' : 'its'} weight against <strong>${pct(T.planned)}</strong> planned by the baseline${T.spi != null ? ` (SPI <strong>${fmt(T.spi, 2)}</strong>)` : ''}.
    ${T.cf != null ? `The forecast finish is <strong>${dstr(T.cf)}</strong>${T.slip != null && T.bf != null ? `, ${T.slip > 0 ? `<strong>${fmt(T.slip, 0)} working days later</strong> than` : T.slip < 0 ? `${fmt(-T.slip, 0)} working days earlier than` : 'on'} the baseline finish of ${dstr(T.bf)}` : ''}.` : ''}
    ${open.length} activities remain open, <strong>${T.crit}</strong> of them without float${T.late ? ` and ${T.late} finishing more than 5 working days late` : ''}.` : 'No activity matches the filters.';
  const floatB = [['< 0', v => v < 0, 'var(--bad)'], ['0', v => v === 0, 'var(--bad)'], [`1 to ${D.meta.near_days}`, v => v > 0 && v <= D.meta.near_days, 'var(--warn)'],
    [`${D.meta.near_days} to 30`, v => v > D.meta.near_days && v <= 30, 'var(--accent)'], ['30 to 60', v => v > 30 && v <= 60, 'var(--accent)'], ['> 60', v => v > 60, 'var(--good)']]
    .map(([l, f, c]) => [l, open.filter(k => A[k][X.tf] != null && f(A[k][X.tf])).length, c]);
  const mx = Math.max(1, ...floatB.map(b => b[1]));
  const fw = colW('half'), sp = (fw - 20) / floatB.length, bwid = Math.min(64, sp * .72);
  const floatSvg = `<svg class="chart" viewBox="0 0 ${fw} 190" role="img" aria-label="Total float of open activities">${floatB.map(([l, n, c], i) => {
    const h = n / mx * 130, x = 10 + i * sp + (sp - bwid) / 2; return `<rect x="${x}" y="${150 - h}" width="${bwid}" height="${h}" fill="${c}" data-tip="${esc(tipRows('Total float ' + l + ' days', [['Open activities', n]]))}"/><text x="${x + bwid / 2}" y="${144 - h}" text-anchor="middle" style="fill:var(--text)">${n}</text><text x="${x + bwid / 2}" y="170" text-anchor="middle">${l}</text>`; }).join('')}
    <line class="axis" x1="0" x2="${fw}" y1="150" y2="150"/></svg>`;
  return `<p class="lede">${lede}</p>${kpis(T)}
    <div class="cols"><section class="sec"><div class="head"><h2>Cumulative progress</h2>${curveLegend()}</div>${sCurve(IN, T, 330, colW('big'))}</section>
      <section class="sec"><div class="head"><h2>Progress by WBS</h2><span class="aside">click to filter</span></div>${groupBars('wbs1', IN, 12)}</section></div>
    <div class="cols even"><section class="sec"><div class="head"><h2>Largest finish delays</h2><span class="aside">open activities, working days</span></div>${delays(IN, 8)}</section>
      <section class="sec"><div class="head"><h2>Next milestones</h2><span class="aside">baseline → forecast</span></div>${msList(IN, 7)}</section></div>
    <div class="cols even"><section class="sec"><div class="head"><h2>Total float</h2><span class="aside">open activities, working days</span></div>${floatSvg}</section>
      <section class="sec"><div class="head"><h2>${esc(DIM[S.group].name)}</h2><span class="aside">click to filter</span></div>${groupBars(S.group, IN, 8)}</section></div>`;
}

function vProgress() {
  const T = total(), C = curves(IN), M = D.months, dd = P.dd, blw = T.blw || 1, w = T.w || 1;
  const months = [];
  for (let i = 0; i < N - 1; i++) {
    const past = M[i] < dd;
    months.push({t: M[i], dpl: 100 * (C.pl[i + 1] - C.pl[i]) / blw, dev: past ? 100 * (C.ev[i + 1] - C.ev[i]) / w : null,
      cpl: 100 * C.pl[i + 1] / blw, cev: M[i + 1] <= dd ? 100 * C.ev[i + 1] / w : null, cfc: M[i + 1] > dd ? 100 * (T.ev + C.fc[i + 1]) / w : null,
      spi: M[i + 1] <= dd && C.pl[i + 1] > 1e-9 ? C.ev[i + 1] / C.pl[i + 1] : null});
  }
  const shown = months.filter(m => m.dev != null);
  const Wd = colW('half'), H = 230, L = 46, R = 14, Tp = 12, B = 30, bw = (Wd - L - R) / Math.max(1, shown.length);
  const mx = Math.max(1, ...shown.map(m => Math.max(m.dpl, m.dev)));
  const yb = v => Tp + (1 - v / mx) * (H - Tp - B);
  let g = '';
  for (let k = 0; k <= 4; k++) { const v = mx * k / 4; g += `<line class="grid" x1="${L}" x2="${Wd - R}" y1="${yb(v)}" y2="${yb(v)}"/><text x="${L - 8}" y="${yb(v) + 4}" text-anchor="end">${fmt(v, 1)}%</text>`; }
  const lab = Math.max(1, Math.ceil(shown.length / 12));
  const bars = shown.map((m, i) => { const x = L + i * bw;
    return `<g data-tip="${esc(tipRows(mstr(m.t), [['Planned in month', pct(m.dpl, 2)], ['Earned in month', pct(m.dev, 2)]]))}"><rect x="${x}" y="${Tp}" width="${bw}" height="${H - Tp - B}" fill="transparent"/>
      <rect x="${x + bw * .14}" y="${yb(m.dpl)}" width="${bw * .34}" height="${yb(0) - yb(m.dpl)}" fill="var(--pv)" opacity=".8"/>
      <rect x="${x + bw * .52}" y="${yb(m.dev)}" width="${bw * .34}" height="${yb(0) - yb(m.dev)}" fill="var(--accent)"/>
      ${i % lab === 0 ? `<text x="${x + bw / 2}" y="${H - 8}" text-anchor="middle">${mstr(m.t)}</text>` : ''}</g>`; }).join('');
  const spiM = shown.filter(m => m.spi != null), lo = Math.min(.6, ...spiM.map(m => m.spi)), hi = Math.max(1.2, ...spiM.map(m => m.spi));
  const ys = v => Tp + (1 - (v - lo) / (hi - lo)) * (H - Tp - B), xs = i => L + (i + .5) * bw;
  let g2 = ''; [lo, .9, 1, hi].forEach(v => { g2 += `<line class="grid" x1="${L}" x2="${Wd - R}" y1="${ys(v)}" y2="${ys(v)}" ${v === 1 ? 'style="stroke:var(--good);stroke-dasharray:4 3"' : ''}/><text x="${L - 8}" y="${ys(v) + 4}" text-anchor="end">${fmt(v, 2)}</text>`; });
  const pts = shown.map((m, i) => m.spi == null ? null : [xs(i), ys(m.spi), m, i]).filter(Boolean);
  const line = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join('');
  const dots = pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${spiTone(p[2].spi)}" data-tip="${esc(tipRows('End of ' + mstr(p[2].t), [['Cumulative SPI', fmt(p[2].spi, 2)], ['Planned', pct(p[2].cpl)], ['Earned', pct(p[2].cev)]]))}"/>`).join('');
  shown.forEach((m, i) => { if (i % lab === 0) g2 += `<text x="${xs(i)}" y="${H - 8}" text-anchor="middle">${mstr(m.t)}</text>`; });
  const table = `<div class="tablewrap" style="max-height:420px"><table><thead><tr><th>Month</th><th class="r">Planned in month</th><th class="r">Earned in month</th><th class="r">Planned cum.</th><th class="r">Earned cum.</th><th class="r">Forecast cum.</th><th class="r">SPI cum.</th></tr></thead><tbody>
    ${months.map(m => `<tr><td>${mstr(m.t)}</td><td class="r">${pct(m.dpl, 2)}</td><td class="r">${m.dev == null ? '' : pct(m.dev, 2)}</td><td class="r">${pct(m.cpl, 2)}</td><td class="r">${m.cev == null ? '' : pct(m.cev, 2)}</td><td class="r">${m.cfc == null ? '' : pct(m.cfc, 2)}</td><td class="r" style="color:${spiTone(m.spi)}">${m.spi == null ? '' : fmt(m.spi, 2)}</td></tr>`).join('')}</tbody></table></div>`;
  return `${kpis(T)}
    <section class="sec"><div class="head"><h2>Cumulative progress</h2>${curveLegend()}</div>${sCurve(IN, T, 380)}
      <p class="note">Planned: the baseline's budget spread over its planned dates; earned: each activity's earned quantity spread like its actual quantity, from its actual start to its actual finish or the data date; forecast: the rest spread over the remaining dates. Working time of each assignment's calendar, as p6_progress_curve.</p></section>
    <div class="cols even"><section class="sec"><div class="head"><h2>Monthly progress</h2><div class="legend"><span><i style="border-color:var(--pv);border-top-width:8px"></i>Planned</span><span><i style="border-color:var(--accent);border-top-width:8px"></i>Earned</span></div></div>
        <svg class="chart" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Planned and earned progress per month">${g}<line class="axis" x1="${L}" x2="${Wd - R}" y1="${yb(0)}" y2="${yb(0)}"/>${bars}</svg></section>
      <section class="sec"><div class="head"><h2>Cumulative SPI</h2><span class="aside">earned / planned at each month end</span></div>
        <svg class="chart" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Cumulative SPI per month">${g2}<path d="${line}" fill="none" stroke="var(--text)" stroke-width="1.6"/>${dots}</svg></section></div>
    <section class="sec"><div class="head"><h2>Monthly values</h2><span class="aside">% of the weight in scope</span></div>${table}</section>`;
}

function vWbs() {
  const nodes = W.map(() => ({n: 0, w: 0, blw: 0, ev: 0, pv: 0, bf: null, cf: null, crit: 0, worst: null, acts: []}));
  for (const k of IN) {
    const a = A[k]; nodes[a[X.wbs]].acts.push(k);
    for (let i = a[X.wbs]; i >= 0; i = W[i][3]) {
      const o = nodes[i]; o.n++; o.w += a[X.w]; o.blw += a[X.blw]; o.ev += a[X.ev]; o.pv += a[X.pv];
      if (a[X.bf] != null && (o.bf == null || a[X.bf] > o.bf)) o.bf = a[X.bf];
      if (a[X.cf] != null && (o.cf == null || a[X.cf] > o.cf)) o.cf = a[X.cf];
      if (a[X.crit] === 0) o.crit++;
      if (a[X.status] !== 2 && a[X.fvar] != null && (o.worst == null || a[X.fvar] > o.worst)) o.worst = a[X.fvar];
    }
  }
  const kids = W.map(() => []); W.forEach((w, i) => { if (w[3] >= 0) kids[w[3]].push(i); });
  const cells = o => { const pl = o.blw ? 100 * o.pv / o.blw : 0, er = o.w ? 100 * o.ev / o.w : 0, spi = o.pv ? o.ev / o.pv : null;
    return `<td class="r">${o.n}</td><td class="r">${pct(100 * o.w / (D.totals.budget || 1), 2)}</td><td class="r" style="color:var(--pv)">${pct(pl)}</td><td class="r" style="color:var(--accent)">${pct(er)}</td><td class="r" style="color:${spiTone(spi)}">${spi == null ? '-' : fmt(spi, 2)}</td><td class="r">${dstr(o.bf)}</td><td class="r">${dstr(o.cf)}</td><td class="r">${o.worst == null ? '-' : pill(o.worst)}</td><td class="r">${o.crit || ''}</td>`; };
  const rows = [];
  const walk = i => {
    const o = nodes[i]; if (!o.n) return;
    const d = W[i][2], open = S.open.has(i), has = kids[i].some(k => nodes[k].n) || o.acts.length;
    rows.push(`<tr class="lvl d${Math.min(d, 3)}"><td style="padding-left:${d * 18}px">${has ? `<button class="tog" type="button" data-node="${i}" aria-expanded="${open}" aria-label="${open ? 'Collapse' : 'Expand'} ${esc(W[i][1])}">${open ? '▾' : '▸'}</button>` : '<span class="tog"></span>'}${esc(W[i][1])}</td>${cells(o)}</tr>`);
    if (!open) return;
    kids[i].forEach(walk);
    o.acts.forEach(k => { const a = A[k];
      rows.push(`<tr class="act click" data-act="${esc(a[X.id])}" tabindex="0"><td style="padding-left:${(d + 1) * 18 + 18}px"><span class="aid">${esc(a[X.id])}</span> - ${esc(a[X.name])}</td>${cells({n: 1, w: a[X.w], blw: a[X.blw], ev: a[X.ev], pv: a[X.pv], bf: a[X.bf], cf: a[X.cf], crit: a[X.crit] === 0 ? 1 : 0, worst: a[X.status] !== 2 ? a[X.fvar] : null})}</tr>`); });
  };
  walk(0);
  return `<section class="sec"><div class="head"><h2>Work breakdown structure</h2>
      <div class="seg" role="group" aria-label="Expand to level">${[1, 2, 3].map(l => `<button type="button" data-lvl="${l}" aria-pressed="false">Level ${l}</button>`).join('')}<button type="button" data-lvl="0" aria-pressed="false">Collapse</button></div></div>
    <div class="tablewrap"><table><thead><tr><th>WBS / Activity</th><th class="r">Acts</th><th class="r">Weight</th><th class="r">Planned</th><th class="r">Earned</th><th class="r">SPI</th><th class="r">BL finish</th><th class="r">Finish</th><th class="r">Worst open</th><th class="r">Critical</th></tr></thead>
    <tbody>${rows.join('') || '<tr><td colspan="10" class="empty">No activity in scope.</td></tr>'}</tbody></table></div>
    <p class="note">Weight in % of the project. Worst open: the largest finish variance of the open activities below, working days.</p></section>`;
}

function vBreakdown() {
  const rows = groupRows(S.group, IN);
  return `<section class="sec"><div class="head"><h2>Breakdown</h2><div class="seg" role="group" aria-label="Group by">${DIMS.map(d => `<button type="button" data-group="${d.key}" aria-pressed="${d.key === S.group}">${esc(d.name)}</button>`).join('')}</div></div>
    ${groupBars(S.group, IN)}</section>
    <section class="sec"><div class="head"><h2>${esc(DIM[S.group].name)} in figures</h2><span class="aside">click a row to filter</span></div>
    <div class="tablewrap"><table><thead><tr><th>${esc(DIM[S.group].name)}</th><th class="r">Acts</th><th class="r">Weight</th><th class="r">Planned</th><th class="r">Earned</th><th class="r">SPI</th><th class="r">Done</th><th class="r">Active</th><th class="r">To do</th><th class="r">Finish</th><th class="r">Finish var</th><th class="r">Late</th><th class="r">Critical</th></tr></thead><tbody>
    ${rows.map(r => `<tr class="click" data-pick="${r.v}" tabindex="0"><td>${esc(r.name)}</td><td class="r">${r.n}</td><td class="r">${pct(100 * r.w / (D.totals.budget || 1), 2)}</td><td class="r" style="color:var(--pv)">${pct(r.planned)}</td><td class="r" style="color:var(--accent)">${pct(r.earned)}</td><td class="r" style="color:${spiTone(r.spi)}">${r.spi == null ? '-' : fmt(r.spi, 2)}</td><td class="r">${r.done}</td><td class="r">${r.active}</td><td class="r">${r.todo}</td><td class="r">${dstr(r.cf)}</td><td class="r">${pill(r.slip)}</td><td class="r">${r.late}</td><td class="r">${r.crit || ''}</td></tr>`).join('')}
    </tbody></table></div>
    <p class="note">Finish var: finish variance of the group's last activity, working days. Late: open activities finishing more than 5 working days after their baseline.</p></section>`;
}

const COLS = [['id', 'Activity'], ['wbs', 'WBS'], ['status', 'Status'], ['bf', 'BL finish'], ['cf', 'Finish'], ['fvar', 'Finish var'], ['svar', 'Start var'], ['tf', 'Float'], ['w', 'Weight'], ['pct', '% compl.']];
function vActivities() {
  const st = S.acts;
  let rows = IN.map(k => A[k]);
  if (st.mode === 'open') rows = rows.filter(a => a[X.status] !== 2);
  if (st.mode === 'late') rows = rows.filter(a => a[X.status] !== 2 && a[X.fvar] > 5);
  if (st.mode === 'crit') rows = rows.filter(a => a[X.crit] === 0);
  if (st.mode === 'ms') rows = rows.filter(isMs);
  const key = st.sort === 'wbs' ? a => W[a[X.wbs]][1] : st.sort === 'id' ? a => a[X.id] : a => a[X[st.sort]];
  rows.sort((p, q) => { const x = key(p), y = key(q); if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * st.dir; });
  const shown = rows.slice(0, st.limit);
  return `<section class="sec"><div class="head"><h2>Activities</h2><span class="aside">${rows.length.toLocaleString('en-US')} rows, ${shown.length} shown</span></div>
    <div class="toolbar"><div class="seg" role="group" aria-label="Show">${[['all', 'All'], ['open', 'Open'], ['late', 'Late > 5 wd'], ['crit', 'Critical'], ['ms', 'Milestones']].map(([m, l]) => `<button type="button" data-mode="${m}" aria-pressed="${st.mode === m}">${l}</button>`).join('')}</div></div>
    <div class="tablewrap"><table><thead><tr>${COLS.map(([c, l]) => `<th class="${['id', 'wbs', 'status'].includes(c) ? '' : 'r'}" aria-sort="${st.sort === c ? (st.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button type="button" data-sort="${c}">${l}${st.sort === c ? (st.dir > 0 ? ' ▴' : ' ▾') : ''}</button></th>`).join('')}</tr></thead><tbody>
    ${shown.map(a => `<tr class="click" data-act="${esc(a[X.id])}" tabindex="0"><td><span class="aid">${esc(a[X.id])}</span> - ${esc(a[X.name])}</td><td>${esc(W[a[X.wbs]][1])}</td><td><span class="st s${a[X.status]}">${STATUS[a[X.status]]}</span></td>
      <td class="r">${dstr(a[X.bf])}</td><td class="r">${dstr(a[X.cf])}${a[X.af] ? ' A' : ''}</td><td class="r">${pill(a[X.fvar])}</td><td class="r">${pill(a[X.svar])}</td>
      <td class="r" style="color:${a[X.tf] == null ? '' : a[X.tf] <= 0 ? 'var(--bad)' : a[X.tf] <= D.meta.near_days ? 'var(--warn)' : ''}">${a[X.tf] == null ? '-' : fmt(a[X.tf], a[X.tf] % 1 ? 1 : 0) + 'd'}</td>
      <td class="r">${pct(100 * a[X.w] / (D.totals.budget || 1), 2)}</td><td class="r">${pct(a[X.pct], 0)}</td></tr>`).join('') || '<tr><td colspan="10" class="empty">No activity.</td></tr>'}
    </tbody></table></div>${rows.length > shown.length ? `<button class="more" type="button" id="more">Show 200 more</button>` : ''}
    <p class="note">Variances: working days of each activity's calendar, current minus baseline (positive = later). A: actual date. Float: total float, working days.</p></section>`;
}

function vMilestones() {
  const ms = IN.map(k => A[k]).filter(isMs).sort((p, q) => (msDates(p).b ?? msDates(p).c ?? 0) - (msDates(q).b ?? msDates(q).c ?? 0));
  if (!ms.length) return '<p class="empty">No milestone in scope. Milestones are often left out of activity codes: clear the code filters to see them.</p>';
  const Wd = colW('full'), L = Math.min(330, Math.round(Wd * .42)), R = 20, rowH = 30, H = 40 + ms.length * rowH;
  const ts = ms.flatMap(a => { const m = msDates(a); return [m.b, m.c]; }).filter(v => v != null).concat([P.dd]);
  const t0 = Math.min(...ts) - 20, t1 = Math.max(...ts) + 20, xs = t => L + (t - t0) / (t1 - t0) * (Wd - L - R);
  let g = '';
  const M = D.months.filter(t => t >= t0 && t <= t1), step = Math.max(1, Math.ceil(M.length / 10));
  M.forEach((t, i) => { if (i % step === 0) g += `<line class="grid" x1="${xs(t)}" x2="${xs(t)}" y1="26" y2="${H}"/><text x="${xs(t)}" y="18" text-anchor="middle">${mstr(t)}</text>`; });
  g += `<line x1="${xs(P.dd)}" x2="${xs(P.dd)}" y1="22" y2="${H}" stroke="var(--bad)" stroke-dasharray="3 3"/>`;
  const fit = Math.max(12, Math.floor((L - 24) / 6.8));  // characters of a 12px label that fit left of the chart
  ms.forEach((a, i) => {
    const m = msDates(a), y = 42 + i * rowH, col = m.done ? 'var(--good)' : m.v > 0 ? 'var(--bad)' : 'var(--accent)';
    const dia = (x, fill, stroke) => `<path d="M${x},${y - 6}L${x + 6},${y}L${x},${y + 6}L${x - 6},${y}Z" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>`;
    const name = label(a);
    g += `<g data-act="${esc(a[X.id])}" style="cursor:pointer" data-tip="${esc(tipRows(name, [['Baseline', dstr(m.b)], [m.done ? 'Actual' : 'Forecast', dstr(m.c)], ['Variance', m.v == null ? '-' : sgn(m.v) + ' wd'], ['Total float', a[X.tf] == null ? '-' : a[X.tf] + ' wd']]))}">
      <rect x="0" y="${y - rowH / 2}" width="${Wd}" height="${rowH}" fill="transparent"/>
      <text x="${L - 14}" y="${y + 4}" text-anchor="end" style="fill:var(--text)">${esc(name.length > fit ? name.slice(0, fit - 1) + '…' : name)}</text>
      ${m.b != null && m.c != null ? `<line x1="${xs(m.b)}" x2="${xs(m.c)}" y1="${y}" y2="${y}" stroke="${col}" stroke-width="2" opacity=".55"/>` : ''}
      ${m.b != null ? dia(xs(m.b), 'var(--paper)', 'var(--pv)') : ''}${m.c != null ? dia(xs(m.c), col, col) : ''}</g>`;
  });
  return `<section class="sec"><div class="head"><h2>Milestones</h2><div class="legend"><span><i class="dash" style="border-color:var(--pv)"></i>Baseline (open diamond)</span><span><i style="border-color:var(--good)"></i>Achieved</span><span><i style="border-color:var(--bad)"></i>Forecast late</span><span><i style="border-color:var(--accent)"></i>Forecast on time</span></div></div>
    <svg class="chart" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Milestones, baseline against actual or forecast">${g}</svg></section>
    <section class="sec"><div class="head"><h2>Milestone dates</h2><span class="aside">working days</span></div>
    <div class="tablewrap"><table><thead><tr><th>Milestone</th><th>Status</th><th class="r">Baseline</th><th class="r">Actual / forecast</th><th class="r">Variance</th><th class="r">Float</th></tr></thead><tbody>
    ${ms.map(a => { const m = msDates(a); return `<tr class="click" data-act="${esc(a[X.id])}" tabindex="0"><td><span class="aid">${esc(a[X.id])}</span> - ${esc(a[X.name])}</td><td><span class="st s${a[X.status]}">${STATUS[a[X.status]]}</span></td><td class="r">${dstr(m.b)}</td><td class="r">${dstr(m.c)}${m.done ? ' A' : ''}</td><td class="r">${pill(m.v)}</td><td class="r">${a[X.tf] == null ? '-' : a[X.tf] + 'd'}</td></tr>`; }).join('')}
    </tbody></table></div></section>`;
}

// ---------------------------------------------------------------- drawer
let LAST_FOCUS = null;
function openDrawer(id) {
  const k = A.findIndex(a => a[X.id] === id); if (k < 0) return;
  const a = A[k], dl = rows => `<dl>${rows.map(([t, v]) => `<dt>${t}</dt><dd>${v}</dd>`).join('')}</dl>`;
  const path = []; for (let i = a[X.wbs]; i > 0; i = W[i][3]) path.unshift(W[i][1]);
  LAST_FOCUS = document.activeElement;
  $('dr-body').innerHTML = `<div class="kicker">${TYPE[a[X.type]] || 'Activity'}</div><h2 id="dr-title">${esc(label(a))}</h2>
    <h3>Where</h3>${dl([['WBS', esc(path.join(' > ') || W[0][1])], ...D.codes.map((c, j) => [esc(c.name), esc(c.values[a[X.codes][j]])])])}
    <h3>Progress</h3>${dl([['Status', STATUS[a[X.status]]], ['Performance % complete', pct(a[X.pct], 1)], ['Weight', `${qty(a[X.w])} (${pct(100 * a[X.w] / (D.totals.budget || 1), 3)} of project)`], ['Earned', qty(a[X.ev])], ['Planned at the data date', qty(a[X.pv])]])}
    <h3>Dates</h3>${dl([['Baseline start', dstr(a[X.bs])], ['Baseline finish', dstr(a[X.bf])], ['Start', dstr(a[X.cs]) + (a[X.as] ? ' A' : '')], ['Finish', dstr(a[X.cf]) + (a[X.af] ? ' A' : '')], ['Start variance', pill(a[X.svar])], ['Finish variance', pill(a[X.fvar])]])}
    <h3>Schedule</h3>${dl([['Original duration', a[X.od] == null ? '-' : fmt(a[X.od], 1) + ' d'], ['Remaining duration', a[X.rd] == null ? '-' : fmt(a[X.rd], 1) + ' d'], ['Total float', a[X.tf] == null ? '-' : fmt(a[X.tf], 1) + ' d'], ['Criticality', CRIT[a[X.crit]]], ['Longest path', a[X.drv] ? 'Yes' : 'No'], ['Float path', a[X.fp] ?? '-']])}`;
  const dr = $('drawer'); dr.classList.add('open'); dr.setAttribute('aria-hidden', 'false'); $('dr-close').focus();
}
function closeDrawer() { const dr = $('drawer'); if (!dr.classList.contains('open')) return; dr.classList.remove('open'); dr.setAttribute('aria-hidden', 'true'); if (LAST_FOCUS) LAST_FOCUS.focus(); }
$('dr-close').onclick = closeDrawer;

// ---------------------------------------------------------------- render
const VIEWS = {overview: vOverview, progress: vProgress, wbs: vWbs, breakdown: vBreakdown, activities: vActivities, milestones: vMilestones};
function update(keepPop) {
  refilter(); if (!keepPop) closePop(); renderFilters(); renderView();
  if (keepPop && POP) { const b = document.querySelector(`.fbtn[data-dim="${POP.dataset.dim}"]`); if (b) b.setAttribute('aria-expanded', 'true'); }
}
let RESIZE = 0, LASTW = 0;
addEventListener('resize', () => { clearTimeout(RESIZE); RESIZE = setTimeout(() => { const w = $('view').clientWidth; if (w !== LASTW) { LASTW = w; renderView(); } }, 150); });
function renderView() {
  const v = $('view'); untip();
  v.innerHTML = VIEWS[S.view]();
  bindTips(v); bindActs(v); bindGroups(v);
  v.querySelectorAll('[data-node]').forEach(b => b.onclick = () => { const i = +b.dataset.node; if (S.open.has(i)) S.open.delete(i); else S.open.add(i); renderView(); v.querySelector(`[data-node="${i}"]`)?.focus(); });
  v.querySelectorAll('[data-lvl]').forEach(b => b.onclick = () => { const l = +b.dataset.lvl; S.open = new Set(W.map((w, i) => i).filter(i => W[i][2] < l)); S.open.add(0); renderView(); });
  v.querySelectorAll('[data-group]').forEach(b => b.onclick = () => { S.group = b.dataset.group; renderView(); });
  v.querySelectorAll('[data-pick]').forEach(r => { const pick = () => { const s = S.f[S.group], x = +r.dataset.pick; if (s.has(x)) s.delete(x); else s.add(x); update(); }; r.onclick = pick; r.onkeydown = e => { if (e.key === 'Enter') pick(); }; });
  v.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { S.acts.mode = b.dataset.mode; S.acts.limit = 100; renderView(); });
  v.querySelectorAll('[data-sort]').forEach(b => b.onclick = () => { const c = b.dataset.sort; if (S.acts.sort === c) S.acts.dir = -S.acts.dir; else { S.acts.sort = c; S.acts.dir = ['id', 'wbs', 'status'].includes(c) ? 1 : -1; } renderView(); });
  if ($('more')) $('more').onclick = () => { S.acts.limit += 200; renderView(); };
}
document.querySelectorAll('.tab').forEach(t => t.onclick = () => {
  document.querySelectorAll('.tab').forEach(x => x.setAttribute('aria-selected', String(x === t)));
  S.view = t.dataset.view; renderView();
});
document.querySelector('.tabs').addEventListener('keydown', e => {
  if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
  const tabs = [...document.querySelectorAll('.tab')], i = tabs.indexOf(document.activeElement); if (i < 0) return;
  const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); n.click();
});

function themeLabel() { const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches; $('theme').textContent = dark ? 'Light' : 'Dark'; $('theme').setAttribute('aria-label', 'Switch to ' + (dark ? 'light' : 'dark') + ' theme'); return dark; }
$('theme').onclick = () => { const dark = themeLabel(); document.documentElement.dataset.theme = dark ? 'light' : 'dark'; try { localStorage.setItem('p6dash-theme', document.documentElement.dataset.theme); } catch (e) { /* storage blocked */ } themeLabel(); renderView(); };
$('print').onclick = () => print();

// header and footer
$('m-name').textContent = P.name;
$('m-ids').textContent = `${P.id}${D.baseline ? ' against baseline ' + D.baseline.id : ' (no baseline)'} · weights: ${D.meta.weight.label.toLowerCase()}`;
$('m-dd').textContent = dstr(P.dd);
const flag = $('m-flag');
if (P.slip_wd == null) flag.hidden = true;
else { flag.textContent = P.slip_wd > 0 ? `Finish +${fmt(P.slip_wd, 0)} working days` : P.slip_wd < 0 ? `Finish ${fmt(P.slip_wd, 0)} working days` : 'Finish on baseline'; flag.className = 'flag ' + (P.slip_wd > 5 ? 'bad' : P.slip_wd > 0 ? 'warn' : 'good'); }
$('foot').innerHTML = `<div>Weights: ${esc(D.meta.weight.label)}, ${qty(D.totals.budget)} in all. Earned = weight x performance % complete under each WBS earned value technique; planned = the baseline's weight at the data date, as p6_project_summary. Variances and float in working days.</div>`
  + D.meta.notes.map(n => `<div>${esc(n)}</div>`).join('')
  + `<div>Source: ${esc(D.meta.source)} · built ${esc(D.meta.built)} with ${esc(D.meta.generator)} on MCP for Primavera P6 ${esc(D.meta.p6mcp)}.</div>`;
document.title = `${P.id} · performance dashboard`;
themeLabel(); update();
