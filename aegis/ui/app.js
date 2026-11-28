/* Aegis control-plane UI. Every value comes from a real API call. */
const $ = (id) => document.getElementById(id);
const KEY = () => $('apikey').value;
const TITLES = {
  overview: ['Platform Overview', 'Live state from the Aegis API'],
  models: ['Model Garden', 'Approved deployments and their governance fields'],
  playground: ['Routing Playground', 'Real policy decision and routing explanation'],
  policy: ['Policy Simulator', 'Data-residency decision matrix and live evaluation'],
  reliability: ['Reliability Lab', 'Controlled failure injection and fail-closed behaviour'],
  benchmarks: ['Benchmark Center', 'Real measured results only'],
  gpu: ['GPU Planner', 'Theoretical VRAM / KV-cache capacity planning'],
  audit: ['Audit & Operations', 'Sanitised decisions and administrative events'],
};

async function api(path, options = {}) {
  const headers = Object.assign({ 'X-API-Key': KEY() }, options.headers || {});
  if (options.body) headers['Content-Type'] = 'application/json';
  const resp = await fetch(path, Object.assign({}, options, { headers }));
  const text = await resp.text();
  let body;
  try { body = JSON.parse(text); } catch (_) { body = text; }
  if (!resp.ok) throw new Error((body && body.detail) || resp.status + ' ' + text.slice(0, 200));
  return body;
}

function tag(text, kind = '') { return `<span class="tag ${kind}">${text}</span>`; }
function esc(v) { return String(v ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function formatCost(value) {
  if (value === 0) return '0';
  if (value < 0.000001) return value.toExponential(2);
  return value.toFixed(6);
}

function setTab(tab) {
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.id === 'tab-' + tab));
  $('title').textContent = TITLES[tab][0];
  $('subtitle').textContent = TITLES[tab][1];
  load(tab);
}

async function load(tab) {
  try {
    if (tab === 'overview') await loadOverview();
    if (tab === 'models') await loadModels();
    if (tab === 'reliability') await loadReliability();
    if (tab === 'benchmarks') await loadBenchmarks();
    if (tab === 'audit') await loadAudit();
  } catch (e) { $('subtitle').textContent = 'Error: ' + e.message; }
}

async function loadOverview() {
  const [health, models, metrics] = await Promise.all([api('/health'), api('/models'), fetch('/metrics').then(r => r.text())]);
  const vals = {};
  metrics.split('\n').forEach(line => {
    const m = line.match(/^(aegis_\w+)(?:\{[^}]*\})?\s+([\d.]+)$/);
    if (m) vals[m[1]] = (vals[m[1]] || 0) + Number(m[2]);
  });
  const success = vals['aegis_requests_total'] || 0;
  $('overview-cards').innerHTML = [
    ['Platform status', health.status], ['Policy version', health.policy_version],
    ['Approved models', health.approved_count + ' / ' + health.model_count],
    ['Requests recorded', success.toFixed(0)],
    ['Policy decisions', (vals['aegis_policy_decisions_total'] || 0).toFixed(0)],
    ['Estimated cost (USD)', formatCost(vals['aegis_estimated_cost_usd_total'] || 0)],
    ['Fallbacks', (vals['aegis_fallbacks_total'] || 0).toFixed(0)],
    ['Demo keys active', health.demo_keys_active ? 'YES — lab only' : 'no'],
  ].map(([label, value]) => `<div class="card"><div class="label">${label}</div><div class="value">${esc(value)}</div></div>`).join('');
  const byEnv = {};
  models.models.forEach(m => { byEnv[m.deployment_environment] = (byEnv[m.deployment_environment] || 0) + 1; });
  $('overview-models').innerHTML = Object.entries(byEnv).map(([k, v]) => `${esc(k)}: ${v}`).join('<br>') || 'No models';
  $('overview-metrics').textContent = metrics.split('\n').filter(l => l.startsWith('aegis_') && !l.startsWith('#')).slice(0, 60).join('\n') || 'No metrics yet';
}

async function loadModels() {
  const data = await api('/models');
  $('models-disclaimer').textContent = data.cost_disclaimer || '';
  $('model-table').innerHTML = `<div class="scroll"><table><thead><tr><th>Model</th><th>Environment</th><th>Status</th><th>Classes</th><th>Regions</th><th>Cap</th><th>Cost in/out per 1k*</th><th>Mode</th></tr></thead><tbody>` +
    data.models.map(m => `<tr><td><strong>${esc(m.model_id)}</strong><br><span class="muted small">${esc(m.display_name)}</span></td><td>${esc(m.deployment_environment)}</td><td>${m.approved ? tag('APPROVED','ok') : tag('NOT APPROVED','warn')} ${m.enabled ? '' : tag('DISABLED','err')}</td><td>${m.data_classification_allowed.join(', ')}</td><td>${m.permitted_regions.join(',')}</td><td>${m.capability_tier}</td><td>${m.estimated_input_cost_per_1k_tokens} / ${m.estimated_output_cost_per_1k_tokens}</td><td>${m.simulated ? tag('SIMULATED','warn') : tag('REAL')}</td></tr>`).join('') +
    '</tbody></table></div><p class="muted small">* Illustrative configuration, not provider quotations.</p>';
}

$('route-form').addEventListener('submit', async e => {
  e.preventDefault();
  const regions = $('pg-region').value.split(',').map(s => s.trim()).filter(Boolean);
  const body = {
    prompt: $('pg-prompt').value, data_classification: $('pg-class').value,
    task: $('pg-task').value, required_capability: Number($('pg-cap').value),
    routing_strategy: $('pg-strategy').value, permitted_regions: regions,
    model: $('pg-model').value || null,
  };
  $('pg-result').textContent = 'Evaluating…';
  try {
    const [decision, completion] = await Promise.all([
      api('/routing/decision', { method: 'POST', body: JSON.stringify(body) }),
      api('/v1/chat/completions', { method: 'POST', body: JSON.stringify(body) }).catch(err => ({ denied: err.message })),
    ]);
    $('pg-result').textContent = JSON.stringify({ policy: decision.policy, routing: decision.routing, completion }, null, 2);
  } catch (err) { $('pg-result').textContent = 'Error: ' + err.message; }
});

$('pol-run').addEventListener('click', async () => {
  const body = { data_classification: $('pol-class').value, permitted_regions: $('pol-region').value.split(',').map(s=>s.trim()).filter(Boolean), model: $('pol-model').value || null };
  try { $('pol-result').textContent = JSON.stringify(await api('/policy/evaluate', { method:'POST', body:JSON.stringify(body) }), null, 2); }
  catch (err) { $('pol-result').textContent = 'Denied: ' + err.message; }
});

async function loadReliability() {
  const models = await api('/models');
  const select = $('inj-model');
  if (!select.options.length) models.models.filter(m => m.simulated).forEach(m => select.insertAdjacentHTML('beforeend', `<option>${esc(m.model_id)}</option>`));
  await refreshRelState();
}
async function refreshRelState() {
  try { $('rel-state').textContent = JSON.stringify(await api('/reliability/state'), null, 2); }
  catch (e) { $('rel-state').textContent = 'Error: ' + e.message; }
}
$('inject-form').addEventListener('submit', async e => {
  e.preventDefault();
  const body = { model_id: $('inj-model').value, mode: $('inj-mode').value, calls: Number($('inj-calls').value) };
  try { await api('/reliability/inject', { method:'POST', body:JSON.stringify(body) }); await refreshRelState(); }
  catch (err) { $('rel-state').textContent = 'Error: ' + err.message; }
});
$('inj-reset').addEventListener('click', async () => { await api('/reliability/reset', {method:'POST'}); await refreshRelState(); });

async function loadBenchmarks() {
  try {
    const data = await api('/benchmarks');
    if (!data.count) { $('bench-list').textContent = 'No benchmark data yet — run benchmarks/runner.py and refresh.'; return; }
    $('bench-list').innerHTML = data.reports.map((r) => {
      const s = r.summary || {};
      const lat = s.latency_ms || {};
      return `<div class="card" style="margin-bottom:10px">
        <strong>${esc(r.name)}</strong>
        <div class="muted small">${esc(r.label || '')} · ${esc(r.system?.timestamp_utc || '')}</div>
        <div>Requests: ${esc(s.requests ?? '?')} · Success: ${esc(s.successful ?? '?')}/${esc(s.requests ?? '?')} · p50: ${esc(lat.p50 ?? '?')} ms · p95: ${esc(lat.p95 ?? '?')} ms · RPS: ${esc(s.requests_per_second ?? '?')}</div>
        <div class="muted small">${esc(r.system?.profile || 'profile not recorded')}</div>
        ${r.error ? `<div class="tag err">${esc(r.error)}</div>` : ''}
      </div>`;
    }).join('');
  } catch (e) { $('bench-list').textContent = 'No benchmark data yet (' + e.message + ')'; }
}

$('gpu-form').addEventListener('submit', async e => {
  e.preventDefault();
  const q = new URLSearchParams({ params_billions: $('gpu-params').value, precision: $('gpu-precision').value, context_length: $('gpu-ctx').value, concurrency: $('gpu-conc').value, gpu_vram_gb: $('gpu-vram').value, kv_heads: $('gpu-kvh').value });
  try { $('gpu-result').textContent = JSON.stringify(await api('/gpu/estimate?' + q), null, 2); }
  catch (err) { $('gpu-result').textContent = 'Error: ' + err.message; }
});

async function loadAudit() {
  try {
    const data = await api('/audit/events?limit=40');
    $('audit-list').innerHTML = data.events.length ? '<div class="scroll"><table><thead><tr><th>Time</th><th>Event</th><th>Reason</th><th>Model</th><th>Tenant</th></tr></thead><tbody>' +
      data.events.map(ev => `<tr><td>${esc(ev.timestamp)}</td><td>${esc(ev.event_type)}</td><td>${esc(ev.reason_code || '')}</td><td>${esc(ev.model_id || '')}</td><td>${esc(ev.tenant_id || '')}</td></tr>`).join('') + '</tbody></table></div>' : 'No audit events yet.';
  } catch (e) { $('audit-list').textContent = 'Error: ' + e.message; }
}

document.querySelectorAll('nav button').forEach(b => b.addEventListener('click', () => setTab(b.dataset.tab)));
$('refresh').addEventListener('click', () => load(document.querySelector('nav button.active').dataset.tab));
setTab('overview');