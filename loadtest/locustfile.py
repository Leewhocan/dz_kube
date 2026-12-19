"""Locust scenario for the high-load Go telemetry service.

Traffic shape:
  * 90% POST /ingest: synthetic RPS telemetry with a slow sinusoidal drift
    (800-1100 RPS range) and ~2% injected spikes (2.2x-3.2x the current value).
    The spikes are intentional: they validate anomaly detection and the
    HighAnomalyRate (> 5/min) Alertmanager rule during the load test.
  * 10% GET /analyze: read path that returns the rolling average, statistics and
    recent anomalies.

Each user is paced with constant_pacing(0.08), so 150 users target roughly
150 / 0.08 = 1875 requests/s in the ideal case; the measured value depends on
the Locust host and the cluster. Use --users / -u to calibrate.
"""
import math
import random
import time

from locust import HttpUser, constant_pacing, task


class TelemetryUser(HttpUser):
    wait_time = constant_pacing(0.08)
    connection_timeout = 5.0
    network_timeout = 10.0

    def on_start(self):
        self._phase = random.random() * math.tau

    @task(9)
    def ingest(self):
        now = time.time()
        # Slow load wave + per-user phase + Gaussian noise. This keeps the
        # synthetic stream mostly inside 800-1100 RPS so 2 sigma baselines are
        # meaningful.
        base = 950.0 + 120.0 * math.sin(now / 60.0 + self._phase) + random.gauss(0, 8.0)
        base = max(base, 100.0)
        if random.random() < 0.02:
            rps = base * random.uniform(2.2, 3.2)
        else:
            rps = base

        cpu = 40.0 + random.gauss(0, 4.0)
        cpu = min(100.0, max(0.0, cpu))

        self.client.post(
            "/ingest",
            json={"timestamp": now, "cpu": round(cpu, 2), "rps": round(rps, 2)},
            name="POST /ingest",
            timeout=5.0,
        )

    @task(1)
    def analyze(self):
        self.client.get("/analyze", name="GET /analyze", timeout=5.0)
