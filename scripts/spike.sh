#!/usr/bin/env bash
# Change le trafic simule. Ex : ./scripts/spike.sh 1.6 (pic)   ./scripts/spike.sh 0.4 (retour au calme)
VALUE=${1:-1.6}
kubectl -n oran exec deploy/traffic-ctl -- python -c \
  "import urllib.request as u; print(u.urlopen('http://localhost:8080/set?value=$VALUE').read().decode())"
