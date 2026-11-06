"""
Задача 4.1 — async def без асинхронного I/O.
Демонстрирует деградацию: blocking I/O в async def блокирует event loop.
"""
import os
import time
from datetime import datetime, timedelta
from typing import List, Dict

import requests
from fastapi import FastAPI, Query
from sqlalchemy import create_engine, text

from routes_builder import build_routes

DB_URL = os.getenv("DB_URL", "postgresql+psycopg://postgres:postgres@db:5432/flights")
SUPPLIER_URLS = [u.strip() for u in os.getenv(
    "SUPPLIER_URLS",
    "http://supplier1:8000,http://supplier2:8000,http://supplier3:8000"
).split(",") if u.strip()]

SUPPLIER_TIMEOUT_S = 2.0
RETRY_PAUSE_S = 0.2

engine = create_engine(DB_URL, pool_size=40, max_overflow=0, pool_pre_ping=True)

app = FastAPI()


def _fetch_db(date: str) -> List[Dict]:
    d_start = datetime.strptime(date, "%Y-%m-%d")
    d_end = d_start + timedelta(days=1)
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT carrier, flight_number, origin, destination, "
                "departure_time, arrival_time, price FROM flights "
                "WHERE departure_time >= :s AND departure_time < :e"
            ),
            {"s": d_start, "e": d_end},
        )
        return [
            {"carrier": r.carrier, "flight_number": r.flight_number,
             "origin": r.origin, "destination": r.destination,
             "departure_time": r.departure_time.isoformat(),
             "arrival_time": r.arrival_time.isoformat(),
             "price": float(r.price)}
            for r in result
        ]


def _fetch_supplier_blocking(url: str, date: str):
    deadline = time.monotonic() + SUPPLIER_TIMEOUT_S
    try:
        remaining = max(0.01, deadline - time.monotonic())
        r = requests.get(f"{url}/flights", params={"date": date}, timeout=remaining)
        if r.status_code == 200:
            return r.json(), True
    except requests.RequestException:
        pass
    time.sleep(RETRY_PAUSE_S)
    remaining = deadline - time.monotonic()
    if remaining <= 0.05:
        return [], False
    try:
        r = requests.get(f"{url}/flights", params={"date": date}, timeout=remaining)
        if r.status_code == 200:
            return r.json(), True
    except requests.RequestException:
        pass
    return [], False



# Это Задача 4.1.
@app.get("/search")
async def search(origin: str = Query(...), destination: str = Query(...), date: str = Query(...)):
    start = time.monotonic()
    db_flights = _fetch_db(date)               # блокирует loop
    all_flights = list(db_flights)
    failed = []
    for url in SUPPLIER_URLS:
        fl, ok = _fetch_supplier_blocking(url, date)   # блокирует loop
        if ok:
            all_flights.extend(fl)
        else:
            failed.append(url)

    if not db_flights and len(failed) == len(SUPPLIER_URLS):
        return {"routes": [], "failed_suppliers": failed,
                "processing_time_ms": round((time.monotonic() - start) * 1000, 2),
                "message": "search temporarily unavailable"}

    routes = build_routes(all_flights, origin, destination)
    return {"routes": routes, "failed_suppliers": failed,
            "processing_time_ms": round((time.monotonic() - start) * 1000, 2)}


@app.get("/health")
async def health():
    return {"status": "ok", "version": "naive_async"}