/* Same-origin UI. No provider credentials, external scripts, or persistent chat storage. */
'use strict';
const $ = (id) => document.getElementById(id);
const state = { token: '', pending: null, urls: [], count: 0, ready: false };
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 });
const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
function notice(text = '') {
  $('service-notice').textContent = text;
  $('service-notice').hidden = !text;
}
async function request(path, options = {}, blob = false) {
  const headers = { ...options.headers };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, { ...options, headers, signal: options.signal || AbortSignal.timeout(15000) });
  if (!response.ok) {
    let message = `The service returned HTTP ${response.status}. Please try again.`;
    if (response.status === 401) message = 'An access token is required. Open Connection settings to connect.';
    else if (response.status === 503) message = 'The warehouse is not ready. Complete the data pipeline, then reconnect.';
    else if (response.status === 422) message = 'Please check your question or date range.';
    const error = new Error(message); error.status = response.status; throw error;
  }
  return blob ? response.blob() : response.json();
}
async function connect() {
  $('connection-text').textContent = 'Connecting';
  try {
    const health = await request('/health');
    const stats = await request('/metrics/overview');
    state.ready = true;
    $('connection-text').textContent = 'Data connected';
    $('connection-status').classList.remove('offline');
    $('mode-label').textContent = health.agent_mode === 'llm' ? 'AI-assisted analysis' : 'Local analysis tools';
    $('dataset-name').textContent = health.dataset;
    $('dataset-range').textContent = `${health.start_date} — ${health.end_date}`;
    $('trips-value').textContent = stats.total_trips == null ? '—' : compact.format(Number(stats.total_trips));
    $('trips-value').title = stats.total_trips == null ? '' : number.format(Number(stats.total_trips));
    $('days-value').textContent = number.format(stats.observed_days);
    $('days-note').textContent = `${stats.observed_days} of ${stats.requested_days} calendar days`;
    $('anomalies-value').textContent = stats.anomaly_days == null ? '—' : number.format(stats.anomaly_days);
    notice();
    return true;
  } catch (error) {
    state.ready = false;
    $('connection-text').textContent = error.status === 401 ? 'Access required' : 'Not connected';
    $('connection-status').classList.add('offline');
    $('mode-label').textContent = 'Not connected';
    for (const id of ['trips-value', 'days-value', 'anomalies-value']) $(id).textContent = '—';
    notice(error instanceof TypeError ? 'Cannot reach the local service. Start the API and reconnect in Connection settings.' : error.message);
    return false;
  }
}
function setBusy(busy) {
  $('send-button').disabled = busy;
  $('new-analysis').disabled = busy;
  $('stop-button').hidden = !busy;
  $('question-form').setAttribute('aria-busy', String(busy));
  for (const button of document.querySelectorAll('.suggestion')) button.disabled = busy;
}
function formatValue(value) {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'number') return number.format(value);
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}
function renderTable(parent, evidence) {
  const rows = evidence.rows || [];
  if (!rows.length) return;
  const wrap = element('div', 'table-wrap');
  wrap.tabIndex = 0; wrap.setAttribute('aria-label', 'Query results');
  const table = element('table');
  const columns = Object.keys(rows[0]);
  const heading = element('tr');
  for (const col of columns) { const th = element('th', '', col.replaceAll('_', ' ')); th.scope = 'col'; heading.append(th); }
  const thead = element('thead'); thead.append(heading); table.append(thead);
  const body = element('tbody'); table.append(body); wrap.append(table); parent.append(wrap);
  let shown = 0;
  const caption = element('p', 'table-caption');
  const more = element('button', 'text-button', 'Show more rows'); more.type = 'button';
  function appendRows() {
    const end = Math.min(shown + 25, rows.length);
    for (; shown < end; shown++) {
      const tr = element('tr');
      for (const col of columns) tr.append(element('td', '', formatValue(rows[shown][col])));
      body.append(tr);
    }
    caption.textContent = `${shown} of ${rows.length} returned rows${evidence.truncated ? ' · Query limit reached; narrow the date range.' : ''}`;
    more.hidden = shown === rows.length;
  }
  more.addEventListener('click', appendRows); parent.append(caption, more); appendRows();
}
function details(parent, title, value) {
  if (value === null || value === undefined || value === '') return;
  parent.append(element('div', 'detail-label', title), element('pre', 'code-block', typeof value === 'string' ? value : JSON.stringify(value, null, 2)));
}
function definitionCard(entry) {
  const card = element('article', 'definition');
  card.append(element('h3', '', entry.title), element('code', '', `${entry.name} · ${entry.unit}`), element('p', '', entry.definition));
  return card;
}
async function renderResponse(parent, answer, signal) {
  parent.replaceChildren();
  const heading = element('div', 'response-heading');
  const mark = element('img'); mark.src = '/assets/favicon.svg'; mark.alt = '';
  const statuses = { ok: 'Complete', partial: 'Partial coverage', no_data: 'No data', rejected: 'Query rejected', unsupported: 'Outside scope', invalid_request: 'Check dates', unavailable: 'Service unavailable' };
  const badge = element('span', 'badge', statuses[answer.status] || answer.status);
  if (answer.status !== 'ok') badge.classList.add(['rejected', 'unavailable', 'invalid_request'].includes(answer.status) ? 'error' : 'warning');
  heading.append(mark, element('strong', '', 'Taxi Data Agent'), badge);
  parent.append(heading, element('p', 'answer-text', answer.answer || 'No answer was returned.'));
  const result = answer.result || {};
  if (result.definitions) for (const entry of result.definitions) parent.append(definitionCard(entry));
  if (result.chart_url) {
    const chartArea = element('div'); parent.append(chartArea);
    if (/^\/charts\/[a-f0-9]{32}\.png$/.test(result.chart_url)) {
      try {
        const blob = await request(result.chart_url, { signal }, true);
        const url = URL.createObjectURL(blob); state.urls.push(url);
        const img = element('img', 'chart-image'); img.src = url; img.alt = `Daily taxi revenue from ${answer.plan?.start} to ${answer.plan?.end}`;
        const download = element('a', 'download', '↓ Download chart'); download.href = url; download.download = `taxi-revenue-${answer.plan?.start || 'chart'}.png`;
        chartArea.append(img, download);
      } catch (error) { chartArea.append(element('p', 'table-caption', 'The answer is ready, but the chart could not be loaded. Please try the chart request again.')); }
    }
  }
  if (result.evidence?.rows?.length && answer.plan?.route !== 'chart') renderTable(parent, result.evidence);
  const detail = element('details', 'evidence-details');
  detail.append(element('summary', '', 'Query & evidence'));
  const labels = { llm: 'Model planner', rules: 'Local planner', tool_router: 'Direct tool routing', table_router: 'Daily table routing', availability_precheck: 'Data availability check', explicit_sql: 'User-supplied SQL' };
  details(detail, 'PLAN', { tool: answer.plan?.route || 'No tool executed', planning_source: labels[answer.plan_source] || answer.plan_source || 'Request validation', date_range: answer.plan ? [answer.plan.start, answer.plan.end] : null, repair_attempts: answer.repair_attempts || 0 });
  details(detail, 'EXECUTED SQL', result.evidence?.sql);
  if (!result.evidence?.sql) details(detail, 'PLANNED SQL', answer.plan?.sql);
  details(detail, 'COVERAGE', result.coverage || (result.observed_days !== undefined ? { observed_days: result.observed_days } : null));
  if (answer.trace?.length) details(detail, 'EXECUTION EVENTS', answer.trace);
  if (answer.plan?.route === 'chart' && result.evidence) renderTable(detail, result.evidence);
  parent.append(detail);
}
async function ask(question) {
  question = question.trim();
  if (!question || state.pending) return;
  if (question.length > 2000) { notice('Please keep your question under 2,000 characters.'); return; }
  if (!state.ready && !await connect()) { $('connection-dialog').showModal(); return; }
  notice();
  const controller = new AbortController(); state.pending = controller; setBusy(true);
  $('question').value = ''; updateCount();
  $('welcome').classList.add('compact'); $('suggestions').hidden = true;
  const turn = element('article', 'turn'); turn.id = `turn-${++state.count}`;
  turn.append(element('div', 'question-bubble', question));
  const response = element('div', 'response'); turn.append(response); $('conversation').append(turn);
  const loading = element('div', 'loading-row');
  const clock = element('span', 'timing', '0s');
  loading.append(element('span', 'spinner'), element('span', '', 'Working on your question…'), clock); response.append(loading);
  const recent = element('button', 'recent-question', question); recent.title = question;
  recent.addEventListener('click', () => turn.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  $('recent-list').prepend(recent); $('recent-empty').hidden = true;
  const started = Date.now();
  const interval = setInterval(() => { clock.textContent = `${Math.floor((Date.now() - started) / 1000)}s`; }, 1000);
  let timedOut = false;
  const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 90000);
  turn.scrollIntoView({ behavior: 'smooth', block: 'start' });
  try {
    const answer = await request('/agent/ask', { method: 'POST', body: JSON.stringify({ question }), signal: controller.signal });
    await renderResponse(response, answer, controller.signal);
  } catch (error) {
    response.replaceChildren(element('p', 'answer-text', controller.signal.aborted ? (timedOut ? 'This request took too long. Try a narrower date range or reconnect.' : 'Stopped waiting for this answer. You can ask another question.') : error instanceof TypeError ? 'The service could not be reached. Check the connection and try again.' : error.message));
    const retry = element('button', 'text-button', 'Use this question again'); retry.addEventListener('click', () => { $('question').value = question; updateCount(); $('question').focus(); }); response.append(retry);
  } finally {
    clearInterval(interval); clearTimeout(timeout); state.pending = null; setBusy(false);
  }
}
function updateCount() { $('character-count').textContent = `${$('question').value.length.toLocaleString('en-US')} / 2,000`; }
$('question-form').addEventListener('submit', (event) => { event.preventDefault(); ask($('question').value); });
$('question').addEventListener('input', updateCount);
$('question').addEventListener('keydown', (event) => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); ask($('question').value); } });
$('stop-button').addEventListener('click', () => state.pending?.abort());
for (const button of document.querySelectorAll('[data-question]')) button.addEventListener('click', () => ask(button.dataset.question));
$('new-analysis').addEventListener('click', () => {
  if (state.pending) return;
  for (const url of state.urls) URL.revokeObjectURL(url); state.urls = [];
  $('conversation').replaceChildren(); $('recent-list').replaceChildren(); $('recent-empty').hidden = false;
  $('welcome').classList.remove('compact'); $('suggestions').hidden = false; $('question').value = ''; updateCount(); $('question').focus();
});
$('nav-agent').addEventListener('click', () => $('question').focus());
document.addEventListener('keydown', (event) => { if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); $('question').focus(); } });
for (const button of document.querySelectorAll('[data-close]')) button.addEventListener('click', () => $(button.dataset.close).close());
$('connection-button').addEventListener('click', () => $('connection-dialog').showModal());
$('connection-form').addEventListener('submit', async (event) => {
  event.preventDefault(); state.token = $('access-token').value.trim(); $('access-token').value = '';
  $('connection-feedback').textContent = 'Connecting…';
  if (await connect()) { $('connection-feedback').textContent = ''; $('connection-dialog').close(); }
  else $('connection-feedback').textContent = 'Connection failed. Check the service and access token.';
});
async function openDictionary() {
  $('dictionary-dialog').showModal(); const target = $('dictionary-content'); target.replaceChildren(element('p', '', 'Loading definitions…'));
  try { const data = await request('/dictionary'); target.replaceChildren(...data.definitions.map(definitionCard)); }
  catch (error) { target.replaceChildren(element('p', '', error.message)); }
}
$('dictionary-button').addEventListener('click', openDictionary);
$('mobile-dictionary').addEventListener('click', openDictionary);
connect();
