"""
Четвёртая версия: асинхронное получение данных и отдельно вынесенная
обработка маршрутов. Условия поиска совпадают с первыми тремя версиями.
"""
import asyncio
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
from route_processing import process_routes

import httpx
from fastapi import FastAPI, Query, Request
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

from routes_builder import build_routes

DB_URL = os.getenv("DB_URL", "postgresql+asyncpg://postgres:postgres@db:5432/flights")
DB_URL = DB_URL.replace("postgresql+psycopg://", "postgresql+asyncpg://")
SUPPLIER_URLS = [u.strip() for u in os.getenv(
    "SUPPLIER_URLS",
    "http://supplier1:8000,http://supplier2:8000,http://supplier3:8000"
).split(",") if u.strip()]

SUPPLIER_TIMEOUT_S = 2.0
RETRY_PAUSE_S = 0.2


@asynccontextmanager
async def lifespan(app: FastAPI):
     # Один раз при старте создаём движок и HTTP-клиент (с пулами соединений)
    app.state.engine = create_async_engine(
        DB_URL, pool_size=40, max_overflow=0, pool_pre_ping=True
    )
    app.state.client = httpx.AsyncClient(timeout=httpx.Timeout(SUPPLIER_TIMEOUT_S + 1.0))
    try:
        yield
    finally:
        await app.state.client.aclose()
        await app.state.engine.dispose()


app = FastAPI(lifespan=lifespan)


async def _fetch_db(engine, date: str) -> List[Dict]:
    d_start = datetime.strptime(date, "%Y-%m-%d")
    d_end = d_start + timedelta(days=1)
    async with engine.connect() as conn:
        result = await conn.execute(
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


async def _fetch_supplier(client: httpx.AsyncClient, url: str, date: str) -> Tuple[List[Dict], bool]:
    """
    asyncio.timeout(2.0) ограничивает ВСЁ: запрос + паузу + повтор.
    """
    try:
        async with asyncio.timeout(SUPPLIER_TIMEOUT_S):
            # первая попытка
            try:
                r = await client.get(f"{url}/flights", params={"date": date})
                if r.status_code == 200:
                    return r.json(), True
            except (httpx.HTTPError, asyncio.TimeoutError):
                pass

            # пауза и повтор
            await asyncio.sleep(RETRY_PAUSE_S)
            try:
                r = await client.get(f"{url}/flights", params={"date": date})
                if r.status_code == 200:
                    return r.json(), True
            except (httpx.HTTPError, asyncio.TimeoutError):
                pass
    except (asyncio.TimeoutError, Exception):
        pass
    return [], False


@app.get("/search")
async def search(request: Request,
                 origin: str = Query(...),
                 destination: str = Query(...),
                 date: str = Query(...)):
    start = time.monotonic()

    # Одновременный запуск: БД + все поставщики
    results = await asyncio.gather(
        _fetch_db(request.app.state.engine, date),
        *[_fetch_supplier(request.app.state.client, url, date) for url in SUPPLIER_URLS],
        return_exceptions=True,
    )

    db_result = results[0]
    db_flights = db_result if isinstance(db_result, list) else []
    all_flights = list(db_flights)
    failed: List[str] = []

    for url, res in zip(SUPPLIER_URLS, results[1:]):
        if isinstance(res, tuple):
            fl, ok = res
            if ok:
                all_flights.extend(fl)
            else:
                failed.append(url)
        else:
            failed.append(url)

    if not db_flights and len(failed) == len(SUPPLIER_URLS):
        return {"routes": [], "failed_suppliers": failed,
                "processing_time_ms": round((time.monotonic() - start) * 1000, 2),
                "message": "search temporarily unavailable"}

    routes = build_routes(
        all_flights,
        origin,
        destination,
        limit=None
    )

    routes = process_routes(routes, limit=20)
    return {"routes": routes, "failed_suppliers": failed,
            "processing_time_ms": round((time.monotonic() - start) * 1000, 2)}


@app.get("/health")
async def health():
    return {"status": "ok", "version": "fourth"}