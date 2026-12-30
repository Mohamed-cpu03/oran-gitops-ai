#!/usr/bin/env python3
"""Agent IA oriente intention (boucle MAPE-K) :
Monitor (Prometheus) -> Analyze/Plan (modele de capacite + intention) -> Execute (PR Git).
L'agent ne touche JAMAIS au cluster : il propose un changement de values.yaml via Pull Request.
Prerequis : git, gh (GitHub CLI authentifie), Prometheus accessible (port-forward 9090)."""
import argparse, json, re, subprocess, sys, time
import requests, yaml

VALUES = "apps/o-du-sim/helm/values.yaml"
INTENT = "intent/intent.yaml"

def sh(cmd, cwd, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r

def prom(url, query):
    res = requests.get(f"{url}/api/v1/query", params={"query": query}, timeout=5).json()["data"]["result"]
    return float(res[0]["value"][1]) if res else None

def predicted_latency(cpu):
    """Modele de capacite de l'O-DU (identique a celui du simulateur). Remplacable par
    une regression scikit-learn apprise sur les couples (cpu, latence) observes."""
    return 2 + 20 * min(1.0, cpu) ** 2

def decide(total_traffic, intent, current, model=None):
    """Plus petit nombre de pods qui respecte l'intention (avec 20 % de marge), borne par la
    politique : montee limitee a max_step, descente d'un pod a la fois."""
    lo, hi = intent["min_replicas"], intent["max_replicas"]
    target = 0.8 * intent["max_latency_ms"]
    desired = hi
    for n in range(lo, hi + 1):
        c = total_traffic / n
        if (model or predicted_latency)(c) <= target and c <= intent["max_cpu_load"]:
            desired = n
            break
    if desired > current:
        return min(desired, current + intent["max_step"], hi), desired
    if desired < current:
        return max(desired, current - 1, lo), desired
    return current, desired

def read_state(repo):
    values = open(f"{repo}/{VALUES}").read()
    current = int(re.search(r"^replicaCount:\s*(\d+)", values, re.M).group(1))
    intent = yaml.safe_load(open(f"{repo}/{INTENT}"))["intent"]
    return current, intent

def open_ai_prs(repo):
    out = sh(["gh", "pr", "list", "--state", "open", "--json", "headRefName"], repo).stdout
    return [p["headRefName"] for p in json.loads(out) if p["headRefName"].startswith("ai/")]

def check_buckets(raw):
    """Convertit statusCheckRollup (gh pr view --json) en liste pass / fail / pending.
    Compatible avec les anciennes versions de gh (>= 2.0)."""
    try:
        items = json.loads(raw or "{}").get("statusCheckRollup") or []
    except ValueError:
        return []
    out = []
    for c in items:
        concl = (c.get("conclusion") or "").upper()
        state = (c.get("state") or "").upper()      # StatusContext
        if concl in ("SUCCESS", "NEUTRAL", "SKIPPED") or state == "SUCCESS":
            out.append("pass")
        elif concl in ("FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE") \
                or state in ("FAILURE", "ERROR"):
            out.append("fail")
        else:
            out.append("pending")
    return out

def all_checks_present(raw):
    """Vrai si la CI « validate » ET le statut « gardien » sont tous les deux publies."""
    try:
        items = json.loads(raw or "{}").get("statusCheckRollup") or []
    except ValueError:
        return False
    names = {c.get("name") or c.get("context") for c in items}
    return {"validate", "gardien"} <= names

def propose_change(repo, old, new, why, merge, human=False):
    branch = f"ai/scale-{old}-to-{new}-{int(time.time())}"
    sh(["git", "checkout", "-B", branch, "origin/main"], repo)
    path = f"{repo}/{VALUES}"
    text = re.sub(r"^replicaCount:.*$", f"replicaCount: {new}", open(path).read(), flags=re.M)
    open(path, "w").write(text)
    sh(["git", "add", VALUES], repo)
    sh(["git", "commit", "-m", f"ai-agent: replicaCount {old} -> {new}"], repo)
    sh(["git", "push", "-u", "origin", branch], repo)
    r = sh(["gh", "pr", "create", "--base", "main", "--head", branch,
            "--title", f"[AI] replicaCount {old} -> {new}", "--body", why], repo)
    url = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else branch
    print(f"PR ouverte : {branch}", flush=True)
    if not merge:
        if human:
            print(f"VALIDATION HUMAINE REQUISE : {url}", flush=True)
            print(f"  -> apres CI verte : gh pr merge {branch} --squash --delete-branch", flush=True)
        return "opened"
    for _ in range(36):                       # attend la CI jusqu'a 3 min
        time.sleep(5)
        r = sh(["gh", "pr", "view", branch, "--json", "statusCheckRollup"], repo, check=False)
        buckets = check_buckets(r.stdout)
        if "fail" in buckets:
            print("CONTROLE ROUGE (CI ou Gardien) -> PR BLOQUEE. Aucun deploiement.", flush=True)
            sh(["git", "checkout", "main"], repo, check=False)
            return "blocked"
        if all_checks_present(r.stdout) and all(b == "pass" for b in buckets):
            sh(["gh", "pr", "merge", branch, "--squash", "--delete-branch"], repo)
            print("CI verte -> PR fusionnee. Argo CD va synchroniser.", flush=True)
            sh(["git", "checkout", "main"], repo)
            sh(["git", "pull", "--ff-only"], repo)
            return "merged"
    print("Timeout : PR laissee ouverte. Le Gardien tourne-t-il ?", flush=True)
    return "timeout"

def tick(a, state):
    sh(["git", "fetch", "origin"], a.repo)
    sh(["git", "checkout", "main"], a.repo)
    sh(["git", "pull", "--ff-only"], a.repo)
    current, intent = read_state(a.repo)
    total = prom(a.prom, "avg(o_du_traffic_total)")
    latency = prom(a.prom, "avg(o_du_latency_ms)")
    if total is None:
        print("Pas de metriques Prometheus, on attend.", flush=True)
        return
    model = None
    if a.learn:
        if time.time() - state.get("fit_at", 0) > a.refit:
            state["fit_at"] = time.time()
            try:
                from latency_model import fit_from_prometheus
                m, info = fit_from_prometheus(a.prom, minutes=a.learn_minutes)
            except ImportError:
                m, info = None, "scikit-learn absent : pip install -r agent/requirements.txt"
            state["model"] = m
            if m:
                print(f"MODELE APPRIS : latence = {info['a']:.2f} + {info['b']:.2f}*cpu + "
                      f"{info['c']:.2f}*cpu^2 (R2={info['r2']:.3f}, n={info['n']})", flush=True)
            else:
                print(f"Modele appris indisponible ({info}) : modele par defaut.", flush=True)
        model = state.get("model")
    new, desired = decide(total, intent, current, model)
    if a.force_replicas is not None:
        new = a.force_replicas
        print(f"[DEMO] IA defaillante simulee : propose replicaCount={new}", flush=True)
    print(f"trafic={total:.2f} latence={latency:.1f} ms replicas(Git)={current} "
          f"souhaite={desired} decision={new}", flush=True)
    if new == current:
        return
    if time.time() - state["last"] < intent["cooldown_s"] and a.force_replicas is None:
        print("Cooldown actif : pas de changement.", flush=True)
        return
    why = (f"**Observation (Prometheus)** : trafic total={total:.2f}, latence moyenne={latency:.1f} ms\n\n"
           f"**Intention** : latence < {intent['max_latency_ms']} ms, CPU < {intent['max_cpu_load']}\n\n"
           f"**Decision** : replicaCount {current} -> {new} (souhaite {desired}, "
           f"max_step={intent['max_step']})\n\n"
           f"Modele : {'appris (scikit-learn)' if model else 'formule par defaut'}\n\n"
           f"Latence predite avec {new} pods : {(model or predicted_latency)(total / new):.1f} ms")
    if a.dry_run:
        print("[dry-run] PR non creee :\n" + why, flush=True)
        return
    if open_ai_prs(a.repo):
        print("Une PR de l'agent est deja ouverte : on attend.", flush=True)
        return
    result = propose_change(a.repo, current, new, why, merge=not (a.no_merge or a.human),
                            human=a.human)
    if result in ("merged", "blocked", "timeout"):
        state["last"] = time.time()

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", default=".", help="chemin du clone Git")
    p.add_argument("--prom", default="http://localhost:9090")
    p.add_argument("--interval", type=int, default=15)
    p.add_argument("--once", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-merge", action="store_true", help="ouvre la PR sans la fusionner")
    p.add_argument("--human", action="store_true",
                   help="humain dans la boucle : l'agent ouvre la PR, un humain la fusionne")
    p.add_argument("--learn", action="store_true", help="utilise un modele de latence appris (scikit-learn)")
    p.add_argument("--learn-minutes", type=int, default=60, help="fenetre d'apprentissage (minutes)")
    p.add_argument("--refit", type=int, default=300, help="reapprentissage toutes les N secondes")
    p.add_argument("--force-replicas", type=int, help="DEMO : simule une IA qui se trompe")
    a = p.parse_args()
    state = {"last": 0.0}
    while True:
        try:
            tick(a, state)
        except Exception as e:
            print("ERREUR:", e, file=sys.stderr, flush=True)
        if a.once:
            break
        time.sleep(a.interval)
