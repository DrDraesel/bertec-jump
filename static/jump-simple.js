/* Jump assessment page: six tests, camera counters, one plan. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const $ = id => document.getElementById(id);
  const catalogCache = { sig: '', items: [] };
  let inflight = false;
  let subjectFilled = false;
  let saving = false;

  function num(v, d) {
    return (typeof v === 'number' && Number.isFinite(v)) ? v.toFixed(d) : null;
  }

  async function api(path, options) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(path, Object.assign({ signal: controller.signal }, options || {}));
      let data = null;
      try { data = await response.json(); } catch (error) { data = null; }
      return { ok: response.ok, status: response.status, data: data };
    } catch (error) {
      return { ok: false, status: 0, data: null };
    } finally {
      clearTimeout(timer);
    }
  }
  const post = (path, body) => api(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {})
  });

  function ensureTiles(catalog) {
    const sig = (catalog || []).map(t => t.id).join(',');
    if (sig === catalogCache.sig) return;
    catalogCache.sig = sig;
    const host = $('tests');
    if (!host) return;
    host.textContent = '';
    for (const t of catalog) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'test';
      button.dataset.id = t.id;
      button.setAttribute('aria-pressed', 'false');
      const name = document.createElement('span');
      name.className = 'test-name';
      name.textContent = t.name;
      const count = document.createElement('span');
      count.className = 'test-count';
      count.textContent = '0';
      const cue = document.createElement('span');
      cue.className = 'test-cue';
      cue.textContent = t.cue || '';
      const best = document.createElement('span');
      best.className = 'test-best';
      best.textContent = '';
      button.append(name, count, cue, best);
      host.appendChild(button);
    }
  }

  function renderTiles(data) {
    const counts = (data.camera && data.camera.counts) || {};
    const bests = (data.camera && data.camera.best_height_pct_body) || {};
    document.querySelectorAll('#tests .test').forEach(tile => {
      const id = tile.dataset.id;
      const reps = counts[id] || 0;
      const best = bests[id];
      const count = tile.querySelector('.test-count');
      const bestNode = tile.querySelector('.test-best');
      if (count) {
        count.textContent = String(reps);
        count.classList.toggle('has', reps > 0);
      }
      if (bestNode) {
        bestNode.textContent = (typeof best === 'number') ? ('best ' + best.toFixed(1) + ' % body height') : 'no rep yet';
      }
      const on = data.selected === id;
      tile.classList.toggle('selected', on);
      tile.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function testName(id) {
    const hit = catalogCache.items.find(t => t.id === id);
    return hit ? hit.name : id;
  }

  function renderLive(data) {
    const camera = data.camera || {};
    const counts = camera.counts || {};
    const bests = camera.best_height_pct_body || {};
    const selected = data.selected;
    const subject = data.subject || {};
    const kicker = $('live-kicker');
    const counter = $('live-count');
    const sub = $('live-sub');
    const bestLine = $('live-best');
    let reps;
    let bestPct;
    if (selected) {
      kicker.textContent = testName(selected).toUpperCase() + ' · REPS';
      reps = counts[selected] || 0;
      bestPct = bests[selected];
    } else {
      kicker.textContent = 'ALL REPS · SELECT A TEST TO COUNT ONE TYPE';
      reps = camera.reps || 0;
      bestPct = null;
    }
    counter.textContent = String(reps);
    if (camera.available === false) {
      sub.textContent = camera.note || 'camera jump tracking unavailable';
    } else if (camera.ready === false) {
      sub.textContent = 'camera · waiting for a standing pose';
    } else {
      sub.textContent = 'camera ' + (selected ? '· rep counted when the trunk lands' : '· ' + (camera.reps || 0) + ' reps recorded in total');
    }
    const parts = [];
    if (typeof bestPct === 'number' && bestPct > 0) {
      parts.push('Best ' + bestPct.toFixed(1) + ' % of body height');
      if (subject.height_cm) {
        const cm = bestPct / 100 * subject.height_cm;
        parts.push(cm.toFixed(1) + ' cm');
        if (subject.mass_kg) {
          const watts = 60.7 * cm + 45.3 * subject.mass_kg - 2055;
          if (watts > 0) parts.push('est. peak power ' + Math.round(watts) + ' W');
        }
      }
    } else if (selected) {
      parts.push('No rep recorded for this test yet.');
    }
    bestLine.textContent = parts.join('  ·  ');
  }

  function renderSubject(data) {
    const subject = data.subject || {};
    const note = $('subject-status');
    if (!subjectFilled) {
      subjectFilled = true;
      if (subject.height_cm && $('subject-height')) $('subject-height').value = String(subject.height_cm);
      if (subject.mass_kg && $('subject-mass')) $('subject-mass').value = String(subject.mass_kg);
    }
    if (note) {
      const bits = [];
      if (subject.height_cm) bits.push('height ' + subject.height_cm + ' cm');
      if (subject.mass_kg) bits.push('mass ' + subject.mass_kg + ' kg');
      note.textContent = bits.length
        ? 'set: ' + bits.join(' · ')
        : 'optional — height and mass unlock cm and power';
    }
  }

  function renderChange(data) {
    const section = $('change');
    const list = $('change-list');
    const change = data.change || {};
    const keys = Object.keys(change);
    if (!section || !list) return;
    if (!data.baseline || !keys.length) {
      section.hidden = true;
      return;
    }
    list.textContent = '';
    for (const id of keys) {
      const row = change[id];
      const parts = [];
      if (typeof row.best_pct_body === 'number') parts.push((row.best_pct_body >= 0 ? '+' : '') + row.best_pct_body.toFixed(1) + ' %');
      if (typeof row.best_cm === 'number') parts.push((row.best_cm >= 0 ? '+' : '') + row.best_cm.toFixed(1) + ' cm');
      if (typeof row.power_w === 'number') parts.push((row.power_w >= 0 ? '+' : '') + Math.round(row.power_w) + ' W');
      if (!parts.length) continue;
      const item = document.createElement('li');
      const label = document.createElement('span');
      label.textContent = testName(id);
      const value = document.createElement('span');
      const first = row.best_pct_body;
      value.textContent = parts.join('  ·  ');
      value.className = (typeof first === 'number') ? (first >= 0 ? 'up' : 'down') : '';
      item.append(label, value);
      list.appendChild(item);
    }
    const when = (data.baseline && data.baseline.ts) ? String(data.baseline.ts).slice(0, 10) : '';
    if (when) {
      const caption = document.createElement('li');
      caption.className = 'muted small';
      caption.textContent = 'baseline saved ' + when;
      list.appendChild(caption);
    }
    section.hidden = list.children.length === 0;
  }

  function renderPlan(plan) {
    const focusHost = $('plan-focus');
    const exHost = $('plan-exercises');
    const todo = $('plan-todo');
    const note = $('plan-note');
    if (!focusHost || !exHost) return;
    focusHost.textContent = '';
    exHost.textContent = '';
    const p = plan || {};
    for (const focus of (p.focus || [])) {
      const item = document.createElement('li');
      const strong = document.createElement('strong');
      strong.textContent = focus.area || '';
      item.append(strong, document.createTextNode(' — ' + (focus.finding || '')));
      focusHost.appendChild(item);
    }
    for (const ex of (p.exercises || [])) {
      const item = document.createElement('li');
      const strong = document.createElement('strong');
      strong.textContent = ex.name || '';
      const dose = document.createElement('span');
      dose.className = 'dose';
      dose.textContent = ex.dose || '';
      const why = document.createElement('span');
      why.className = 'why';
      why.textContent = ex.why || '';
      item.append(strong, dose, why);
      exHost.appendChild(item);
    }
    if (todo) {
      const missing = p.to_complete || [];
      todo.textContent = missing.length ? ('Still to record — ' + missing.join('; ') + '.') : '';
    }
    if (note) {
      const days = p.retest_in_days;
      note.textContent = (p.note || '') + (days ? ' Retest in about ' + days + ' days.' : '');
    }
  }

  function render(data) {
    catalogCache.items = data.catalog || catalogCache.items;
    ensureTiles(data.catalog || []);
    renderTiles(data);
    renderLive(data);
    renderSubject(data);
    renderChange(data);
    renderPlan(data.plan);
  }

  async function load() {
    if (inflight) return;
    inflight = true;
    try {
      const response = await api('/api/jump/simple');
      if (response.ok && response.data && response.data.ok) render(response.data);
    } finally {
      inflight = false;
    }
  }

  function bind() {
    const tests = $('tests');
    if (tests) {
      tests.addEventListener('click', async event => {
        const tile = event.target.closest('.test');
        if (!tile) return;
        const id = tile.dataset.id;
        const current = tile.classList.contains('selected') ? null : id;
        const response = await post('/api/jump/simple/select', { test: current });
        if (response.ok) load();
      });
    }
    const subjectSave = $('subject-save');
    if (subjectSave) {
      subjectSave.addEventListener('click', async () => {
        const height = parseFloat($('subject-height').value);
        const mass = parseFloat($('subject-mass').value);
        const response = await post('/api/jump/simple/subject', {
          height_cm: Number.isFinite(height) ? height : null,
          mass_kg: Number.isFinite(mass) ? mass : null
        });
        if (response.ok) {
          subjectFilled = true;
          load();
        }
      });
    }
    const save = $('save');
    if (save) {
      save.addEventListener('click', async () => {
        if (saving) return;
        saving = true;
        const note = $('saved-note');
        if (note) note.textContent = 'Saving…';
        try {
          const response = await post('/api/jump/simple/save', {});
          if (response.ok && response.data && response.data.ok) {
            if (note) note.textContent = 'Saved · ' + (response.data.saved_count || 1) + ' assessment(s) on file';
            await load();
          } else {
            if (note) note.textContent = (response.data && response.data.error) || 'Could not save';
          }
        } finally {
          saving = false;
        }
      });
    }
    const reset = $('reset');
    if (reset) {
      reset.addEventListener('click', async () => {
        const response = await post('/api/jump/simple/reset', {});
        if (response.ok) {
          const note = $('saved-note');
          if (note) note.textContent = '';
          load();
        }
      });
    }
    load();
    setInterval(load, 700);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
})();
