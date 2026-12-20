"""FTP & power: a card on the Fitness page for power tests typed in by hand.

Many tests (a 20-minute all-out effort on a club bike, a ramp test on a
trainer app) never reach Garmin or Strava, so the athlete enters them here:
date, test type, power, weight. The card works out FTP (95% of a 20-minute
test, 75% of a ramp test's best minute, or an FTP entered directly), W/kg,
the six Coggan power zones, and keeps the history. Tests live in the
artifact database ("power/tests"), with localStorage as the instant copy.
"""

from __future__ import annotations

import json

POWER_HTML = """
  <h2 id="ftp" data-i18n="h2_ftp">FTP &amp; power</h2>
  <div class="card ftp-card" id="ftp-card"></div>
"""

POWER_CSS = """
  /* ---- FTP & power ---- */
  .ftp-top { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .ftp-stat { flex: 1 1 120px; background: var(--inset-fill); border-radius: var(--r-tile); padding: 12px 14px; }
  .ftp-stat b { display: block; font-family: var(--font-num); font-size: 28px; font-weight: 700; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
  .ftp-stat span { font-size: 12px; color: var(--text-secondary); }
  .ftp-stat .up { color: #1f9d45; font-weight: 700; }
  .ftp-stat .down { color: #ff453a; font-weight: 700; }
  .ftp-src { font-size: 12.5px; color: var(--text-secondary); margin: 0 0 12px; line-height: 1.45; }
  .ftp-zones { width: 100%; border-collapse: collapse; font-size: 13.5px; margin-bottom: 14px; }
  .ftp-zones td { padding: 7px 6px; border-bottom: 1px solid var(--grid); }
  .ftp-zones td:first-child { width: 10px; padding-right: 0; }
  .ftp-zones td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; font-weight: 650; }
  .ftp-zones i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; vertical-align: -1px; }
  .ftp-zones small { color: var(--text-secondary); }
  .ftp-h { font-size: 13px; font-weight: 700; color: var(--text-secondary); margin: 6px 0 6px; }
  .ftp-hist { display: flex; flex-direction: column; }
  .ftp-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--grid); font-size: 13.5px; }
  .ftp-row .grow { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .ftp-row small { display: block; color: var(--text-secondary); font-size: 12px; }
  .ftp-row b { font-variant-numeric: tabular-nums; white-space: nowrap; }
  .ftp-x { flex: none; width: 26px; height: 26px; border-radius: 50%; border: 0; background: var(--fill); color: var(--text-secondary); font-size: 15px; cursor: pointer; padding: 0; }
  .ftp-spark { width: 100%; height: 70px; display: block; margin: 4px 0 8px; }
  .ftp-spark text { font-size: 10.5px; fill: var(--text-secondary); }
  .ftp-add { font: inherit; font-size: 13.5px; font-weight: 650; border: 0; background: none; color: var(--accent); cursor: pointer; padding: 10px 0 0; }
  .ftp-form { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px 10px; margin-top: 10px; }
  .ftp-form[hidden] { display: none; }
  .ftp-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 600; color: var(--text-secondary); }
  .ftp-form input, .ftp-form select { font: inherit; font-size: 14px; color: var(--text-primary); background: var(--fill); border: 1px solid transparent; border-radius: var(--r-inner); padding: 8px 11px; min-width: 0; }
  .ftp-form input:focus, .ftp-form select:focus { outline: none; border-color: var(--accent); }
  .ftp-form .wide { grid-column: 1 / -1; }
  .ftp-form .row { grid-column: 1 / -1; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  .ftp-form .row button { font: inherit; font-size: 14px; font-weight: 650; border: 0; border-radius: 999px; padding: 9px 16px; cursor: pointer; }
  .ftp-form .row button.save { background: var(--accent); color: var(--on-accent); }
  .ftp-form .row button.cancel { background: var(--fill); color: var(--text-primary); }
  .ftp-preview { font-size: 12.5px; color: var(--text-secondary); }
  .ftp-form label.ftp-also { flex-direction: row; align-items: center; gap: 6px; font-size: 13px; color: var(--text-primary); }
  /* ---- activities added by hand ---- */
  .home-act[hidden] { display: none; }
  .man-tools { margin: 0 0 12px; }
  .man-tools > button { font: inherit; font-size: 14px; font-weight: 650; border: 0; border-radius: 999px; padding: 9px 16px;
    background: var(--fill); color: var(--accent); cursor: pointer; }
  .man-sub { font-size: 12px; color: var(--text-secondary); margin: 6px 2px 0; }
  .manual-act .ride-type { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent); }
  .manual-act .man-del { font: inherit; font-size: 13px; font-weight: 650; border: 0; background: none; color: #ff453a; cursor: pointer; padding: 8px 0 0; }
  .manual-act .man-note { font-size: 13px; line-height: 1.5; margin: 6px 0; }
  .ftp-empty { font-size: 14px; color: var(--text-secondary); line-height: 1.5; margin: 0 0 6px; }
"""

POWER_JS = r"""
(function () {
  // ===== FTP & power (tests entered by hand) =====
  const root = document.getElementById('ftp-card');
  if (!root) return;
  const WEIGHT = __WEIGHT__;
  const LS = 'endural-power-tests';
  let tests = [], db = null, formOpen = false;
  try { tests = JSON.parse(localStorage.getItem(LS) || '[]') || []; } catch (e) { tests = []; }
  const KINDS = {
    '20min': ['ftp_kind_20', '20-min test', 0.95],
    'ramp': ['ftp_kind_ramp', 'Ramp test (best 1 min)', 0.75],
    'ftp': ['ftp_kind_ftp', 'FTP (already worked out)', 1],
  };
  const ZONES = [
    ['Z1', 'ftp_z1', 'Recovery', 0, 0.55, '#8e8e93'],
    ['Z2', 'ftp_z2', 'Endurance', 0.56, 0.75, '#0a84ff'],
    ['Z3', 'ftp_z3', 'Tempo', 0.76, 0.90, '#30d158'],
    ['Z4', 'ftp_z4', 'Threshold', 0.91, 1.05, '#ffcc00'],
    ['Z5', 'ftp_z5', 'VO2max', 1.06, 1.20, '#ff9f0a'],
    ['Z6', 'ftp_z6', 'Anaerobic', 1.21, null, '#ff453a'],
  ];
  function tr(key, fallback, vars) {
    let lang = 'en';
    try { lang = localStorage.getItem('dawnpatrol-lang') || 'en'; } catch (e) {}
    const entry = (window.__I18N || {})[key];
    let s = (entry && entry[lang]) || fallback;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.replace('{' + k + '}', vars[k]); });
    return s;
  }
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function pad(n) { return String(n).padStart(2, '0'); }
  function todayIso() { const d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function fmtDate(iso) {
    let lang = 'en';
    try { lang = localStorage.getItem('dawnpatrol-lang') || 'en'; } catch (e) {}
    const loc = { 'zh-Hant': 'zh-TW', ja: 'ja-JP', es: 'es-ES' }[lang] || undefined;
    try { return new Date(iso + 'T12:00:00').toLocaleDateString(loc, { day: 'numeric', month: 'short', year: 'numeric' }); }
    catch (e) { return iso; }
  }
  // Contiguous watt ranges: each zone starts 1 W above the previous one's top.
  function zoneRanges(ftp) {
    let prevHi = -1;
    return ZONES.map(function (z) {
      const hi = z[4] ? Math.round(ftp * z[4]) : null;
      const lo = prevHi + 1;
      prevHi = hi;
      return { z: z, lo: lo, hi: hi };
    });
  }
  function zoneText(r) { return r.lo === 0 ? '< ' + (r.hi + 1) + ' W' : r.hi ? r.lo + '–' + r.hi + ' W' : r.lo + '+ W'; }
  function ftpOf(t) { return Math.round((Number(t.power) || 0) * ((KINDS[t.kind] || KINDS['20min'])[2])); }
  function wkg(t) { const w = Number(t.weight) || WEIGHT; return w ? Math.round(ftpOf(t) / w * 100) / 100 : null; }
  function sorted() {
    return tests.filter(function (t) { return t && t.date && Number(t.power) > 0; })
      .slice().sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
  }
  function save() {
    try { localStorage.setItem(LS, JSON.stringify(tests)); } catch (e) {}
    if (db) db.doc('power/tests').set({ tests: tests }).catch(function () { if (window.__enduralSaveFailed) window.__enduralSaveFailed(); });
    publish();
  }
  // A one-line summary other parts of the page (the Ask box) can use.
  function publish() {
    const s = sorted();
    const cur = s[s.length - 1];
    window.__enduralPower = cur ? {
      ftp: ftpOf(cur), wkg: wkg(cur), date: cur.date,
      summary: 'Current FTP ' + ftpOf(cur) + ' W (' + wkg(cur) + ' W/kg), from a ' + (KINDS[cur.kind] || KINDS['20min'])[1] +
        ' of ' + cur.power + ' W on ' + cur.date + '. Zones: ' + zoneRanges(ftpOf(cur)).map(function (r) {
          return r.z[0] + ' ' + r.z[2] + ' ' + zoneText(r);
        }).join(', ') + '.',
    } : null;
  }
  function spark(s) {
    const NS = 'http://www.w3.org/2000/svg';
    const W = 320, H = 70, P = 14;
    const vals = s.map(ftpOf);
    const lo = Math.min.apply(null, vals) - 10, hi = Math.max.apply(null, vals) + 10;
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    svg.setAttribute('class', 'ftp-spark');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', tr('ftp_trend', 'FTP over time'));
    const pts = vals.map(function (v, i) {
      const x = P + (vals.length === 1 ? 0 : i * (W - 2 * P) / (vals.length - 1));
      const y = H - P - (v - lo) / (hi - lo || 1) * (H - 2 * P);
      return [x, y, v];
    });
    const line = document.createElementNS(NS, 'polyline');
    line.setAttribute('points', pts.map(function (p) { return p[0] + ',' + p[1]; }).join(' '));
    line.setAttribute('fill', 'none');
    line.setAttribute('style', 'stroke:var(--accent);stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round');
    svg.appendChild(line);
    pts.forEach(function (p) {
      const c = document.createElementNS(NS, 'circle');
      c.setAttribute('cx', p[0]); c.setAttribute('cy', p[1]); c.setAttribute('r', 3.5);
      c.setAttribute('style', 'fill:var(--accent)');
      svg.appendChild(c);
      const t = document.createElementNS(NS, 'text');
      t.setAttribute('x', p[0]); t.setAttribute('y', p[1] - 7); t.setAttribute('text-anchor', 'middle');
      t.textContent = p[2];
      svg.appendChild(t);
    });
    return svg;
  }
  function form() {
    const f = el('form', 'ftp-form');
    f.hidden = !formOpen;
    function field(label, input, wide) { const l = el('label', wide ? 'wide' : '', label); l.appendChild(input); f.appendChild(l); return input; }
    const d = el('input', ''); d.type = 'date'; d.value = todayIso(); d.max = todayIso(); d.required = true;
    field(tr('ftp_f_date', 'Date'), d);
    const k = el('select', '');
    Object.keys(KINDS).forEach(function (key) { const o = el('option', '', tr(KINDS[key][0], KINDS[key][1])); o.value = key; k.appendChild(o); });
    field(tr('ftp_f_type', 'Test'), k);
    const p = el('input', ''); p.type = 'number'; p.min = '50'; p.max = '800'; p.step = '1'; p.inputMode = 'numeric'; p.required = true;
    p.placeholder = 'e.g. 255';
    field(tr('ftp_f_power', 'Average power (W)'), p);
    const w = el('input', ''); w.type = 'number'; w.min = '25'; w.max = '150'; w.step = '0.1'; w.inputMode = 'decimal'; w.value = WEIGHT || '';
    field(tr('ftp_f_weight', 'Weight (kg)'), w);
    const n = el('input', ''); n.type = 'text'; n.maxLength = 120; n.placeholder = tr('ftp_f_note_ph', 'e.g. club session, indoor trainer');
    field(tr('ftp_f_note', 'Note (optional)'), n, true);
    const alsoL = el('label', 'wide ftp-also');
    const also = el('input', ''); also.type = 'checkbox'; also.checked = true;
    alsoL.appendChild(also); alsoL.appendChild(document.createTextNode(' ' + tr('ftp_also_act', 'Also add it to Activities')));
    f.appendChild(alsoL);
    const row = el('div', 'row');
    const prev = el('span', 'ftp-preview');
    function preview() {
      const v = Number(p.value);
      prev.textContent = v > 0 ? tr('ftp_preview', 'FTP ≈ {ftp} W', { ftp: Math.round(v * KINDS[k.value][2]) }) +
        (Number(w.value) > 0 ? ' · ' + (Math.round(v * KINDS[k.value][2] / Number(w.value) * 100) / 100) + ' W/kg' : '') : '';
    }
    p.addEventListener('input', preview); k.addEventListener('change', preview); w.addEventListener('input', preview);
    const sv = el('button', 'save', tr('ftp_f_save', 'Save test')); sv.type = 'submit';
    const cn = el('button', 'cancel', tr('ftp_f_cancel', 'Cancel')); cn.type = 'button';
    cn.addEventListener('click', function () { formOpen = false; render(); });
    row.appendChild(sv); row.appendChild(cn); row.appendChild(prev);
    f.appendChild(row);
    f.addEventListener('submit', function (ev) {
      ev.preventDefault();
      const power = Math.round(Number(p.value));
      if (!d.value || !(power > 0)) return;
      tests.push({ id: 't' + Date.now().toString(36), date: d.value, kind: k.value, power: power,
        weight: Number(w.value) > 0 ? Number(w.value) : WEIGHT, note: n.value.trim().slice(0, 120) });
      if (also.checked && typeof window.__enduralAddManualActivity === 'function') {
        const nm = { '20min': '20-min FTP test', 'ramp': 'Ramp test', 'ftp': 'FTP test' }[k.value];
        window.__enduralAddManualActivity({ date: d.value, time: '', sport: 'bike', name: nm,
          minutes: k.value === '20min' ? 20 : null, km: null, power: power, hr: null, note: n.value.trim().slice(0, 120) });
      }
      formOpen = false;
      save();
      render();
    });
    return f;
  }
  function render() {
    root.innerHTML = '';
    const s = sorted();
    const cur = s[s.length - 1], prevT = s[s.length - 2];
    if (!cur) {
      root.appendChild(el('p', 'ftp-empty', tr('ftp_empty', 'No power test yet. Did a 20-minute all-out effort or a ramp test? Add it here to get your FTP, W/kg and training zones.')));
    } else {
      const ftp = ftpOf(cur);
      const top = el('div', 'ftp-top');
      const a = el('div', 'ftp-stat'); a.appendChild(el('b', '', ftp + ' W')); a.appendChild(el('span', '', 'FTP'));
      if (prevT) {
        const dlt = ftp - ftpOf(prevT);
        if (dlt) { a.appendChild(document.createTextNode(' ')); a.appendChild(el('span', dlt > 0 ? 'up' : 'down', (dlt > 0 ? '+' : '') + dlt + ' W')); }
      }
      const b = el('div', 'ftp-stat'); b.appendChild(el('b', '', String(wkg(cur)))); b.appendChild(el('span', '', 'W/kg'));
      top.appendChild(a); top.appendChild(b);
      root.appendChild(top);
      root.appendChild(el('p', 'ftp-src', tr('ftp_src', 'From your {kind} of {power} W on {date}.', {
        kind: tr((KINDS[cur.kind] || KINDS['20min'])[0], (KINDS[cur.kind] || KINDS['20min'])[1]).toLowerCase(),
        power: cur.power, date: fmtDate(cur.date) }) + (cur.kind === '20min' ? ' ' + tr('ftp_src_20', 'FTP = 95% of 20-minute power.') : '')));
      root.appendChild(el('div', 'ftp-h', tr('ftp_zones', 'Your power zones')));
      const tbl = el('table', 'ftp-zones');
      zoneRanges(ftp).forEach(function (r) {
        const z = r.z;
        const trw = el('tr', '');
        const c0 = el('td', ''); const sw = el('i', ''); sw.style.background = z[5]; c0.appendChild(sw); trw.appendChild(c0);
        const c1 = el('td', ''); c1.appendChild(document.createTextNode(z[0] + ' ' + tr(z[1], z[2]) + ' '));
        c1.appendChild(el('small', '', Math.round(z[3] * 100) + (z[4] ? '–' + Math.round(z[4] * 100) + '%' : '%+')));
        trw.appendChild(c1);
        trw.appendChild(el('td', 'num', zoneText(r)));
        tbl.appendChild(trw);
      });
      root.appendChild(tbl);
      root.appendChild(el('div', 'ftp-h', tr('ftp_history', 'Tests')));
      if (s.length >= 2) root.appendChild(spark(s));
      const hist = el('div', 'ftp-hist');
      s.slice().reverse().forEach(function (t) {
        const r = el('div', 'ftp-row');
        const g = el('div', 'grow');
        g.appendChild(document.createTextNode(fmtDate(t.date) + ' · ' + tr((KINDS[t.kind] || KINDS['20min'])[0], (KINDS[t.kind] || KINDS['20min'])[1]) + ' ' + t.power + ' W'));
        if (t.note) g.appendChild(el('small', '', t.note));
        r.appendChild(g);
        r.appendChild(el('b', '', ftpOf(t) + ' W · ' + wkg(t) + ' W/kg'));
        const x = el('button', 'ftp-x', '×'); x.type = 'button';
        x.setAttribute('aria-label', tr('ftp_delete', 'Delete this test'));
        x.addEventListener('click', function () {
          if (!window.confirm(tr('ftp_delete_confirm', 'Delete this test?'))) return;
          tests = tests.filter(function (y) { return y !== t; });
          save(); render();
        });
        r.appendChild(x);
        hist.appendChild(r);
      });
      root.appendChild(hist);
    }
    const add = el('button', 'ftp-add', formOpen ? '' : tr('ftp_add', '+ Add a test')); add.type = 'button';
    add.hidden = formOpen;
    add.addEventListener('click', function () { formOpen = true; render(); });
    root.appendChild(add);
    root.appendChild(form());
  }
  window.addEventListener('endural:lang', render);
  publish();
  render();
  (async function () {
    try { db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null; } catch (e) { db = null; }
    if (!db) return;
    try {
      const snap = await db.doc('power/tests').get();
      if (snap.exists) {
        const d = snap.data();
        tests = (d && Array.isArray(d.tests)) ? d.tests.slice() : [];
        try { localStorage.setItem(LS, JSON.stringify(tests)); } catch (e) {}
      } else if (tests.length) {
        db.doc('power/tests').set({ tests: tests }).catch(function () {});
      }
    } catch (e) { /* keep the local copy */ }
    publish();
    render();
  })();
})();
"""


MANUAL_JS = r"""
(function () {
  // ===== Activities added by hand =====
  // Sessions the watch didn't record (e.g. a test on a club bike). Saved in
  // the artifact database ("manual/activities") with a local copy, and shown
  // in the Activities list and Home's Recent activity, in date order.
  const list = document.getElementById('activity-list');
  const tools = document.getElementById('manual-act-tools');
  if (!list || !tools) return;
  const LS = 'endural-manual-activities';
  const SPORTS = [['bike', 'man_sport_bike', 'Bike'], ['run', 'man_sport_run', 'Run'], ['swim', 'man_sport_swim', 'Swim'], ['other', 'man_sport_other', 'Other']];
  let items = [], db = null, open = false;
  try { items = JSON.parse(localStorage.getItem(LS) || '[]') || []; } catch (e) { items = []; }
  function tr(key, fallback) {
    let lang = 'en';
    try { lang = localStorage.getItem('dawnpatrol-lang') || 'en'; } catch (e) {}
    const entry = (window.__I18N || {})[key];
    return (entry && entry[lang]) || fallback;
  }
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function pad(n) { return String(n).padStart(2, '0'); }
  function todayIso() { const d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function startOf(a) { return a.date + ' ' + (a.time || '12:00'); }
  function sportName(k) { const s = SPORTS.find(function (x) { return x[0] === k; }) || SPORTS[3]; return tr(s[1], s[2]); }
  function dur(m) { m = Math.round(Number(m) || 0); if (!m) return ''; return m >= 60 ? Math.floor(m / 60) + 'h ' + (m % 60) + 'm' : m + 'm'; }
  function meta(a) {
    return [a.date + (a.time ? ' ' + a.time : ''), dur(a.minutes), Number(a.km) > 0 ? Number(a.km) + ' km' : '',
      Number(a.power) > 0 ? Math.round(a.power) + ' W' : '', Number(a.hr) > 0 ? Math.round(a.hr) + ' bpm' : ''].filter(Boolean).join(' · ');
  }
  function save() {
    try { localStorage.setItem(LS, JSON.stringify(items)); } catch (e) {}
    if (db) db.doc('manual/activities').set({ items: items }).catch(function () { if (window.__enduralSaveFailed) window.__enduralSaveFailed(); });
  }
  function publish() {
    const s = items.slice().sort(function (a, b) { return startOf(a) < startOf(b) ? 1 : -1; }).slice(0, 6);
    window.__enduralManual = s.length ? s.map(function (a) { return a.name + ' (' + sportName(a.sport) + ') ' + meta(a) + (a.note ? ' - ' + a.note : ''); }).join('; ') : '';
  }
  // Put a node among date-ordered siblings (newest first).
  function placeSorted(container, node, start, selector) {
    const sibs = container.querySelectorAll(selector);
    for (let i = 0; i < sibs.length; i++) {
      if ((sibs[i].getAttribute('data-start') || '') < start) { sibs[i].parentNode.insertBefore(node, sibs[i]); return; }
    }
    const after = container.querySelector('.home-acts-all');
    if (after) container.insertBefore(node, after); else container.appendChild(node);
  }
  function card(a) {
    const d = el('details', 'activity-card manual-act');
    d.setAttribute('data-start', startOf(a));
    const sm = el('summary', '');
    const row = el('div', 'activity-row');
    const nm = el('span', 'activity-name');
    const dot = el('span', 'dot'); dot.style.background = 'var(--accent)'; nm.appendChild(dot);
    nm.appendChild(document.createTextNode(a.name + ' '));
    nm.appendChild(el('span', 'ride-type', tr('man_by_hand', 'Added by hand')));
    row.appendChild(nm);
    row.appendChild(el('span', 'activity-meta', meta(a)));
    sm.appendChild(row); d.appendChild(sm);
    const det = el('div', 'stat-detail');
    const ul = el('ul', 'trend-list');
    [[tr('man_f_sport', 'Sport'), sportName(a.sport)], [tr('man_f_min', 'Duration (min)'), dur(a.minutes)],
     [tr('man_f_km', 'Distance (km, optional)'), Number(a.km) > 0 ? a.km + ' km' : ''],
     [tr('man_f_power', 'Avg power (W, optional)'), Number(a.power) > 0 ? Math.round(a.power) + ' W' : ''],
     [tr('man_f_hr', 'Avg heart rate (optional)'), Number(a.hr) > 0 ? Math.round(a.hr) + ' bpm' : '']].forEach(function (r) {
      if (!r[1]) return;
      const li = el('li', ''); li.appendChild(el('span', '', r[0].replace(/ *\(.*\)$/, ''))); li.appendChild(el('span', '', r[1])); ul.appendChild(li);
    });
    det.appendChild(ul);
    if (a.note) det.appendChild(el('p', 'man-note', a.note));
    det.appendChild(el('p', 'muted', tr('man_load_note', "Added by hand, so it isn't counted in the fitness / fatigue chart (that uses your Garmin heart-rate data).")));
    const del = el('button', 'man-del', tr('man_delete', 'Delete this activity')); del.type = 'button';
    del.addEventListener('click', function () {
      if (!window.confirm(tr('man_delete_confirm', 'Delete this activity?'))) return;
      items = items.filter(function (x) { return x.id !== a.id; });
      save(); render();
    });
    det.appendChild(del);
    d.appendChild(det);
    return d;
  }
  function homeRow(a) {
    const r = el('div', 'home-act manual');
    r.setAttribute('data-start', startOf(a));
    const dot = el('span', 'dot'); dot.style.background = 'var(--accent)'; r.appendChild(dot);
    const g = el('div', 'grow');
    const n = el('div', 'home-act-name'); n.appendChild(document.createTextNode(a.name + ' '));
    n.appendChild(el('span', 'ride-type', tr('man_by_hand', 'Added by hand')));
    g.appendChild(n);
    g.appendChild(el('div', 'home-act-meta', meta(a)));
    r.appendChild(g);
    return r;
  }
  function form() {
    const f = el('form', 'ftp-form');
    function field(label, input, wide) { const l = el('label', wide ? 'wide' : '', label); l.appendChild(input); f.appendChild(l); return input; }
    const nm = el('input', ''); nm.type = 'text'; nm.maxLength = 60; nm.required = true; nm.placeholder = tr('man_f_name_ph', 'e.g. Club intervals');
    field(tr('man_f_name', 'Name'), nm, true);
    const sp = el('select', '');
    SPORTS.forEach(function (x) { const o = el('option', '', tr(x[1], x[2])); o.value = x[0]; sp.appendChild(o); });
    field(tr('man_f_sport', 'Sport'), sp);
    const dt = el('input', ''); dt.type = 'date'; dt.value = todayIso(); dt.max = todayIso(); dt.required = true;
    field(tr('man_f_date', 'Date'), dt);
    const tm = el('input', ''); tm.type = 'time';
    field(tr('man_f_time', 'Start time (optional)'), tm);
    function num(label, min, max, step) { const i = el('input', ''); i.type = 'number'; i.min = min; i.max = max; i.step = step; i.inputMode = 'decimal'; return field(label, i); }
    const mi = num(tr('man_f_min', 'Duration (min)'), '1', '1000', '1'); mi.required = true;
    const km = num(tr('man_f_km', 'Distance (km, optional)'), '0', '500', '0.1');
    const pw = num(tr('man_f_power', 'Avg power (W, optional)'), '0', '1000', '1');
    const hr = num(tr('man_f_hr', 'Avg heart rate (optional)'), '0', '230', '1');
    const nt = el('input', ''); nt.type = 'text'; nt.maxLength = 160;
    field(tr('man_f_note', 'Note (optional)'), nt, true);
    const row = el('div', 'row');
    const sv = el('button', 'save', tr('man_save', 'Save activity')); sv.type = 'submit';
    const cn = el('button', 'cancel', tr('man_cancel', 'Cancel')); cn.type = 'button';
    cn.addEventListener('click', function () { open = false; render(); });
    row.appendChild(sv); row.appendChild(cn); f.appendChild(row);
    f.addEventListener('submit', function (ev) {
      ev.preventDefault();
      add({ date: dt.value, time: tm.value || '', sport: sp.value, name: nm.value.trim(), minutes: Number(mi.value) || null,
        km: Number(km.value) || null, power: Number(pw.value) || null, hr: Number(hr.value) || null, note: nt.value.trim() });
      open = false;
      render();
    });
    return f;
  }
  function add(a) {
    if (!a || !a.date || !a.name) return;
    a.id = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    a.name = String(a.name).slice(0, 60);
    a.note = String(a.note || '').slice(0, 160);
    items.push(a);
    save();
  }
  window.__enduralAddManualActivity = function (a) { add(a); render(); };
  function render() {
    // tools
    tools.innerHTML = '';
    const wrap = el('div', 'man-tools');
    if (open) { const c = el('div', 'card'); c.appendChild(form()); wrap.appendChild(c); }
    else {
      const b = el('button', '', tr('man_add', '+ Add an activity')); b.type = 'button';
      b.addEventListener('click', function () { open = true; render(); });
      wrap.appendChild(b);
      wrap.appendChild(el('p', 'man-sub', tr('man_add_sub', "For a session your watch didn't record.")));
    }
    tools.appendChild(wrap);
    // Activities list
    list.querySelectorAll('.manual-act').forEach(function (n) { n.remove(); });
    const none = document.getElementById('no-acts');
    if (none) none.hidden = items.length > 0;
    items.forEach(function (a) { placeSorted(list, card(a), startOf(a), 'details.activity-card'); });
    // Home: Recent activity keeps its 4 newest rows
    const home = document.getElementById('home-acts');
    if (home) {
      home.querySelectorAll('.home-act.manual').forEach(function (n) { n.remove(); });
      items.forEach(function (a) { placeSorted(home, homeRow(a), startOf(a), '.home-act'); });
      home.querySelectorAll('.home-act').forEach(function (n, i) { n.hidden = i >= 4; });
    }
    publish();
  }
  window.addEventListener('endural:lang', render);
  render();
  (async function () {
    try { db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null; } catch (e) { db = null; }
    if (!db) return;
    try {
      const snap = await db.doc('manual/activities').get();
      if (snap.exists) {
        const d = snap.data();
        items = (d && Array.isArray(d.items)) ? d.items.slice() : [];
        try { localStorage.setItem(LS, JSON.stringify(items)); } catch (e) {}
      } else if (items.length) {
        db.doc('manual/activities').set({ items: items }).catch(function () {});
      }
    } catch (e) { /* keep the local copy */ }
    render();
  })();
})();
"""


def render(weight_kg) -> tuple[str, str, str]:
    """(markup, css, script) — plain strings, no f-string escaping."""
    js = POWER_JS.replace("__WEIGHT__", json.dumps(weight_kg)) + "\n" + MANUAL_JS
    return POWER_HTML, POWER_CSS, js
