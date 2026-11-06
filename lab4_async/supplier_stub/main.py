"""
Заглушка поставщика авиаперелётов (Задача 3.2).
Параметры — через переменные окружения.
Рейсы для одной и той же даты детерминированы, задержки/ошибки — случайны.
"""
import asyncio
import os
import random
from datetime import datetime, timedelta

from fastapi import FastAPI, Query, HTTPException

app = FastAPI()

SUPPLIER_ID   = os.getenv("SUPPLIER_ID", "1")
AVG_DELAY_MS  = int(os.getenv("AVG_DELAY_MS", "300"))     # среднее
ERROR_RATE    = float(os.getenv("ERROR_RATE", "0.05"))    # 5 %
SLOW_RATE     = float(os.getenv("SLOW_RATE", "0.0"))      # 0/0/10 %
SLOW_DELAY_MS = int(os.getenv("SLOW_DELAY_MS", "3000"))   # 3 с
FLIGHTS_PER_DAY = int(os.getenv("FLIGHTS_PER_DAY", "500"))

AIRPORTS = [f"A{i:02d}" for i in range(1, 31)]
CARRIERS = ["SU", "S7", "U6", "DP", "FV"]


def _generate_flights(date: str):
    """Детерминированные рейсы для (поставщик, дата)."""
    rng = random.Random(f"{SUPPLIER_ID}-{date}")
    flights = []
    for _ in range(FLIGHTS_PER_DAY):
        origin = rng.choice(AIRPORTS)
        destination = rng.choice([a for a in AIRPORTS if a != origin])
        dep_h, dep_m = rng.randint(0, 23), rng.randint(0, 59)
        duration_h = rng.randint(1, 6)
        dep = datetime.fromisoformat(f"{date}T{dep_h:02d}:{dep_m:02d}:00")
        arr = dep + timedelta(hours=duration_h)
        flights.append({
            "carrier": rng.choice(CARRIERS),
            "flight_number": f"{SUPPLIER_ID}-{rng.randint(100, 999)}",
            "origin": origin,
            "destination": destination,
            "departure_time": dep.isoformat(),
            "arrival_time": arr.isoformat(),
            "price": round(rng.uniform(3000, 30000), 2),
        })
    return flights


@app.get("/flights")
async def flights(date: str = Query(..., description="YYYY-MM-DD")):
    # Задержка: 300±30% / 500±30% / 800±30%
    if random.random() < SLOW_RATE:
        delay_ms = SLOW_DELAY_MS
    else:
        delay_ms = random.uniform(AVG_DELAY_MS * 0.7, AVG_DELAY_MS * 1.3)

    # await, а не time.sleep — иначе заглушка сама становится узким местом
    await asyncio.sleep(delay_ms / 1000.0)

    # Ошибка 500
    if random.random() < ERROR_RATE:
        raise HTTPException(status_code=500, detail="supplier error")

    return _generate_flights(date)


@app.get("/health")
async def health():
    return {"status": "ok", "supplier": SUPPLIER_ID}