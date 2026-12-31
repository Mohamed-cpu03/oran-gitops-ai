# Guide pas à pas (Linux / macOS / WSL2)

## 0. Prérequis
Docker (>= 4 Go de RAM alloués), kind, kubectl, helm, git, Python 3.10+, GitHub CLI (`gh`), un compte GitHub.
Sous Windows : tout lancer dans WSL2 avec Docker Desktop (intégration WSL activée).

## 1. Dépôt GitHub
1. Creation du dépot`oran-gitops-ai` sur GitHub .
2. commit .

## 2. Environnement
```bash
./scripts/00_setup.sh          # Kind, image, Argo CD, Prometheus
kubectl apply -f argocd/application.yaml
kubectl -n oran get pods       # 1 o-du-sim + 1 traffic-ctl
```

## 3. Accès aux interfaces (un terminal chacun)
```bash
kubectl -n monitoring port-forward svc/prometheus-server 9090:80
kubectl -n argocd port-forward svc/argocd-server 8085:443     
```
Vérification avec dans Prometheus: `o_du_latency_ms` 

## 4. Lancer l'agent
```bash
cd oran-gitops-ai
python3 -m venv .venv && source .venv/bin/activate
pip install -r agent/requirements.txt
python agent/ai_agent.py --repo . --interval 15
```

## 5. Scénario A (pic)
```bash
./scripts/spike.sh 1.6
```

## 6. Scénario B (IA défaillante)
```bash
python agent/ai_agent.py --repo . --once --force-replicas 50
```
## 7. Scénario C (drift)
```bash
./scripts/drift.sh
kubectl -n oran get pods -w     
```
...
