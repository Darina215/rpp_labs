import os
import time
import threading
import logging
from flask import Flask, jsonify, request, Response
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s [balancer] %(message)s")

PORT = int(os.environ.get("BALANCER_PORT", "8000"))
HEALTH_INTERVAL = 5
HEALTH_TIMEOUT = 1

app = Flask(__name__)
pool_instances = []
lock = threading.Lock()
rr_counter = 0


def log(msg):
    logging.info(msg)


def add_instance(host, port):
    with lock:
        for inst in pool_instances:
            if inst["host"] == host and inst["port"] == port:
                return False
        pool_instances.append({"host": host, "port": port, "available": True})
    return True


def remove_instance(host, port):
    global pool_instances
    with lock:
        before = len(pool_instances)
        pool_instances = [i for i in pool_instances
                          if not (i["host"] == host and i["port"] == port)]
        return len(pool_instances) < before


def health_check_loop():
    while True:
        with lock:
            snapshot = list(pool_instances)
        for inst in snapshot:
            url = f"http://{inst['host']}:{inst['port']}/health"
            try:
                r = requests.get(url, timeout=HEALTH_TIMEOUT)
                inst["available"] = (r.status_code == 200)
            except requests.RequestException:
                inst["available"] = False
            if not inst["available"]:
                log(f"instance {inst['host']}:{inst['port']} marked UNAVAILABLE")
            else:
                log(f"instance {inst['host']}:{inst['port']} is OK")
        time.sleep(HEALTH_INTERVAL)


def pick_instance():
    global rr_counter
    with lock:
        active = [i for i in pool_instances if i["available"]]
        if not active:
            return None
        idx = rr_counter % len(active)
        rr_counter += 1
        return active[idx]


@app.get("/instances")
def list_instances():
    with lock:
        return jsonify([
            {"host": i["host"], "port": i["port"], "available": i["available"]}
            for i in pool_instances
        ])


@app.post("/instances")
def create_instance():
    data = request.get_json(force=True)
    host, port = data.get("host"), data.get("port")
    if not host or not port:
        return jsonify(error="host and port required"), 400
    added = add_instance(host, int(port))
    return jsonify(added=added), (201 if added else 200)


@app.delete("/instances/<host>:<port>")
def delete_instance(host, port):
    ok = remove_instance(host, int(port))
    return jsonify(removed=ok), (200 if ok else 404)


@app.route("/<path:path>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def proxy(path):
    inst = pick_instance()
    if inst is None:
        return jsonify(error="no available instances"), 503
    url = f"http://{inst['host']}:{inst['port']}/{path}"
    try:
        r = requests.request(
            method=request.method, url=url,
            headers={k: v for k, v in request.headers if k.lower() != "host"},
            data=request.get_data(), params=request.args, timeout=5,
        )
        return Response(r.content, status=r.status_code,
                        content_type=r.headers.get("Content-Type"))
    except requests.RequestException as e:
        return jsonify(error=f"upstream error: {e}"), 502


if __name__ == "__main__":
    initial = os.environ.get("INSTANCES", "")
    for chunk in initial.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        host, port = chunk.split(":")
        add_instance(host, int(port))
        log(f"initial instance added: {host}:{port}")
    threading.Thread(target=health_check_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, debug=False)