#!/usr/bin/env node
// Verify Prometheus scrape targets, alert rules, Alertmanager and Grafana
// provisioning through local port-forwards.
//
//   node scripts/verify-monitoring.mjs \
//     --prom http://127.0.0.1:19090 --alertmanager http://127.0.0.1:19093 \
//     --grafana http://127.0.0.1:13000 --grafana-user admin --grafana-password ... \
//     --out evidence/monitoring
import fs from 'node:fs';
import path from 'node:path';

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
const prom = arg('prom', 'http://127.0.0.1:19090').replace(/\/$/, '');
const am = arg('alertmanager', 'http://127.0.0.1:19093').replace(/\/$/, '');
const grafana = arg('grafana', 'http://127.0.0.1:13000').replace(/\/$/, '');
const grafanaUser = arg('grafana-user', 'admin');
const grafanaPassword = arg('grafana-password', '');
const outDir = arg('out', 'evidence/monitoring');
fs.mkdirSync(outDir, { recursive: true });

const summary = { started_at: new Date().toISOString(), checks: [], errors: [], prometheus: {}, alertmanager: {}, grafana: {} };
function check(name, ok, detail = '') {
  summary.checks.push({ name, ok: Boolean(ok), detail });
  if (!ok) summary.errors.push(`${name}${detail ? ': ' + detail : ''}`);
}
function save(name, text) { fs.writeFileSync(path.join(outDir, name), text); }
async function get(url, { auth = false, timeout = 10000 } = {}) {
  const headers = {};
  if (auth && grafanaPassword) headers.Authorization = 'Basic ' + Buffer.from(`${grafanaUser}:${grafanaPassword}`).toString('base64');
  const r = await fetch(url, { headers, signal: AbortSignal.timeout(timeout) });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch {}
  return { status: r.status, text, json };
}
async function waitFor(label, fn, tries = 20, delayMs = 1500) {
  let last;
  for (let i = 0; i < tries; i++) {
    try { const v = await fn(); if (v) return v; } catch (e) { last = e; }
    await new Promise((r) => setTimeout(r, delayMs));
  }
  if (last) console.error(label, last.message);
  return null;
}

async function meta() {
  await waitFor('prometheus ready', async () => (await get(`${prom}/-/ready`)).status === 200);
  await waitFor('alertmanager ready', async () => (await get(`${am}/-/ready`)).status === 200);
  await waitFor('grafana ready', async () => (await get(`${grafana}/api/health`)).status === 200);
}

async function verifyPrometheus() {
  const targets = await get(`${prom}/api/v1/targets?state=active`);
  save('prometheus-targets.json', targets.text);
  const active = targets.json?.data?.activeTargets || [];
  const goTargets = active.filter((t) => t.labels?.job === 'go-service');
  const upGo = goTargets.filter((t) => t.health === 'up');
  summary.prometheus.targets_total = active.length;
  summary.prometheus.go_service_targets = goTargets.length;
  summary.prometheus.go_service_up = upGo.length;
  summary.prometheus.go_service_targets_detail = upGo.map((t) => ({ instance: t.labels?.instance, pod: t.labels?.pod, scrapeUrl: t.scrapeUrl, lastScrape: t.lastScrape, health: t.health }));
  check('Prometheus: go-service targets present', goTargets.length >= 2, `targets=${goTargets.length}`);
  check('Prometheus: all go-service targets UP', goTargets.length > 0 && upGo.length === goTargets.length, `up=${upGo.length}/${goTargets.length}`);

  const rules = await get(`${prom}/api/v1/rules`);
  save('prometheus-rules.json', rules.text);
  const groups = rules.json?.data?.groups || [];
  const rulesFlat = groups.flatMap((g) => (g.rules || []).map((r) => ({ group: g.name, name: r.name, state: r.state, health: r.health, query: r.query, duration: r.duration, alerts: r.alerts || [] })));
  const high = rulesFlat.find((r) => r.name === 'HighAnomalyRate');
  summary.prometheus.rules = rulesFlat.map((r) => ({ group: r.group, name: r.name, state: r.state, health: r.health, query: r.query }));
  check('Prometheus: HighAnomalyRate rule loaded', Boolean(high), `rules=${rulesFlat.map((r) => r.name).join(',')}`);
  check('Prometheus: HighAnomalyRate rule expression mentions anomalies_total and > 5', Boolean(high && /anomalies_total/.test(high.query) && />\s*5/.test(high.query)), high?.query || '');

  const alertmanagers = await get(`${prom}/api/v1/alertmanagers`);
  save('prometheus-alertmanagers.json', alertmanagers.text);
  const activeAM = alertmanagers.json?.data?.activeAlertmanagers || [];
  summary.prometheus.active_alertmanagers = activeAM.map((a) => a.url);
  check('Prometheus: Alertmanager discovered', activeAM.length >= 1, JSON.stringify(activeAM));

  const alerts = await get(`${prom}/api/v1/alerts`);
  save('prometheus-alerts.json', alerts.text);
  const firing = (alerts.json?.data?.alerts || []).filter((a) => a.state === 'firing');
  summary.prometheus.firing_alerts = firing.map((a) => ({ alertname: a.labels?.alertname, state: a.state, value: a.value }));
  check('Prometheus: alerts endpoint reachable', alerts.status === 200, `HTTP ${alerts.status}`);

  const up = await get(`${prom}/api/v1/query?query=${encodeURIComponent('up{job="go-service"}')}`);
  save('query-up.json', up.text);
  const upResult = up.json?.data?.result || [];
  summary.prometheus.query_up_series = upResult.length;
  check('Prometheus: query up{job="go-service"} returns series', upResult.length >= 2, `series=${upResult.length}`);

  const ruleState = await get(`${prom}/api/v1/query?query=${encodeURIComponent('ALERTS{alertname="HighAnomalyRate"}')}`);
  save('query-alerts.json', ruleState.text);
  summary.prometheus.alert_series = (ruleState.json?.data?.result || []).map((r) => ({ state: r.metric?.alertstate, value: r.value?.[1] }));
}

async function verifyAlertmanager() {
  const status = await get(`${am}/api/v2/status`);
  save('alertmanager-status.json', status.text);
  summary.alertmanager.version = status.json?.versionInfo?.version || status.json?.version || null;
  summary.alertmanager.cluster_status = status.json?.cluster?.status || null;
  check('Alertmanager: API reachable', status.status === 200, `HTTP ${status.status}`);
  const alerts = await get(`${am}/api/v2/alerts`);
  save('alertmanager-alerts.json', alerts.text);
  const active = Array.isArray(alerts.json) ? alerts.json : [];
  summary.alertmanager.alerts = active.map((a) => ({ alertname: a.labels?.alertname, status: a.status?.state, startsAt: a.startsAt }));
  check('Alertmanager: API /alerts reachable', alerts.status === 200, `HTTP ${alerts.status}`);
}

async function verifyGrafana() {
  const health = await get(`${grafana}/api/health`);
  save('grafana-health.json', health.text);
  check('Grafana: health ok', health.json?.database === 'ok', health.text.slice(0, 200));

  const ds = await get(`${grafana}/api/datasources`, { auth: true });
  save('grafana-datasources.json', ds.text);
  const datasources = Array.isArray(ds.json) ? ds.json : [];
  const promDS = datasources.find((d) => d.type === 'prometheus');
  summary.grafana.datasources = datasources.map((d) => ({ name: d.name, uid: d.uid, type: d.type, url: d.url, isDefault: d.isDefault }));
  check('Grafana: Prometheus datasource provisioned', Boolean(promDS), JSON.stringify(summary.grafana.datasources));
  check('Grafana: Prometheus datasource URL points to prometheus-server', Boolean(promDS && promDS.url?.includes('prometheus-server')), promDS?.url || '');

  const search = await waitFor('grafana dashboards loaded', async () => {
    const r = await get(`${grafana}/api/search?type=dash-db`, { auth: true });
    const arr = Array.isArray(r.json) ? r.json : [];
    return arr.length >= 3 ? r : null;
  });
  if (search) save('grafana-search.json', search.text);
  const dashboards = (Array.isArray(search?.json) ? search.json : []).filter((d) => ['highload-rps', 'highload-latency', 'highload-anomalies'].includes(d.uid));
  summary.grafana.dashboards = dashboards.map((d) => ({ uid: d.uid, title: d.title, url: d.url }));
  check('Grafana: 3 provisioned dashboards found', dashboards.length === 3, `found=${dashboards.map((d) => d.uid).join(',')}`);

  for (const uid of ['highload-rps', 'highload-latency', 'highload-anomalies']) {
    const d = await get(`${grafana}/api/dashboards/uid/${uid}`, { auth: true });
    save(`grafana-dashboard-${uid}.json`, d.text);
    const panels = d.json?.dashboard?.panels || [];
    check(`Grafana: dashboard ${uid} readable`, d.status === 200 && panels.length >= 4, `HTTP ${d.status}, panels=${panels.length}`);
    const anon = await get(`${grafana}/api/dashboards/uid/${uid}`, { auth: false });
    if (uid === 'highload-rps') {
      summary.grafana.anonymous_dashboard_access = anon.status;
      check('Grafana: anonymous viewer can read dashboards', anon.status === 200, `HTTP ${anon.status}`);
    }
  }

  const proxy = await get(`${grafana}/api/datasources/proxy/uid/prometheus/api/v1/query?query=${encodeURIComponent('up{job="go-service"}')}`, { auth: true });
  save('grafana-datasource-proxy-query.json', proxy.text);
  check('Grafana: datasource proxy query succeeds', proxy.status === 200 && proxy.json?.status === 'success', `HTTP ${proxy.status}`);
  check('Grafana: datasource query returns go-service series', (proxy.json?.data?.result || []).length >= 2, `series=${(proxy.json?.data?.result || []).length}`);

  // Anonymous access to the initial dashboard HTML (used for screenshots).
  const anonPage = await get(`${grafana}/d/highload-rps`, { auth: false });
  save('grafana-anonymous-page.html', anonPage.text);
  summary.grafana.anonymous_page_status = anonPage.status;
}

async function main() {
  await meta();
  await verifyPrometheus();
  await verifyAlertmanager();
  await verifyGrafana();
  summary.finished_at = new Date().toISOString();
  summary.ok = summary.errors.length === 0;
  save('monitoring-summary.json', JSON.stringify(summary, null, 2) + '\n');
  console.log(JSON.stringify({ ok: summary.ok, prometheus: summary.prometheus, alertmanager: summary.alertmanager, grafana: summary.grafana, errors: summary.errors }, null, 2));
  if (!summary.ok) process.exitCode = 1;
}

main().catch((e) => {
  summary.errors.push(String(e?.stack || e));
  save('monitoring-summary.json', JSON.stringify(summary, null, 2) + '\n');
  console.error(e);
  process.exit(1);
});
