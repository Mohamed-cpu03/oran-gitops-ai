# Simulation (PoC) — texte à reprendre dans le rapport / les slides 8 et 9

## Titre
**Gestion autonome d'une O-DU simulée par IA, CI/CD et GitOps : auto-scaling orienté intention avec garde-fous et self-healing**
(PoC de « AI-Driven CI/CD and GitOps for Autonomous Open RAN Infrastructure Management »)

## 1. Objectif
Valider, sur une infrastructure cloud-native locale, la boucle fermée : l'IA observe la télémétrie, propose un changement dans Git, la CI le valide ou le bloque, Argo CD l'applique et corrige les dérives. Le PoC se place au niveau SMO / Non-RT RIC (interface O1) et reprend, en version simplifiée, la couche stratégique du paper de Navidan et al. : intention -> politique structurée -> garde-fous -> rollback.

## 2. Environnement
Docker + Kind (cluster Kubernetes local, sans VM), Helm, Argo CD (GitOps), Prometheus (télémétrie), GitHub + GitHub Actions (CI), agent Python (`ai_agent.py`).

## 3. Composants
| Composant | Rôle dans la boucle | Équivalent O-RAN / paper |
|---|---|---|
| `o-du-sim` | CNF O-DU simulée, expose `o_du_cpu_load` et `o_du_latency_ms` | O-DU / télémétrie O1 |
| `traffic-ctl` | Génère le trafic simulé (hors Git) | Trafic radio |
| `intent.yaml` | Intention de l'opérateur (latence < 10 ms, 1 à 5 pods) | Intent -> A1 policy |
| `ai_agent.py` | Observe, décide, ouvre une PR | LLM rApp (version simplifiée) |
| CI (`validate_values.py`) | Bloque toute valeur hors bornes | « Policy Check » (Fig. 2) |
| Argo CD (`selfHeal`) | Synchronise Git -> cluster, annule le drift | Rollback / fail-safe |

## 4. Modèle de la simulation
Charge par pod = trafic total / nombre de pods actifs ; latence = 2 + 20 x charge² (ms). Ajouter des pods réduit donc réellement la charge et la latence : la boucle est vraiment fermée.

## 5. Scénarios
- **A — Pic de trafic** : trafic 0,4 -> 1,6 ; latence ~22 ms (> 10) ; l'agent ouvre une PR `replicaCount 1 -> 3` ; CI verte ; Argo CD déploie ; latence prédite ~7,7 ms.
- **B — IA défaillante** : l'agent propose 50 réplicas ; la CI échoue (borne 5) ; la PR est bloquée, rien n'est déployé.
- **C — Drift** : `kubectl scale --replicas=5` à la main ; Argo CD détecte l'écart et restaure la valeur de Git.

## 6. Résultats (à compléter avec VOS mesures)
| Mesure | Avant | Après |
|---|---|---|
| Réplicas | 1 | 3 |
| Charge CPU par pod | ... | ... |
| Latence moyenne (ms) | ... | ... |
| Intention (< 10 ms) | non respectée | respectée |
| Délai du pic aux nouveaux pods | ... s | |

## 7. Limites à annoncer
Simulateur (pas de radio réelle) ; agent à modèle de capacité (pas un LLM) ; boucle de l'ordre de la minute, donc adaptée au Non-RT / O1 et pas aux boucles E2 (< 10 ms).
