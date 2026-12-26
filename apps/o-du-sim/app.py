"""o-du-sim : simulateur d'O-DU. Expose les métriques Prometheus sur :8000/metrics.
Le trafic total vient du contrôleur de trafic (traffic.py). Chaque pod s'y enregistre
(heartbeat) : la charge par pod = trafic total / nombre de pods actifs.
Ainsi, ajouter des réplicas fait VRAIMENT baisser la charge et la latence."""
import os, time, requests
from prometheus_client import Gauge, start_http_server

CTRL = os.getenv("TRAFFIC_URL", "http://traffic-ctl:8080/load")
POD = os.getenv("POD_NAME", "local")

cpu = Gauge("o_du_cpu_load", "Charge CPU simulee par pod (0..1)")
lat = Gauge("o_du_latency_ms", "Latence simulee (ms)")
traffic = Gauge("o_du_traffic_total", "Trafic total offert (unites de capacite d'un pod)")
pods = Gauge("o_du_active_pods", "Nombre de pods O-DU actifs")

def latency_ms(c: float) -> float:
    return 2 + 20 * c * c          # la latence explose a l'approche de la saturation

if __name__ == "__main__":
    start_http_server(8000)
    print("o-du-sim demarre, pod =", POD, flush=True)
    while True:
        try:
            d = requests.get(CTRL, params={"pod": POD}, timeout=2).json()
            total, n = d["load"], d["pods"]
            c = min(1.0, total / n)
            cpu.set(c); lat.set(latency_ms(c)); traffic.set(total); pods.set(n)
        except Exception as e:
            print("erreur:", e, flush=True)
        time.sleep(2)
