#!/usr/bin/env bash
# Scenario D : retour arriere par git revert. main est protegee : le revert passe par une PR.
# Usage : ./scripts/rollback.sh <sha-du-commit-a-annuler>
set -euo pipefail
cd "$(dirname "$0")/.."
SHA=${1:-}
if [ -z "$SHA" ]; then
  echo "Usage : ./scripts/rollback.sh <sha-du-commit-a-annuler>"
  echo "Derniers commits sur main :"
  git fetch -q origin && git log --oneline -8 origin/main
  exit 1
fi
git checkout main
git pull --ff-only
SHORT=$(git rev-parse --short "$SHA")
BR="rollback-$SHORT"
git checkout -b "$BR"
git revert --no-edit "$SHA"
git push -u origin "$BR"
gh pr create --base main --head "$BR" \
  --title "[ROLLBACK] annule $SHORT" \
  --body "Retour arriere par git revert du commit $SHA."
echo "Attente de la CI..."
sleep 8
gh pr checks "$BR" --watch
echo "Attente du Gardien..."
for _ in $(seq 1 24); do
  gh pr view "$BR" --json statusCheckRollup | grep -q '"gardien"' && break
  sleep 5
done
gh pr checks "$BR" --watch
gh pr merge "$BR" --squash --delete-branch
git checkout main
git pull --ff-only
echo "--- Etat apres rollback :"
grep ^replicaCount apps/o-du-sim/helm/values.yaml
