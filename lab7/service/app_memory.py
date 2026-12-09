import os
from flask import Flask, jsonify

INSTANCE_ID = os.environ.get("INSTANCE_ID", "unknown")
PORT = int(os.environ.get("PORT", "5001"))

app = Flask(__name__)

visit_counter = {"value": 0}


@app.get("/health")
def health():
    return jsonify(status="ok", instance=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance=INSTANCE_ID)


@app.post("/visits")
def add_visit():
    visit_counter["value"] += 1
    return jsonify(status="ok", instance=INSTANCE_ID, value=visit_counter["value"])


@app.get("/visits")
def get_visits():
    return jsonify(value=visit_counter["value"], instance=INSTANCE_ID)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)