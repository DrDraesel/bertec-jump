/* Jump types panel: the six field tests (reference) + camera-only rep tracking.
   Every number shown is an API value; card text is the catalog, never invented. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const $ = id => document.getElementById(id);
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  function format(value, decimals = 1) {
    return finite(value) ? value.toFixed(decimals) : '—';
  }
  function clear(node) { while (node && node.firstChild) node.removeChild(node.firstChild); }
  function line(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = String(text);
    return el;
  }

  function renderTypes(catalog) {
    const host = $('jump-types');
    if (!host) return;
    clear(host);
    const types = Array.isArray(catalog.types) ? catalog.types : [];
    types.forEach((t, i) => {
      const card = line('article', 'jump-type');
      card.appendChild(line('p', 'metric-label', String(i + 1).padStart(2, '0') + ' · ' + (t.name || 'Test')));
      card.appendChild(line('p', 'jump-cue', t.cue || ''));
      card.appendChild(line('p', 'small muted', t.tells || ''));
      if (Array.isArray(t.metrics) && t.metrics.length) {
        card.appendChild(line('p', 'small jump-metrics', t.metrics.join(' · ')));
      }
      host.appendChild(card);
    });
    const lock = $('jump-lock');
    if (lock) {
      lock.hidden = false;
      lock.textContent = catalog.jump_enabled === true
        ? 'Plate jump metrics: UNLOCKED for this serial (jump_testing approved).'
        : 'Plate jump metrics: LOCKED until jump_testing is approved for this serial. Camera reps below are estimates only.';
      lock.classList.toggle('ok', catalog.jump_enabled === true);
    }
    const status = $('jump-status');
    if (status) status.textContent = catalog.note || '';
  }

  function renderCamera(state) {
    const count = $('jump-rep-count');
    const list = $('jump-reps');
    if (!count || !list) return;
    if (!state || state.available !== true) {
      count.textContent = (state && state.note) || 'Camera jump tracking unavailable.';
      return;
    }
    count.textContent = state.ready === false
      ? 'Waiting for a standing pose (baseline)…'
      : String(state.reps || 0) + ' reps detected · camera estimate, percent of body height';
    clear(list);
    const last = Array.isArray(state.last) ? state.last : [];
    last.slice().reverse().forEach(rep => {
      const item = line('li', 'jump-rep');
      const kind = rep.type ? rep.type.replace(/_/g, ' ') : 'unclassified';
      item.appendChild(line('strong', '', kind));
      item.appendChild(line('span', 'small muted',
        ' · ' + format(rep.height_pct_body, 1) + '% body height'
        + ' · dip ' + format(rep.dip_pct_body, 1) + '%'
        + ' · hold ' + format(rep.hold_s, 2) + ' s'
        + (rep.hops > 1 ? ' · hop ' + rep.hops : '')));
      list.appendChild(item);
    });
  }

  async function getJson(path, options) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(path, Object.assign({ signal: controller.signal }, options || {}));
      if (!response.ok) return null;
      return await response.json();
    } catch (error) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async function loadCatalog() {
    const data = await getJson('/api/jump/types');
    if (data && data.ok) renderTypes(data);
  }

  async function pollCamera() {
    const data = await getJson('/api/jump/camera');
    if (data && data.ok) renderCamera(data.jump_camera);
  }

  function bind() {
    if (!$('jump-types')) return;
    loadCatalog();
    pollCamera();
    setInterval(pollCamera, 800);
    const reset = $('jump-reset');
    if (reset) reset.addEventListener('click', async () => {
      const data = await getJson('/api/jump/camera/reset', { method: 'POST' });
      if (data && data.ok) renderCamera(data.jump_camera);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
})();
