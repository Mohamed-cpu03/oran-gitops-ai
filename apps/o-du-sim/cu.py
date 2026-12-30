"""o-cu-sim : simulateur d'O-CU. Metriques Prometheus sur :8000/metrics.
Lit le trafic SANS parametre 'pod', pour ne pas etre compte comme un pod O-DU."""
import os, time, requests
from prometheus_client import Gauge, start_http_server

CTRL = os.getenv("TRAFFIC_URL", "http://traffic-ctl:8080/load")
REPLICAS = int(os.getenv("CU_REPLICAS", "1"))

cpu = Gauge("o_cu_cpu_load", "Charge CPU simulee par pod O-CU (0..1)")
lat = Gauge("o_cu_latency_ms", "Latence simulee O-CU (ms)")

if __name__ == "__main__":
    start_http_server(8000)
    print("o-cu-sim demarre", flush=True)
    while True:
        try:
            total = requests.get(CTRL, timeout=2).json()["load"]
            c = min(1.0, 0.5 * total / REPLICAS)
            cpu.set(c)
            lat.set(1 + 5 * c * c)
        except Exception as e:
            print("erreur:", e, flush=True)
        time.sleep(2)
