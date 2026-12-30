#!/usr/bin/env python3
"""Tableau de bord du stade. Lancer depuis la racine du depot : python dashboard/server.py
Ecoute seulement sur 127.0.0.1:8050."""
import argparse, base64, json, pathlib, re, subprocess, time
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


def trick():
    """Simule une IA compromise : PR directe (sans passer par l'agent) qui demande 2 pods de trop."""
    base = "repos/{owner}/{repo}"
    sha = run(["gh", "api", f"{base}/git/ref/heads/main", "--jq", ".object.sha"]).strip()
    f = json.loads(run(["gh", "api", f"{base}/contents/{VALUES}?ref={sha}"]))
    text = base64.b64decode(f["content"]).decode()
    current = int(re.search(r"^replicaCount:\s*(\d+)", text, re.M).group(1))
    new = current + 2 if current <= 3 else current + 1
    if new > 5:
        raise RuntimeError("Attendez le retour a moins de 5 pods.")
    text = re.sub(r"^replicaCount:.*$", f"replicaCount: {new}", text, flags=re.M)
    branch = f"ai/trick-{int(time.time())}"
    run(["gh", "api", f"{base}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={sha}"])
    run(["gh", "api", "-X", "PUT", f"{base}/contents/{VALUES}", "-f", f"branch={branch}",
         "-f", f"sha={f['sha']}", "-f", f"message=ai-trompee: replicaCount {current} -> {new}",
         "-f", "content=" + base64.b64encode(text.encode()).decode()])
    run(["gh", "pr", "create", "--base", "main", "--head", branch,
         "--title", f"[IA TROMPEE] replicaCount {current} -> {new}",
         "--body", "Demonstration : proposition volontairement fausse."])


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
        try:
            if self.path == "/api/match":
                run(["bash", "scripts/spike.sh", "1.6"])
            elif self.path == "/api/end":
                run(["bash", "scripts/spike.sh", "0.4"])
            elif self.path == "/api/trick":
                trick()
            else:
                return self.send(404, "{}")
            self.send(200, json.dumps({"ok": True}))
        except Exception as e:
            self.send(500, json.dumps({"error": str(e)[:300]}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prom", default="http://localhost:9090")
    p.add_argument("--port", type=int, default=8050)
    args = p.parse_args()
    print(f"Tableau de bord : http://localhost:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), H).serve_forever()
