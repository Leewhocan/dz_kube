#!/usr/bin/env python3
"""Generate the three provisioned Grafana dashboards and the ConfigMap YAML.

Run from the repository root:
    python scripts/generate_dashboards.py

The dashboards deliberately use only metrics exported by go-service and ALERTS
from Prometheus, so no kube-state-metrics dependency is required.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH_DIR = ROOT / "deploy" / "monitoring" / "dashboards"
DATASOURCE_FILE = ROOT / "deploy" / "monitoring" / "datasource.yaml"
CONFIGMAP_FILE = ROOT / "deploy" / "k8s" / "monitoring-configmaps.yaml"
DS = {"type": "prometheus", "uid": "prometheus"}

CUSTOM_LINE = {
    "axisCenteredZero": False,
    "axisColorMode": "text",
    "axisLabel": "",
    "axisPlacement": "auto",
    "barAlignment": 0,
    "drawStyle": "line",
    "fillOpacity": 10,
    "gradientMode": "none",
    "hideFrom": {"legend": False, "tooltip": False, "viz": False},
    "lineInterpolation": "linear",
    "lineWidth": 2,
    "pointSize": 5,
    "scaleDistribution": {"type": "linear"},
    "showPoints": "never",
    "spanNulls": False,
    "stacking": {"group": "A", "mode": "none"},
    "thresholdsStyle": {"mode": "off"},
}


def steps(*values):
    """values: (value_or_None, color) pairs in ascending order."""
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in values]}


def targets(pairs, instant=False):
    return [
        {
            "datasource": DS,
            "editorMode": "code",
            "expr": expr,
            "instant": instant,
            "legendFormat": legend,
            "range": not instant,
            "refId": chr(ord("A") + i),
        }
        for i, (expr, legend) in enumerate(pairs)
    ]


def timeseries(pid, title, x, y, w, h, pairs, unit="short", threshold=None, description=""):
    steps_cfg = threshold or steps((None, "green"))
    panel = {
        "datasource": DS,
        "description": description,
        "fieldConfig": {
            "defaults": {
                "color": {"mode": "palette-classic"},
                "custom": CUSTOM_LINE,
                "mappings": [],
                "thresholds": steps_cfg,
                "unit": unit,
            },
            "overrides": [],
        },
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": pid,
        "options": {
            "legend": {
                "calcs": ["lastNotNull", "max"],
                "displayMode": "table",
                "placement": "bottom",
                "showLegend": True,
            },
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
        "targets": targets(pairs),
        "title": title,
        "type": "timeseries",
    }
    return panel


def stat(pid, title, x, y, w, h, expr, unit="short", threshold=None, mappings=None, description="", graph="area"):
    steps_cfg = threshold or steps((None, "green"))
    return {
        "datasource": DS,
        "description": description,
        "fieldConfig": {
            "defaults": {
                "color": {"mode": "thresholds"},
                "mappings": mappings or [],
                "thresholds": steps_cfg,
                "unit": unit,
            },
            "overrides": [],
        },
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": pid,
        "options": {
            "colorMode": "value",
            "graphMode": graph,
            "justifyMode": "auto",
            "orientation": "auto",
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "textMode": "auto",
            "wideLayout": True,
        },
        "targets": targets([(expr, "")], instant=True),
        "title": title,
        "type": "stat",
    }


def dashboard(uid, title, description, panels):
    return {
        "annotations": {"list": []},
        "description": description,
        "editable": True,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 1,
        "id": None,
        "links": [],
        "liveNow": False,
        "panels": panels,
        "refresh": "5s",
        "schemaVersion": 39,
        "tags": ["highload", "go-service", "loadtest"],
        "templating": {"list": []},
        "time": {"from": "now-15m", "to": "now"},
        "timepicker": {},
        "timezone": "browser",
        "title": title,
        "uid": uid,
        "version": 1,
        "weekStart": "",
    }


def rps_dashboard():
    p = []
    p.append(stat(1, "Running replicas (scraped)", 0, 0, 6, 6,
                  'count(up{job="go-service"} == 1) or vector(0)',
                  threshold=steps((None, "red"), (2, "green")),
                  description="Number of go-service pods with a successful Prometheus scrape. During the load test this grows from 2 to 5."))
    p.append(stat(2, "Total RPS (1m avg)", 6, 0, 6, 6,
                  'sum(rate(http_requests_total[1m])) or vector(0)', unit="reqps",
                  description="All HTTP routes, 1-minute rate."))
    p.append(stat(3, "Ingest events / min", 12, 0, 6, 6,
                  'sum(rate(ingest_events_total[1m])) * 60 or vector(0)',
                  description="Events processed by the analytics worker per minute."))
    p.append(stat(4, "HTTP 5xx / min", 18, 0, 6, 6,
                  'sum(rate(http_requests_total{status=~"5.."}[1m])) * 60 or vector(0)',
                  threshold=steps((None, "green"), (0.001, "red")),
                  description="Server errors per minute. Should stay at zero."))
    p.append(timeseries(5, "RPS: ingest, analyze and per-pod ingest", 0, 6, 14, 9, [
        ('sum(rate(http_requests_total{route="/ingest"}[1m]))', "ingest total"),
        ('sum(rate(http_requests_total{route="/analyze"}[1m]))', "analyze total"),
        ('sum by (pod) (rate(http_requests_total{route="/ingest"}[1m]))', "ingest {{pod}}"),
    ], unit="reqps"))
    p.append(timeseries(6, "Rolling average RPS per pod", 14, 6, 10, 9, [
        ('rolling_avg', "{{pod}}"),
    ], unit="reqps", description="Gauge computed over the 50-event window inside each replica."))
    p.append(timeseries(7, "Request rate by route and status", 0, 15, 14, 8, [
        ('sum by (route, status) (rate(http_requests_total[1m]))', "{{route}} {{status}}"),
    ], unit="reqps"))
    p.append(timeseries(8, "Current RPS (last ingested, per pod)", 14, 15, 10, 8, [
        ('current_rps', "{{pod}}"),
    ], unit="reqps"))
    return dashboard("highload-rps", "Highload Go - RPS & Replicas",
                     "Ingest/analyze throughput, rolling average, replica count and error rate.", p)


def latency_dashboard():
    p = []
    p.append(stat(1, "p95 latency (all routes, 1m)", 0, 0, 6, 6,
                  'histogram_quantile(0.95, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000',
                  unit="ms", threshold=steps((None, "green"), (50, "orange"), (100, "red")),
                  description="Target: p95 < 50 ms (assignment acceptance criterion)."))
    p.append(stat(2, "p99 latency (all routes, 1m)", 6, 0, 6, 6,
                  'histogram_quantile(0.99, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000',
                  unit="ms", threshold=steps((None, "green"), (100, "orange"), (250, "red"))))
    p.append(stat(3, "p50 latency (all routes, 1m)", 12, 0, 6, 6,
                  'histogram_quantile(0.50, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000',
                  unit="ms", threshold=steps((None, "green"), (20, "orange"), (50, "red"))))
    p.append(stat(4, "Ingest p95 (1m)", 18, 0, 6, 6,
                  'histogram_quantile(0.95, sum(rate(request_duration_seconds_bucket{route="/ingest"}[1m])) by (le)) * 1000',
                  unit="ms", threshold=steps((None, "green"), (50, "orange"), (100, "red"))))
    p.append(timeseries(5, "Latency percentiles (all routes)", 0, 6, 12, 9, [
        ('histogram_quantile(0.50, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000', "p50"),
        ('histogram_quantile(0.95, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000', "p95"),
        ('histogram_quantile(0.99, sum(rate(request_duration_seconds_bucket[1m])) by (le)) * 1000', "p99"),
    ], unit="ms", threshold=steps((None, "green"), (50, "orange"), (100, "red"))))
    p.append(timeseries(6, "Ingest p95 by pod", 12, 6, 12, 9, [
        ('histogram_quantile(0.95, sum by (pod, le) (rate(request_duration_seconds_bucket{route="/ingest"}[1m]))) * 1000', "ingest p95 {{pod}}"),
    ], unit="ms"))
    p.append(timeseries(7, "Analyze p95 by pod", 0, 15, 12, 8, [
        ('histogram_quantile(0.95, sum by (pod, le) (rate(request_duration_seconds_bucket{route="/analyze"}[1m]))) * 1000', "analyze p95 {{pod}}"),
    ], unit="ms"))
    p.append(timeseries(8, "Mean request latency", 12, 15, 12, 8, [
        ('sum(rate(request_duration_seconds_sum[1m])) / sum(rate(request_duration_seconds_count[1m])) * 1000', "mean"),
    ], unit="ms"))
    return dashboard("highload-latency", "Highload Go - Latency",
                     "p50/p95/p99 from the request_duration_seconds histogram, overall and per route/pod.", p)


def anomalies_dashboard():
    firing_map = [
        {"type": "value", "options": {
            "0": {"text": "OK", "color": "green", "index": 0},
            "1": {"text": "FIRING", "color": "red", "index": 1},
        }},
    ]
    p = []
    p.append(stat(1, "Anomalies per minute (1m avg)", 0, 0, 6, 6,
                  'sum(rate(anomalies_total[1m])) * 60 or vector(0)',
                  threshold=steps((None, "green"), (5, "orange"), (10, "red")),
                  description="Alertmanager rule HighAnomalyRate fires when this value exceeds 5/min for 30 seconds."))
    p.append(stat(2, "HighAnomalyRate alert", 6, 0, 6, 6,
                  'sum(ALERTS{alertname="HighAnomalyRate", alertstate="firing"}) or vector(0)',
                  threshold=steps((None, "green"), (1, "red")), mappings=firing_map,
                  description="1 means the Alertmanager alert is firing."))
    p.append(stat(3, "Window anomaly rate (avg over pods)", 12, 0, 6, 6,
                  'avg(anomaly_rate) * 100 or vector(0)', unit="percent",
                  threshold=steps((None, "green"), (5, "orange"), (10, "red")),
                  description="Share of anomalous samples in the 50-event window, averaged across pods."))
    p.append(stat(4, "Total anomalies", 18, 0, 6, 6,
                  'sum(anomalies_total) or vector(0)',
                  description="Lifetime counter across go-service pods."))
    p.append(timeseries(5, "Anomalies per minute: total and per pod", 0, 6, 14, 9, [
        ('sum(rate(anomalies_total[1m])) * 60', "total per minute"),
        ('sum by (pod) (rate(anomalies_total[1m])) * 60', "{{pod}}"),
    ], unit="short", threshold=steps((None, "green"), (5, "orange"), (10, "red")),
        description="The horizontal threshold is 5 anomalies/minute."))
    p.append(timeseries(6, "Window anomaly rate by pod", 14, 6, 10, 9, [
        ('max by (pod) (anomaly_rate) * 100', "{{pod}}"),
    ], unit="percent", description="Fraction of the current 50-event window classified as anomalous."))
    p.append(timeseries(7, "Current RPS vs rolling average (avg over pods)", 0, 15, 14, 8, [
        ('avg(rolling_avg)', "rolling avg"),
        ('avg(current_rps)', "current RPS"),
    ], unit="reqps"))
    p.append(timeseries(8, "Alert state", 14, 15, 10, 8, [
        ('ALERTS{alertname="HighAnomalyRate"}', "{{alertstate}}"),
    ], threshold=steps((None, "green"), (1, "red"))))
    return dashboard("highload-anomalies", "Highload Go - Anomalies & Alerts",
                     "Z-score anomaly throughput, window anomaly rate, forecast vs current RPS and alert state.", p)


DATASOURCE_YAML = """apiVersion: 1
datasources:
  - name: Prometheus
    uid: prometheus
    type: prometheus
    access: proxy
    url: http://prometheus-server.monitoring.svc.cluster.local
    isDefault: true
    editable: false
    jsonData:
      timeInterval: 5s
      httpMethod: POST
"""


def indent_block(text: str, spaces: int = 4) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else "" for line in text.rstrip("\n").splitlines())


def main() -> None:
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    CONFIGMAP_FILE.parent.mkdir(parents=True, exist_ok=True)

    dashboards = {
        "rps.json": rps_dashboard(),
        "latency.json": latency_dashboard(),
        "anomalies.json": anomalies_dashboard(),
    }
    for filename, content in dashboards.items():
        (DASH_DIR / filename).write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    DATASOURCE_FILE.write_text(DATASOURCE_YAML, encoding="utf-8")

    docs = []
    docs.append("""apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-datasource
  namespace: monitoring
  labels:
    grafana_datasource: "1"
data:
  datasource.yaml: |-
""" + indent_block(DATASOURCE_YAML, 4))

    dash_data = []
    for filename in sorted(dashboards):
        text = (DASH_DIR / filename).read_text(encoding="utf-8")
        dash_data.append(f"  {filename}: |-\n" + indent_block(text, 4))
    docs.append("""apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-dashboards
  namespace: monitoring
  labels:
    grafana_dashboard: "1"
data:
""" + "\n".join(dash_data))

    CONFIGMAP_FILE.write_text("\n---\n".join(doc.rstrip("\n") for doc in docs) + "\n", encoding="utf-8")
    print("Wrote:", ", ".join(str(DASH_DIR / f) for f in dashboards))
    print("Wrote:", DATASOURCE_FILE)
    print("Wrote:", CONFIGMAP_FILE)


if __name__ == "__main__":
    main()
