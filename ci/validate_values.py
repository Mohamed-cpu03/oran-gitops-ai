"""Garde-fou CI (Policy-as-Code) : bloque toute PR dont values.yaml viole l'intention."""
import sys, yaml

values = yaml.safe_load(open("apps/o-du-sim/helm/values.yaml"))
intent = yaml.safe_load(open("intent/intent.yaml"))["intent"]
errors = []

r = values.get("replicaCount")
if not isinstance(r, int) or isinstance(r, bool):
    errors.append(f"replicaCount doit etre un entier (recu: {r!r})")
elif not intent["min_replicas"] <= r <= intent["max_replicas"]:
    errors.append(f"replicaCount={r} hors bornes [{intent['min_replicas']}, {intent['max_replicas']}]")

if not values.get("resources", {}).get("limits"):
    errors.append("resources.limits obligatoire")
if str(values.get("image", {}).get("tag", "latest")) == "latest":
    errors.append("le tag d'image 'latest' est interdit")

ocu = values.get("ocu", {})
if ocu.get("enabled"):
    n = ocu.get("replicas")
    if type(n) is not int or not 1 <= n <= 3:
        errors.append(f"ocu.replicas={n!r} hors bornes [1, 3]")

if errors:
    print("POLICY CHECK FAILED :")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print(f"POLICY CHECK OK (replicaCount={r})")
