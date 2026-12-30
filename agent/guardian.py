#!/usr/bin/env python3
"""Le Gardien : controle independant des propositions de capacite.
Il lit lui-meme les mesures Prometheus (il ne croit pas le texte de la PR), compare avec
intent.yaml et publie le statut GitHub « gardien » (success / failure) sur chaque PR ouverte.
Sans mesures, il refuse (fail-closed). Lancer depuis la racine du depot."""
import argparse, base64, json, re, subprocess, time
import requests, yaml

VALUES = "apps/o-du-sim/helm/values.yaml"
INTENT = "intent/intent.yaml"


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def replicas_at(ref):
    raw = gh("api", f"repos/{{owner}}/{{repo}}/contents/{VALUES}?ref={ref}", "--jq", ".content")
    m = re.search(r"^replicaCount:\s*(\d+)\s*$", base64.b64decode(raw).decode(), re.M)
    return int(m.group(1)) if m else None


def traffic(prom):
    res = requests.get(f"{prom}/api/v1/query", params={"query": "avg(o_du_traffic_total)"},
                       timeout=5).json()["data"]["result"]
    return float(res[0]["value"][1]) if res else None


def needed_pods(total, it):
    for n in range(it["min_replicas"], it["max_replicas"] + 1):
        c = total / n
        if 2 + 20 * min(1.0, c) ** 2 <= 0.8 * it["max_latency_ms"] and c <= it["max_cpu_load"]:
            return n
    return it["max_replicas"]


def judge(current, new, total, it):
    """Retourne (accepte, raison)."""
    if new is None:
        return False, "replicaCount illisible"
    if new == current:
        return True, "Aucun changement de capacite"
    if total is None:
        return False, "Aucune mesure : refus par prudence"
    need = needed_pods(total, it)
    seen = f"trafic {total:.1f}, besoin {need} pod(s)"
    if not it["min_replicas"] <= new <= it["max_replicas"]:
        return False, f"{new} pods hors bornes ({seen})"
    if abs(new - current) > it["max_step"]:
        return False, f"Saut {current}->{new} trop grand ({seen})"
    if new > current and new > need:
        return False, f"{new} pods inutiles : {seen}"
    if new < current and new < need:
        return False, f"{new} pods insuffisants : {seen}"
    return True, f"{current}->{new} coherent : {seen}"


def review(prom):
    prs = json.loads(gh("pr", "list", "--state", "open", "--json", "number,headRefName,headRefOid"))
    for pr in prs:
        sha, branch, num = pr["headRefOid"], pr["headRefName"], str(pr["number"])
        done = json.loads(gh("api", f"repos/{{owner}}/{{repo}}/commits/{sha}/statuses"))
        if any(s["context"] == "gardien" for s in done):
            continue
        it = yaml.safe_load(open(INTENT))["intent"]
        try:
            total = traffic(prom)
        except Exception:
            total = None
        ok, why = judge(replicas_at("main"), replicas_at(sha), total, it)
        gh("api", f"repos/{{owner}}/{{repo}}/statuses/{sha}", "-f", "context=gardien",
           "-f", f"state={'success' if ok else 'failure'}", "-f", f"description={why[:140]}")
        print(f"PR #{num} : {'ACCEPTEE' if ok else 'REFUSEE'} - {why}", flush=True)
        if not ok and branch.startswith("ai/"):
            gh("pr", "close", num, "--comment", f"Gardien : proposition refusee. {why}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prom", default="http://localhost:9090")
    p.add_argument("--interval", type=int, default=5)
    a = p.parse_args()
    print("Gardien actif. Ctrl+C pour arreter.", flush=True)
    while True:
        try:
            review(a.prom)
        except Exception as e:
            print("ERREUR:", e, flush=True)
        time.sleep(a.interval)
