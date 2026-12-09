import os
import time
import threading
import logging
from flask import Flask, jsonify
import psycopg2
from psycopg2 import pool

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")


class InstanceAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[{self.extra['instance_id']}] {msg}", kwargs


INSTANCE_ID = os.environ.get("INSTANCE_ID", "unknown")
PORT = int(os.environ.get("PORT", "5001"))
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "5432"))
DB_NAME = os.environ.get("DB_NAME", "lab7")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")

JOB_KEY = 7001
JOB_INTERVAL = 10

app = Flask(__name__)
db_pool = None

adapter = InstanceAdapter(logging.getLogger("service"), {"instance_id": INSTANCE_ID})


def log(msg):
    adapter.info(msg)


def get_conn():
    return db_pool.getconn()


def put_conn(conn):
    db_pool.putconn(conn)


def init_db_pool():
    global db_pool
    db_pool = pool.ThreadedConnectionPool(
        minconn=1, maxconn=10,
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASSWORD
    )


@app.get("/health")
def health():
    return jsonify(status="ok", instance=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance=INSTANCE_ID)


@app.post("/visits")
def add_visit():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE counters SET value = value + 1 WHERE name = 'visits'")
        conn.commit()
    finally:
        put_conn(conn)
    return jsonify(status="ok", instance=INSTANCE_ID)


@app.get("/visits")
def get_visits():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM counters WHERE name = 'visits'")
            row = cur.fetchone()
        value = row[0] if row else 0
    finally:
        put_conn(conn)
    return jsonify(value=value, instance=INSTANCE_ID)


# Фоновая задача с advisory lock
def background_job():
    while True:
        try:
            run_job_once()
        except Exception as e:
            log(f"job error: {e}")
        time.sleep(JOB_INTERVAL)


def run_job_once():
    slot = int(time.time()) // JOB_INTERVAL * JOB_INTERVAL
    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (JOB_KEY,))
                got_lock = cur.fetchone()[0]
                if not got_lock:
                    log(f"skip job (lock busy), slot={slot}")
                    return
                cur.execute("SELECT 1 FROM job_runs WHERE slot = %s", (slot,))
                if cur.fetchone():
                    log(f"skip job (already done), slot={slot}")
                    return
                log(f"JOB EXECUTED by {INSTANCE_ID}, slot={slot}")
                cur.execute(
                    "INSERT INTO job_runs (slot, instance_id, started_at) "
                    "VALUES (%s, %s, NOW())",
                    (slot, INSTANCE_ID)
                )
    finally:
        put_conn(conn)


def start_background_job():
    t = threading.Thread(target=background_job, daemon=True)
    t.start()


if __name__ == "__main__":
    for attempt in range(60):
        try:
            init_db_pool()
            conn = get_conn()
            put_conn(conn)
            log("DB pool initialized")
            break
        except Exception as e:
            log(f"waiting for DB... attempt {attempt+1}: {e}")
            time.sleep(2)
    else:
        log("FATAL: could not connect to DB after 120s")
        raise SystemExit(1)

    start_background_job()
    app.run(host="0.0.0.0", port=PORT, debug=False)