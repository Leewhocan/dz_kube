#!/usr/bin/env python3
"""Draw the architecture scheme used as Figure 1 in the GOST report."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1500, 930
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
FONT_DIR = Path("C:/Windows/Fonts")
regular = FONT_DIR / "arial.ttf"
bold = FONT_DIR / "arialbd.ttf"


def font(path, size):
    return ImageFont.truetype(str(path), size)


def draw_box(x, y, w, h, title, lines, fill="#F5F7FA", outline="#1F2937"):
    d.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=fill, outline=outline, width=3)
    title_font = font(bold, 32)
    body_font = font(regular, 24)
    tb = d.textbbox((0, 0), title, font=title_font)
    tw = tb[2] - tb[0]
    cy = y + 18
    d.text((x + (w - tw) / 2, cy), title, font=title_font, fill="#111827")
    cy += 48
    for line in lines:
        bb = d.textbbox((0, 0), line, font=body_font)
        lw = bb[2] - bb[0]
        d.text((x + (w - lw) / 2, cy), line, font=body_font, fill="#1F2937")
        cy += 32


def arrow(points, width=4, color="#0E6B75", head=18, label=None, label_pos=None, label_size=21, label_color="#374151"):
    for i in range(len(points) - 1):
        d.line([points[i], points[i + 1]], fill=color, width=width)
    x1, y1 = points[-2]
    x2, y2 = points[-1]
    ang = math.atan2(y2 - y1, x2 - x1)
    bx = x2 - head * math.cos(ang)
    by = y2 - head * math.sin(ang)
    left = (bx - head * 0.55 * math.sin(ang), by + head * 0.55 * math.cos(ang))
    right = (bx + head * 0.55 * math.sin(ang), by - head * 0.55 * math.cos(ang))
    d.polygon([(x2, y2), left, right], fill=color)
    if label and label_pos:
        d.text(label_pos, label, font=font(regular, label_size), fill=label_color)


# Boxes
draw_box(20, 85, 250, 185, "Locust", ["1 master + 2 worker", "150 пользователей", "5 минут"])
draw_box(315, 85, 300, 185, "NGINX Ingress", ["NodePort 30080", "/ingest · /analyze", "/metrics · /healthz"])
draw_box(665, 65, 360, 230, "go-service", ["Service :80", "Deployment 2–5 pod'ов", "HPA: CPU 70 %", "горутины + каналы"])
draw_box(1095, 85, 280, 185, "Prometheus", ["scrape /metrics", "каждые 5 с"])
draw_box(665, 470, 360, 185, "Redis", ["bitnami/redis (Helm)", "кэш 50 событий", "TTL 1 ч"])
draw_box(1095, 400, 280, 170, "Alertmanager", ["HighAnomalyRate", "> 5 / мин"])
draw_box(870, 700, 310, 185, "Grafana", ["3 дашборда", "RPS · latency", "аномалии"])

# Arrows (data flow and monitoring)
arrow([(270, 178), (315, 178)])
arrow([(615, 178), (665, 178)])
arrow([(1025, 178), (1095, 178)])
arrow([(845, 295), (845, 470)], label="кэш (асинхронно)", label_pos=(860, 350))
arrow([(1235, 270), (1235, 400)], label="алерты", label_pos=(1250, 315))
# Grafana pulls from Prometheus: arrow goes Grafana -> Prometheus around the right side.
arrow([(1180, 792), (1445, 792), (1445, 178), (1375, 178)], color="#4B5563",
      label="PromQL", label_pos=(1290, 650), label_color="#374151")

img.save(OUT / "architecture.png")
print("Wrote", OUT / "architecture.png")
