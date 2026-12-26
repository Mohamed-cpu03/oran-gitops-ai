# Guide pas à pas (Linux / macOS / WSL2)

## 0. Prérequis
Docker (>= 4 Go de RAM alloués), kind, kubectl, helm, git, Python 3.10+, GitHub CLI (`gh`), un compte GitHub.
Sous Windows : tout lancer dans WSL2 avec Docker Desktop (intégration WSL activée).

## 1. Dépôt GitHub
1. Créer un dépôt **public** `oran-gitops-ai` sur GitHub (sans README).
2. Dans le dossier du projet :
   ```bash
   git init -b main && git add -A && git commit -m "init"
   git remote add origin https://github.com/VOTRE_USER/oran-gitops-ai.git
   git push -u origin main
   gh auth login
   ```
3. Dans `argocd/application.yaml`, remplacer `VOTRE_USER`, puis commit + push.
4. GitHub > Settings > Branches : protéger `main` en exigeant le check **validate** (sans exiger d'approbation).

## 2. Environnement
```bash
./scripts/00_setup.sh          # Kind, image, Argo CD, Prometheus (5 à 10 min)
kubectl apply -f argocd/application.yaml
kubectl -n oran get pods       # 1 o-du-sim + 1 traffic-ctl
```

## 3. Accès aux interfaces (un terminal chacun)
```bash
kubectl -n monitoring port-forward svc/prometheus-server 9090:80
kubectl -n argocd port-forward svc/argocd-server 8080:443     # https://localhost:8080, user admin
```
Vérifier dans Prometheus (http://localhost:9090) : `o_du_latency_ms` ~ 5,2 ms au repos.

## 4. Lancer l'agent
```bash
cd oran-gitops-ai
python3 -m venv .venv && source .venv/bin/activate
pip install -r agent/requirements.txt
python agent/ai_agent.py --repo . --interval 15
```
Test sans rien créer : ajouter `--dry-run`.

## 5. Scénario A (pic)
```bash
./scripts/spike.sh 1.6
```
Observer : latence ~22 ms -> PR `[AI] replicaCount 1 -> 3` -> CI verte -> fusion -> Argo CD Synced -> `kubectl -n oran get pods` (3 pods) -> latence ~7,7 ms.
Retour au calme : `./scripts/spike.sh 0.4` (descente d'un pod à la fois après le cooldown).

## 6. Scénario B (IA défaillante)
```bash
python agent/ai_agent.py --repo . --once --force-replicas 50
```
La CI échoue (`replicaCount=50 hors bornes`), la PR est bloquée. La fermer ensuite : `gh pr close <numero> --delete-branch`.

## 7. Scénario C (drift)
```bash
./scripts/drift.sh
kubectl -n oran get pods -w     # Argo CD revient à la valeur de Git
```

## 8. Vidéo (45 à 60 s) et captures
Écran partagé : Prometheus/Argo CD + terminal de l'agent + GitHub. Enchaîner A puis B ou C. Garder 4 captures de secours.

## Problèmes fréquents
| Symptôme | Solution |
|---|---|
| Pods en `ErrImagePull` | `kind load docker-image o-du-sim:1.0 --name oran` |
| Pas de métriques | vérifier le port-forward 9090 ; attendre 20 s après le déploiement |
| Argo CD lent | `argocd-cm` : `timeout.reconciliation` à 30s (fait par le script) ; ou bouton Refresh |
| `gh pr checks` ne renvoie rien | le workflow n'a pas démarré : vérifier l'onglet Actions |
| Merge refusé | vérifier la protection de branche (pas d'approbation requise) |
| Application Argo CD en erreur de dépôt | le dépôt doit être public et l'URL correcte |
