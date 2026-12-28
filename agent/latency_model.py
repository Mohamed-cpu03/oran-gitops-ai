"""Modele de latence APPRIS (scikit-learn) a partir de l'historique Prometheus.
Regression polynomiale de degre 2 : latence = a + b*cpu + c*cpu^2.
L'agent s'en sert a la place de la formule fixe ; si les donnees sont insuffisantes ou
si le modele est peu fiable, il garde le modele par defaut (garde-fou)."""
import time
import requests


def _series(url, query, start, end, step):
    r = requests.get(f"{url}/api/v1/query_range",
                     params={"query": query, "start": start, "end": end, "step": step},
                     timeout=15).json()
    res = r["data"]["result"]
    return {float(t): float(v) for t, v in res[0]["values"]} if res else {}


def fit_from_prometheus(url, minutes=60, step=10, min_points=20, min_span=0.3, min_r2=0.9):
    """Retourne (modele, infos) ou (None, message). modele(cpu) -> latence en ms."""
    from sklearn.linear_model import LinearRegression
    from sklearn.preprocessing import PolynomialFeatures
    import numpy as np

    end = time.time()
    start = end - minutes * 60
    cpu = _series(url, "avg(o_du_cpu_load)", start, end, step)
    lat = _series(url, "avg(o_du_latency_ms)", start, end, step)
    ts = sorted(set(cpu) & set(lat))
    if len(ts) < min_points:
        return None, f"pas assez de points ({len(ts)} < {min_points})"
    X = np.array([[cpu[t]] for t in ts])
    y = np.array([lat[t] for t in ts])
    span = float(X.max() - X.min())
    if span < min_span:
        return None, f"plage de charge trop etroite ({span:.2f} < {min_span})"
    poly = PolynomialFeatures(degree=2, include_bias=False)
    reg = LinearRegression().fit(poly.fit_transform(X), y)
    r2 = float(reg.score(poly.transform(X), y))
    a = float(reg.intercept_)
    b, c = (float(v) for v in reg.coef_)

    def model(cpu_load):
        x = min(1.0, max(0.0, cpu_load))
        return a + b * x + c * x * x

    if r2 < min_r2:
        return None, f"modele peu fiable (R2={r2:.3f} < {min_r2})"
    if model(1.0) <= model(0.1):
        return None, "modele non monotone (latence non croissante avec la charge)"
    return model, {"a": a, "b": b, "c": c, "r2": r2, "n": len(ts)}
