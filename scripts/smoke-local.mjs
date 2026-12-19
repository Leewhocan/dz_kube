#!/usr/bin/env node
// Smoke test for the go-service HTTP API. Works against a local binary or an
// Ingress/port-forward endpoint:
//
//   node scripts/smoke-local.mjs --base http://127.0.0.1:18080 --out evidence/go
//
// The script stores raw responses (JSON/text) under --out and fails if any
// functional assertion fails. No third-party Node modules are required.
import fs from 'node:fs';
import path from 'node:path';

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const base = arg('base', 'http://127.0.0.1:18080').replace(/\/$/, '');
const outDir = arg('out', 'evidence/go');
fs.mkdirSync(outDir, { recursive: true });

const summary = {
  base,
  started_at: new Date().toISOString(),
  checks: [],
  requests: { baseline: 30, baseline_ok: 0, spike_status: null, analyze_status: null, health_status: null, metrics_status: null },
  latencies_ms_ingest: [],
  spike_response: null,
  analyze: null,
  health: null,
  errors: [],
};

function check(name, condition, detail = '') {
  summary.checks.push({ name, ok: Boolean(condition), detail });
  if (!condition) summary.errors.push(`${name}${detail ? ': ' + detail : ''}`);
}

async function waitForHealth(timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`${base}/healthz`, { signal: AbortSignal.timeout(2000) });
      if (r.ok) return r;
      lastError = new Error(`healthz HTTP ${r.status}`);
    } catch (e) {
      lastError = e;
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw lastError || new Error('healthz timeout');
}

async function timedPost(payload) {
  const started = performance.now();
  const r = await fetch(`${base}/ingest`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(5000),
  });
  const text = await r.text();
  return { status: r.status, text, ms: performance.now() - started };
}

async function main() {
  await waitForHealth();

  // 30 baseline samples alternating 1000/1020 RPS -> mean ~1010 and z of 3500 >> 2.
  const baselineRungs = [];
  for (let i = 0; i < 30; i++) {
    const rps = i % 2 === 0 ? 1000 : 1020;
    const payload = { timestamp: Math.floor(Date.now() / 1000), cpu: 40 + (i % 3), rps };
    const res = await timedPost(payload);
    summary.latencies_ms_ingest.push(Number(res.ms.toFixed(3)));
    baselineRungs.push({ i, rps, status: res.status });
    if (res.status === 200) {
      summary.requests.baseline_ok++;
    } else {
      summary.errors.push(`baseline ingest ${i} failed with HTTP ${res.status}: ${res.text.slice(0, 300)}`);
      break;
    }
  }
  fs.writeFileSync(path.join(outDir, 'ingest-baseline.json'), JSON.stringify(baselineRungs, null, 2) + '\n');

  const spike = await timedPost({ timestamp: Math.floor(Date.now() / 1000), cpu: 91, rps: 3500 });
  summary.requests.spike_status = spike.status;
  summary.latencies_ms_ingest.push(Number(spike.ms.toFixed(3)));
  fs.writeFileSync(path.join(outDir, 'ingest-spike.json'), spike.text);
  try {
    summary.spike_response = JSON.parse(spike.text);
  } catch {
    summary.spike_response = null;
  }
  check('baseline ingest 30/30 accepted', summary.requests.baseline_ok === 30, `${summary.requests.baseline_ok}/30`);
  check('spike ingest HTTP 200', spike.status === 200, `HTTP ${spike.status}`);
  check('spike classified as anomaly', summary.spike_response?.anomaly === true, `anomaly=${summary.spike_response?.anomaly}`);
  check('spike z-score > 2', Number(summary.spike_response?.z_score) > 2, `z=${summary.spike_response?.z_score}`);

  const analyzeRes = await fetch(`${base}/analyze`, { signal: AbortSignal.timeout(5000) });
  summary.requests.analyze_status = analyzeRes.status;
  const analyzeText = await analyzeRes.text();
  fs.writeFileSync(path.join(outDir, 'analyze.json'), analyzeText);
  try {
    summary.analyze = JSON.parse(analyzeText);
  } catch {
    summary.analyze = null;
  }
  check('GET /analyze HTTP 200', analyzeRes.status === 200, `HTTP ${analyzeRes.status}`);
  check('window has 31 samples', summary.analyze?.samples === 31, `samples=${summary.analyze?.samples}`);
  check('analyze reports rolling average', Number(summary.analyze?.rolling_avg) > 0, `rolling_avg=${summary.analyze?.rolling_avg}`);
  check('analyze reports at least one anomaly', Number(summary.analyze?.total_anomalies) >= 1, `total_anomalies=${summary.analyze?.total_anomalies}`);
  check('recent anomalies are present', Array.isArray(summary.analyze?.recent_anomalies) && summary.analyze.recent_anomalies.length > 0);

  const healthRes = await fetch(`${base}/healthz`, { signal: AbortSignal.timeout(5000) });
  summary.requests.health_status = healthRes.status;
  const healthText = await healthRes.text();
  fs.writeFileSync(path.join(outDir, 'healthz.json'), healthText);
  try {
    summary.health = JSON.parse(healthText);
  } catch {
    summary.health = null;
  }
  check('GET /healthz HTTP 200', healthRes.status === 200, `HTTP ${healthRes.status}`);
  check('health status is ok or degraded', ['ok', 'degraded'].includes(summary.health?.status), `status=${summary.health?.status}`);

  const metricsRes = await fetch(`${base}/metrics`, { signal: AbortSignal.timeout(5000) });
  summary.requests.metrics_status = metricsRes.status;
  const metricsText = await metricsRes.text();
  fs.writeFileSync(path.join(outDir, 'metrics.txt'), metricsText);
  for (const name of [
    'http_requests_total',
    'request_duration_seconds_bucket',
    'anomalies_total',
    'anomaly_rate',
    'current_rps',
    'rolling_avg',
  ]) {
    check(`metric ${name} exported`, metricsText.includes(name));
  }

  summary.finished_at = new Date().toISOString();
  summary.ok = summary.errors.length === 0;
  fs.writeFileSync(path.join(outDir, 'smoke-summary.json'), JSON.stringify(summary, null, 2) + '\n');
  console.log(JSON.stringify({
    ok: summary.ok,
    base,
    baseline_ok: summary.requests.baseline_ok,
    spike_status: summary.requests.spike_status,
    anomaly: summary.spike_response?.anomaly,
    z_score: summary.spike_response?.z_score,
    samples: summary.analyze?.samples,
    rolling_avg: summary.analyze?.rolling_avg,
    total_anomalies: summary.analyze?.total_anomalies,
    health: summary.health?.status,
    cache: summary.health?.cache,
    avg_ingest_ms: Number((summary.latencies_ms_ingest.reduce((a, b) => a + b, 0) / summary.latencies_ms_ingest.length).toFixed(3)),
    errors: summary.errors,
  }, null, 2));
  if (!summary.ok) process.exitCode = 1;
}

main().catch((e) => {
  summary.errors.push(String(e?.stack || e));
  try {
    fs.writeFileSync(path.join(outDir, 'smoke-summary.json'), JSON.stringify(summary, null, 2) + '\n');
  } catch {}
  console.error(e);
  process.exit(1);
});
