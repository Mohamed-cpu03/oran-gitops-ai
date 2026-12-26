#!/usr/bin/env bash
# Scenario C : modification manuelle du cluster -> Argo CD doit annuler (self-healing)
kubectl -n oran scale deploy/o-du-sim --replicas=5
echo "Replicas forces a 5. Observez : kubectl -n oran get pods -w"
