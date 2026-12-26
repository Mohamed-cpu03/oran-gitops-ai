"""Contrôleur de trafic (1 seul pod). Garde en memoire la charge a simuler et compte
les pods O-DU actifs. La charge se change par /set?value=1.6 (hors Git, volontairement)."""
import os, time, threading
from flask import Flask, request, jsonify

app = Flask(__name__)
state = {"load": float(os.getenv("BASE_LOAD", "0.4"))}
pods, lock = {}, threading.Lock()

@app.get("/load")
def get_load():
    pod, now = request.args.get("pod"), time.time()
    with lock:
        if pod:
            pods[pod] = now
        for p in [p for p, t in pods.items() if now - t > 15]:
            del pods[p]
        return jsonify(load=state["load"], pods=max(1, len(pods)))

@app.get("/set")
def set_load():
    state["load"] = float(request.args["value"])
    return jsonify(load=state["load"])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
