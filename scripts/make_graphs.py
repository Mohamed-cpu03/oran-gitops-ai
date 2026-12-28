#!/usr/bin/env python3
"""Genere une figure (PNG) a partir de l'historique Prometheus :
latence, nombre de pods et trafic. Utile pour le rapport, les slides et la video.
Usage : python scripts/make_graphs.py --minutes 30 --out docs/figures/boucle.png"""
import argparse
import os
import time
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import requests


def query_range(url, query, start, end, step):
    r = requests.get(f"{url}/api/v1/query_range",
                     params={"query": query, "start": start, "end": end, "step": step},
                     timeout=15).json()
    res = r["data"]["result"]
    if not res:
        return [], []
    vals = res[0]["values"]
    return [datetime.fromtimestamp(float(t)) for t, _ in vals], [float(v) for _, v in vals]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prom", default="http://localhost:9090")
    p.add_argument("--minutes", type=int, default=30, help="duree affichee (minutes)")
    p.add_argument("--step", type=int, default=10, help="pas (secondes)")
    p.add_argument("--intent", type=float, default=10.0, help="intention de latence (ms)")
    p.add_argument("--out", default="docs/figures/boucle_fermee.png")
    a = p.parse_args()

    end = time.time()
    start = end - a.minutes * 60
    lat_t, lat = query_range(a.prom, "avg(o_du_latency_ms)", start, end, a.step)
    pod_t, pods = query_range(a.prom, "avg(o_du_active_pods)", start, end, a.step)
    trf_t, trf = query_range(a.prom, "avg(o_du_traffic_total)", start, end, a.step)
    if not lat:
        raise SystemExit("Aucune donnee : port-forward Prometheus (9090) ouvert ? fenetre assez large ?")

    fig, axes = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True)
    ax = axes[0]
    ax.plot(lat_t, lat, color="#d9480f", lw=2, label="Latence moyenne")
    ax.axhline(a.intent, color="#2b8a3e", ls="--", lw=1.5, label=f"Intention < {a.intent:g} ms")
    ax.set_ylabel("Latence (ms)")
    ax.legend(loc="upper right")
    ax.grid(alpha=.3)

    ax = axes[1]
    ax.step(pod_t, pods, where="post", color="#1c7ed6", lw=2)
    ax.set_ylabel("Pods O-DU actifs")
    ax.set_yticks(range(0, int(max(pods + [1])) + 2))
    ax.grid(alpha=.3)

    ax = axes[2]
    ax.plot(trf_t, trf, color="#862e9c", lw=2)
    ax.set_ylabel("Trafic simulé")
    ax.set_xlabel("Heure")
    ax.grid(alpha=.3)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

    fig.suptitle("Boucle fermée IA → Git → CI/CD → GitOps : latence, réplicas et trafic", fontsize=12)
    fig.tight_layout()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    fig.savefig(a.out, dpi=150)
    print("Figure enregistree :", a.out)


if __name__ == "__main__":
    main()
