# AI-Driven CI/CD & GitOps pour Open RAN (PoC)

Boucle fermée : **Prometheus -> agent IA -> Pull Request -> CI (Policy-as-Code) -> Argo CD -> pods -> Prometheus**.
Voir `docs/SIMULATION.md` (texte de la simulation) et `docs/GUIDE.md` (toutes les étapes).

```
apps/o-du-sim/     simulateur (app.py, traffic.py, Dockerfile) + chart Helm
intent/intent.yaml intention de l'operateur
agent/ai_agent.py  agent IA
ci/                garde-fou Policy-as-Code
argocd/            Application Argo CD (selfHeal)
scripts/           setup, spike, drift
.github/workflows/ CI GitHub Actions
```
