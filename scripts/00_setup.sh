#!/usr/bin/env bash
# Installe tout l'environnement local (Linux / macOS / WSL2). Prerequis : docker, kind, kubectl, helm.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1. Cluster Kind =="
kind create cluster --name oran

echo "== 2. Image du simulateur =="
docker build -t o-du-sim:1.1 apps/o-du-sim
kind load docker-image o-du-sim:1.1 --name oran

echo "== 3. Argo CD =="
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server --timeout=300s
# Sonde Git toutes les 30 s (au lieu de 3 min) pour une demo fluide
kubectl -n argocd patch configmap argocd-cm --type merge -p '{"data":{"timeout.reconciliation":"30s"}}'
kubectl -n argocd rollout restart statefulset argocd-application-controller

echo "== 4. Prometheus (scrape toutes les 10 s) =="
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install prometheus prometheus-community/prometheus -n monitoring --create-namespace \
  --set alertmanager.enabled=false \
  --set prometheus-pushgateway.enabled=false \
  --set kube-state-metrics.enabled=false \
  --set prometheus-node-exporter.enabled=false \
  --set server.global.scrape_interval=10s

echo "== Termine. Mot de passe admin Argo CD : =="
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
