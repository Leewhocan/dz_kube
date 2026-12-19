#!/usr/bin/env node
// Basic ingress smoke test (routes + cache health). Works when multiple replicas
// are behind the Service, so it does not assert per-pod window/sample counts.
// Full single-pod anomaly smoke is scripts/smoke-local.mjs via kubectl port-forward.
//
//   node scripts/smoke-ingress.mjs --base http://localhost:8080 --out evidence/k8s
import fs from 'node:fs';
import path from 'node:path';

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
const base = arg('base', 'http://localhost:8080').replace(/\/$/, '');
const outDir = arg('out', 'evidence/k8s');
fs.mkdirSync(outDir, { recursive: true });

const summary = { base, started_at: new Date().toISOString(), checks: [], errors: [], statuses: {} };
function check(name, ok, detail = '') {
  summary.checks.push({ name, ok: Boolean(ok), detail });
  if (!ok) summary.errors.push(`${name}${detail ? ': ' + detail : ''}`);
}
async function req(method, route, body) {
  const started = performance.now();
  const r = await fetch(base + route, {
    method,
    headers: body ? { 'content-type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(5000),
  });
  const text = await r.text();
  return { status: r.status, text, ms: performance.now() - started };
}
async function waitForHealth(timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  let last = '';
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`${base}/healthz`, { signal: AbortSignal.timeout(2000) });
      if (r.ok) return r;
      last = `HTTP ${r.status}`;
    } catch (e) {
      last = e.message;
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error(`healthz timeout: ${last}`);
}

async function main() {
  await waitForHealth();

  const health = await req('GET', '/healthz');
  summary.statuses.healthz = health.status;
  fs.writeFileSync(path.join(outDir, 'ingress-healthz.json'), health.text);
  let healthJson = {};
  try { healthJson = JSON.parse(health.text); } catch {}
  check('GET /healthz -> 200', health.status === 200, `HTTP ${health.status}`);
  check('health status ok/degraded', ['ok', 'degraded'].includes(healthJson.status), `status=${healthJson.status}`);

  const ingest = await req('POST', '/ingest', { timestamp: Math.floor(Date.now() / 1000), cpu: 42, rps: 1000 });
  summary.statuses.ingest = ingest.status;
  fs.writeFileSync(path.join(outDir, 'ingress-ingest.json'), ingest.text);
  check('POST /ingest -> 200', ingest.status === 200, `HTTP ${ingest.status}`);
  check('POST /ingest status=accepted', ingest.text.includes('"status":"accepted"'), ingest.text.slice(0, 120));

  const analyze = await req('GET', '/analyze');
  summary.statuses.analyze = analyze.status;
  fs.writeFileSync(path.join(outDir, 'ingress-analyze.json'), analyze.text);
  let analyzeJson = {};
  try { analyzeJson = JSON.parse(analyze.text); } catch {}
  check('GET /analyze -> 200', analyze.status === 200, `HTTP ${analyze.status}`);
  check('GET /analyze has rolling_avg', Number.isFinite(analyzeJson.rolling_avg), `rolling_avg=${analyzeJson.rolling_avg}`);
  check('GET /analyze has recent_anomalies', Array.isArray(analyzeJson.recent_anomalies));
  check('GET /analyze reports cache', Boolean(analyzeJson.cache), JSON.stringify(analyzeJson.cache || {}));

  const metrics = await req('GET', '/metrics');
  summary.statuses.metrics = metrics.status;
  fs.writeFileSync(path.join(outDir, 'ingress-metrics.txt'), metrics.text);
  check('GET /metrics -> 200', metrics.status === 200, `HTTP ${metrics.status}`);
  check('GET /metrics contains http_requests_total', metrics.text.includes('http_requests_total'));

  const ready = await req('GET', '/readyz');
  summary.statuses.readyz = ready.status;
  check('GET /readyz -> 200', ready.status === 200, `HTTP ${ready.status}`);

  summary.finished_at = new Date().toISOString();
  summary.ok = summary.errors.length === 0;
  summary.cache = analyzeJson.cache || null;
  summary.health = healthJson;
  summary.latency_ms = { healthz: Number(health.ms.toFixed(3)), ingest: Number(ingest.ms.toFixed(3)), analyze: Number(analyze.ms.toFixed(3)), metrics: Number(metrics.ms.toFixed(3)) };
  fs.writeFileSync(path.join(outDir, 'ingress-smoke-summary.json'), JSON.stringify(summary, null, 2) + '\n');
  console.log(JSON.stringify({
    ok: summary.ok,
    base,
    statuses: summary.statuses,
    cache: summary.cache,
    health: summary.health?.status,
    latency_ms: summary.latency_ms,
    errors: summary.errors,
  }, null, 2));
  if (!summary.ok) process.exitCode = 1;
}

main().catch((e) => {
  summary.errors.push(String(e?.stack || e));
  fs.writeFileSync(path.join(outDir, 'ingress-smoke-summary.json'), JSON.stringify(summary, null, 2) + '\n');
  console.error(e);
  process.exit(1);
});
