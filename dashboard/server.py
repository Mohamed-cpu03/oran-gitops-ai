#!/usr/bin/env python3
"""Tableau de bord du stade. Lancer depuis la racine du depot : python dashboard/server.py
Ecoute seulement sur 127.0.0.1:8050."""
import argparse, base64, json, pathlib, re, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests

VALUES = "apps/o-du-sim/helm/values.yaml"
PAGE = pathlib.Path(__file__).with_name("index.html")
cache = {"t": 0, "prs": []}
args = None


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return r.stdout


def metric(q):
    try:
        res = requests.get(f"{args.prom}/api/v1/query", params={"query": q}, timeout=3).json()
        return float(res["data"]["result"][0]["value"][1])
    except Exception:
        return None


def pull_requests():
    if time.time() - cache["t"] > 6:
        cache["t"] = time.time()
        try:
            raw = json.loads(run(["gh", "pr", "list", "--state", "all", "--limit", "5", "--json",
                                  "number,title,state,statusCheckRollup"]))
            out = []
            for p in sorted(raw, key=lambda x: -x["number"]):
                checks = {}
                for c in p["statusCheckRollup"] or []:
                    name = c.get("name") or c.get("context")
                    res = (c.get("conclusion") or c.get("state") or "PENDING").upper()
                    checks[name] = {"result": res, "why": c.get("description", "")}
                out.append({"number": p["number"], "title": p["title"], "state": p["state"],
                            "checks": checks})
            cache["prs"] = out
        except Exception as e:
            print("gh:", e)
    return cache["prs"]


BASE = "repos/{owner}/{repo}"


def read_main():
    sha = run(["gh", "api", f"{BASE}/git/ref/heads/main", "--jq", ".object.sha"]).strip()
    f = json.loads(run(["gh", "api", f"{BASE}/contents/{VALUES}?ref={sha}"]))
    text = base64.b64decode(f["content"]).decode()
    return sha, f["sha"], text, int(re.search(r"^replicaCount:\s*(\d+)", text, re.M).group(1))


def propose(new, kind, title, body):
    """PR directe par l'API GitHub : ne touche pas au dossier utilise par l'agent."""
    sha, blob, text, current = read_main()
    text = re.sub(r"^replicaCount:.*$", f"replicaCount: {new}", text, flags=re.M)
    branch = f"ai/{kind}-{int(time.time())}"
    run(["gh", "api", f"{BASE}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={sha}"])
    run(["gh", "api", "-X", "PUT", f"{BASE}/contents/{VALUES}", "-f", f"branch={branch}",
         "-f", f"sha={blob}", "-f", f"message={kind}: replicaCount {current} -> {new}",
         "-f", "content=" + base64.b64encode(text.encode()).decode()])
    run(["gh", "pr", "create", "--base", "main", "--head", branch,
         "--title", f"{title} replicaCount {current} -> {new}", "--body", body])
    return branch


def trick():
    current = read_main()[3]
    if current > 3:
        raise RuntimeError("Attendez le retour a 3 pods ou moins.")
    propose(current + 2, "trick", "[IA TROMPEE]", "Demonstration : proposition volontairement fausse.")
    return "Proposition fausse envoyee : regardez le Gardien."


def crazy():
    propose(50, "crazy", "[IA DEFAILLANTE]", "Demonstration : 50 pods demandes.")
    return "50 pods demandes : la CI et le Gardien doivent refuser."


def merge_when_green(branch):
    for _ in range(36):
        time.sleep(5)
        try:
            d = json.loads(run(["gh", "pr", "view", branch, "--json", "state,statusCheckRollup"]))
            res = {(c.get("name") or c.get("context")): (c.get("conclusion") or c.get("state") or "").upper()
                   for c in d["statusCheckRollup"] or []}
            if d["state"] != "OPEN" or "FAILURE" in res.values():
                return
            if res.get("validate") == "SUCCESS" and res.get("gardien") == "SUCCESS":
                run(["gh", "pr", "merge", branch, "--squash"])
                return
        except Exception as e:
            print("fusion:", e)


def undo():
    """Retour a la valeur d'avant la derniere decision de l'agent, par une nouvelle PR."""
    prs = json.loads(run(["gh", "pr", "list", "--state", "merged", "--limit", "30",
                          "--json", "number,title"]))
    current = read_main()[3]
    for p in sorted(prs, key=lambda x: -x["number"]):
        m = re.match(r"\[AI\] replicaCount (\d+) -> (\d+)", p["title"])
        if m:
            old, new = int(m.group(1)), int(m.group(2))
            if new != current:
                raise RuntimeError("La derniere decision de l'agent n'est plus en place.")
            branch = propose(old, "undo", "[RETOUR]", f"Annule la decision de la PR #{p['number']}.")
            threading.Thread(target=merge_when_green, args=(branch,), daemon=True).start()
            return f"Annulation de la PR #{p['number']} demandee."
    raise RuntimeError("Aucune decision de l'agent a annuler.")


def cluster_pods():
    return int(run(["kubectl", "-n", "oran", "get", "deploy", "o-du-sim",
                    "-o", "jsonpath={.spec.replicas}"]))


def drift():
    wanted = read_main()[3]
    if wanted == 5:
        raise RuntimeError("Deja a 5 pods : attendez.")
    start = time.time()
    run(["bash", "scripts/drift.sh"])
    while time.time() - start < 90:
        if cluster_pods() == wanted:
            return (f"Cluster force a 5 pods : Argo CD est revenu a {wanted} "
                    f"en {time.time() - start:.0f} s environ.")
        time.sleep(0.5)
    return "Cluster force a 5 pods : pas encore corrige, regardez Argo CD."


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE.read_text(encoding="utf-8"), "text/html")
        if self.path == "/api/state":
            return self.send(200, json.dumps({
                "traffic": metric("avg(o_du_traffic_total)"),
                "latency": metric("avg(o_du_latency_ms)"),
                "pods": metric("count(o_du_latency_ms)"),
                "cu": metric("avg(o_cu_latency_ms)"),
                "prs": pull_requests()}))
        self.send(404, "{}")

    def do_POST(self):
        # en-tete obligatoire : une autre page web ne peut pas declencher une action
        if self.headers.get("X-Demo") != "1":
            return self.send(403, "{}")
        actions = {"/api/match": lambda: run(["bash", "scripts/spike.sh", "1.6"]) and "Le match commence.",
                   "/api/end": lambda: run(["bash", "scripts/spike.sh", "0.4"]) and "Fin du match.",
                   "/api/trick": trick, "/api/crazy": crazy, "/api/drift": drift, "/api/undo": undo}
        if self.path not in actions:
            return self.send(404, "{}")
        try:
            self.send(200, json.dumps({"msg": actions[self.path]()}))
        except Exception as e:
            self.send(500, json.dumps({"error": str(e)[:300]}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prom", default="http://localhost:9090")
    p.add_argument("--port", type=int, default=8050)
    args = p.parse_args()
    print(f"Tableau de bord : http://localhost:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), H).serve_forever()
